"""Pydantic AI agent runtime with clean-architecture permission enforcement.

Every tool exposed to an agent is a real Pydantic AI tool function whose call goes
through ``ToolRuntime.execute(..., caller_key=...)``.  When ``ONTOLOGYFLOW_MODEL`` is
unset the agent runs with ``pydantic_ai.models.function.FunctionModel``: a local,
deterministic model that performs a sequence of real tool calls (including nested
agents) and returns a structured ``AgentDecision``.  Set ``ONTOLOGYFLOW_MODEL`` (for
example ``openai:gpt-4o-mini``) to use a real LLM with the same tools.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.function import AgentInfo, FunctionModel, ModelResponse, TextPart, ToolCallPart

from ontologyflow.agents.model_config import (
    AIConfig,
    AIConfigError,
    PRESETS_BY_KEY,
    build_model,
    canonical_provider_key,
    check_ai_connection,
    resolve_ai_config,
)
from ontologyflow.core.business_logic import decision_label, offline_decision
from ontologyflow.core.naming import to_snake
from ontologyflow.core.permissions import (
    AGENT_DECISION_KEY,
    AGENT_WORKER_KEY,
    BFO_KIND,
    CALLER_LABELS,
    allowed_targets,
    can_call,
    class_permission_key,
    explain_call,
    kind_label,
    operation_description,
    operations_for_kind,
)

if TYPE_CHECKING:  # pragma: no cover
    from ontologyflow.core.model import ClassSpec
    from ontologyflow.flow.tools import ToolRuntime


class AgentDecision(BaseModel):
    """Structured final answer of every ontology agent."""

    decision: str = Field(description="决策结论，例如 approved / manual_review / rejected / acknowledged")
    reason: str = Field(description="简洁的中文决策依据")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0, description="0 到 1 之间的置信度")


@dataclass
class ToolDescriptor:
    name: str
    class_id: str
    class_name: str
    python_name: str
    kind: str
    callee_role: str | None
    operation: str
    description: str
    readonly: bool
    callee_key: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentDeps:
    tool_runtime: "ToolRuntime"
    caller_key: str
    depth: int
    invoked: list[dict[str, Any]]


class AgentRuntimeError(RuntimeError):
    pass


class AgentRuntime:
    """Builds Pydantic AI agents on demand from the current ontology snapshot."""

    def __init__(self, tool_runtime: "ToolRuntime"):
        self.tool_runtime = tool_runtime
        # In-memory override from the GUI dialog / CLI flags.  API keys stay in this
        # process only and are never written to the repository.
        self._ai_override: dict[str, Any] | None = None
        self._saved_ai: dict[str, Any] = self._read_saved_ai_settings()

    @property
    def workspace(self):
        return self.tool_runtime.workspace

    # ------------------------------------------------------------------
    # Model configuration
    # ------------------------------------------------------------------
    def _read_saved_ai_settings(self) -> dict[str, Any]:
        try:
            settings = self.workspace.repository.load_settings()
        except Exception:
            return {}
        ai = settings.get("ai") if isinstance(settings, dict) else None
        return dict(ai) if isinstance(ai, dict) else {}

    def _current_raw_spec(self) -> str:
        """Return the active model spec without validating credentials."""
        if self._ai_override is not None:
            return str(self._ai_override.get("model_spec") or "offline").strip() or "offline"
        env_spec = (os.environ.get("ONTOLOGYFLOW_MODEL") or "").strip()
        if env_spec:
            return env_spec
        saved_spec = str(self._saved_ai.get("model_spec") or "").strip()
        if saved_spec:
            return saved_spec
        return "offline"

    def _resolve_current_config(self) -> AIConfig:
        if self._ai_override is not None:
            base_url = self._ai_override.get("base_url") or None
            return resolve_ai_config(
                str(self._ai_override.get("model_spec") or "offline"),
                api_key=self._ai_override.get("api_key") or None,
                base_url=base_url,
            )
        env_spec = (os.environ.get("ONTOLOGYFLOW_MODEL") or "").strip()
        if env_spec:
            return resolve_ai_config(env_spec)
        saved_spec = str(self._saved_ai.get("model_spec") or "").strip()
        if saved_spec:
            return resolve_ai_config(
                saved_spec,
                base_url=str(self._saved_ai.get("base_url") or "").strip() or None,
            )
        return resolve_ai_config("offline")

    def configure_ai(
        self,
        model_spec: str | None = None,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        persist: bool = False,
    ) -> dict[str, Any]:
        """Activate a model for this runtime, validating it before changing state.

        ``model_spec=None`` keeps the current spec (useful for supplying only an API
        key or base URL via CLI).  With ``persist=True`` the non-secret spec/base URL
        is stored in the repository; the API key remains in process memory only.
        """
        resolved_spec = (
            self._current_raw_spec() if model_spec is None else (model_spec.strip() or "offline")
        )
        resolved_base = base_url
        if resolved_base is None and model_spec is None:
            resolved_base = self._ai_override.get("base_url") if self._ai_override else None
            if resolved_base is None and resolved_spec == str(self._saved_ai.get("model_spec") or ""):
                resolved_base = str(self._saved_ai.get("base_url") or "").strip() or None
        elif resolved_base is None and resolved_spec == str(self._saved_ai.get("model_spec") or ""):
            saved_base = str(self._saved_ai.get("base_url") or "").strip() or None
            if saved_base:
                resolved_base = saved_base
        # Keep an existing in-memory key when the caller only changes model/base URL?
        # Changing model/provider intentionally discards the old key to avoid leaking
        # one provider's credential to another.
        effective_key = api_key
        if effective_key is None and model_spec is None and self._ai_override is not None:
            effective_key = self._ai_override.get("api_key")
        config = resolve_ai_config(resolved_spec, api_key=effective_key, base_url=resolved_base)
        self._ai_override = {
            "model_spec": config.spec,
            "api_key": config.api_key if not config.offline else None,
            "base_url": (config.base_url if not config.offline else None),
        }
        if persist:
            self._persist_ai_settings(config)
        return self.ai_status()

    def _persist_ai_settings(self, config: AIConfig) -> None:
        """Persist only non-secret fields; API keys are never written to disk."""
        settings = self.workspace.repository.load_settings()
        if not isinstance(settings, dict):
            settings = {}
        settings = dict(settings)
        settings["ai"] = {
            "model_spec": config.spec,
            "base_url": "" if config.offline else (config.base_url or ""),
        }
        self.workspace.repository.save_settings(settings)

    def ai_status(self) -> dict[str, Any]:
        """Return a UI-safe status snapshot (never includes the API key)."""
        raw_spec = self._current_raw_spec()
        try:
            config = self._resolve_current_config()
        except AIConfigError as exc:
            provider_key = "offline"
            if ":" in raw_spec:
                provider_key = canonical_provider_key(raw_spec.split(":", 1)[0])
            preset = PRESETS_BY_KEY.get(provider_key)
            offline = raw_spec.lower() == "offline"
            base_url = None
            if not offline:
                override_base = (self._ai_override or {}).get("base_url") if self._ai_override else None
                saved_base = self._saved_ai.get("base_url") if isinstance(self._saved_ai, dict) else None
                env_base = os.environ.get("ONTOLOGYFLOW_BASE_URL")
                base_url = (
                    override_base
                    or saved_base
                    or (env_base or "").strip()
                    or (preset.default_base_url if preset is not None else None)
                    or None
                )
            return {
                "offline": offline,
                "ready": False,
                "spec": raw_spec,
                "model_spec": raw_spec,
                "provider_key": provider_key,
                "provider_label": preset.label if preset is not None else provider_key,
                "model_name": raw_spec.split(":", 1)[1] if ":" in raw_spec else "",
                "base_url": base_url,
                "api_key_configured": False,
                "api_key_source": "未设置",
                "description": f"真实 LLM：{raw_spec}（由 Pydantic AI 驱动）",
                "error": str(exc),
            }
        status = config.public_dict()
        status["ready"] = True
        status["error"] = None
        return status

    def model_mode(self) -> str:
        return self._current_raw_spec()

    def is_offline(self) -> bool:
        return self.model_mode().lower() == "offline"

    def model_description(self) -> str:
        return str(self.ai_status()["description"])

    async def check_connection(
        self,
        model_spec: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Check the active config, or a candidate one supplied by the GUI dialog."""
        try:
            if model_spec is None and api_key is None and base_url is None:
                config = self._resolve_current_config()
            else:
                spec = self._current_raw_spec() if model_spec is None else model_spec
                config = resolve_ai_config(spec, api_key=api_key, base_url=base_url)
        except AIConfigError as exc:
            return {"ok": False, "offline": False, "model": model_spec or self.model_mode(), "error": str(exc)}
        return await check_ai_connection(config, timeout=timeout)

    # ------------------------------------------------------------------
    # Tool computation
    # ------------------------------------------------------------------
    def allowed_classes(self, agent_class: "ClassSpec") -> list["ClassSpec"]:
        caller_key = class_permission_key(agent_class)
        targets = set(allowed_targets(caller_key))
        result: list["ClassSpec"] = []
        for cls in self.workspace.snapshot.classes:
            if cls.is_bfo or cls.kind == BFO_KIND:
                continue
            if cls.id == agent_class.id:
                continue  # prevent direct self-recursion
            if class_permission_key(cls) in targets:
                result.append(cls)
        return result

    def build_descriptors(self, agent_class: "ClassSpec") -> list[ToolDescriptor]:
        used_names: set[str] = set()
        descriptors: list[ToolDescriptor] = []
        for cls in self.allowed_classes(agent_class):
            py_name = self.workspace.runtime.python_name_for(cls.id)
            for operation in operations_for_kind(cls.kind, cls.agent_role):
                base_name = f"{to_snake(py_name, fallback_prefix='tool')}_{operation}"
                name = base_name
                suffix = 2
                while name in used_names:
                    name = f"{base_name}_{suffix}"
                    suffix += 1
                used_names.add(name)
                description = (
                    f"调用{kind_label(cls.kind, cls.agent_role)}「{cls.name}」的 {operation} 操作："
                    f"{operation_description(cls.kind, operation)}。"
                    "参数 payload 为 JSON 对象，包含需要的业务上下文字段。"
                )
                descriptors.append(
                    ToolDescriptor(
                        name=name,
                        class_id=cls.id,
                        class_name=cls.name,
                        python_name=py_name,
                        kind=cls.kind,
                        callee_role=cls.agent_role,
                        operation=operation,
                        description=description,
                        readonly=not (cls.kind == "repository" and operation == "save") and cls.kind != "agent",
                        callee_key=class_permission_key(cls),
                    )
                )
        return descriptors

    def preview(self, agent_class: "ClassSpec") -> dict[str, Any]:
        descriptors = self.build_descriptors(agent_class)
        caller_key = class_permission_key(agent_class)
        kinds: list[str] = []
        for desc in descriptors:
            label = CALLER_LABELS.get(desc.callee_key, desc.callee_key)
            if label not in kinds:
                kinds.append(label)
        return {
            "caller_key": caller_key,
            "caller_label": CALLER_LABELS.get(caller_key, caller_key),
            "allowed_target_keys": [CALLER_LABELS.get(k, k) for k in allowed_targets(caller_key)],
            "allowed_kinds": kinds,
            "tools": descriptors,
            "tool_count": len(descriptors),
            "model_description": self.model_description(),
            "is_decision_maker": agent_class.agent_role == "decision_maker",
        }

    # ------------------------------------------------------------------
    # Offline FunctionModel plan / execution
    # ------------------------------------------------------------------
    def _build_offline_plan(
        self, descriptors: list[ToolDescriptor], payload: dict[str, Any], role: str | None
    ) -> list[tuple[str, dict[str, Any]]]:
        """Choose real Pydantic AI tool calls for the deterministic offline model.

        * Worker agent: one read-only helper call (repository get when an instance id
          exists, else a service run or domain describe).
        * Decision-maker agent (talking through the boss view): one tool from every
          callable architecture kind - repository, service, employee view, domain model,
          worker agent and boss view - demonstrating its "all tools" grant.
        """
        pair_index: dict[tuple[str, str], ToolDescriptor] = {}
        for desc in descriptors:
            pair_index.setdefault((desc.kind, desc.operation), desc)
        has_instance = bool(payload.get("instance_id"))

        worker_agent_tool = next(
            (d for d in descriptors if d.kind == "agent" and d.operation == "decide" and d.callee_role != "decision_maker"),
            None,
        )
        boss_tool = pair_index.get(("boss_view", "present"))
        service_tool = pair_index.get(("service", "run"))
        employee_tool = pair_index.get(("employee_view", "process"))
        domain_tool = pair_index.get(("domain_model", "describe"))
        repo_get = pair_index.get(("repository", "get"))
        repo_list = pair_index.get(("repository", "list"))

        if role == "decision_maker":
            forecast = offline_decision(payload, "DecisionAgent", role=role)
            brief_payload = {
                **payload,
                "decision": forecast["decision"],
                "reason": forecast["reason"],
                "decision_label": decision_label(forecast["decision"]),
            }
            ordered: list[ToolDescriptor | None] = [
                repo_get if has_instance else None,
                service_tool,
                employee_tool,
                domain_tool,
                worker_agent_tool,
                boss_tool,
                repo_list if not has_instance else None,
            ]
            chosen: list[ToolDescriptor] = []
            seen: set[str] = set()
            for desc in ordered:
                if desc is None or desc.name in seen:
                    continue
                if desc.kind == "agent" and desc.callee_role == "decision_maker":
                    continue
                seen.add(desc.name)
                chosen.append(desc)
            return [
                (desc.name, dict(brief_payload) if desc.kind in {"boss_view", "employee_view", "agent"} else dict(payload))
                for desc in chosen[:6]
            ]

        ordered_single: list[ToolDescriptor | None] = [
            repo_get if has_instance else None,
            service_tool,
            domain_tool,
            repo_list,
        ]
        for desc in ordered_single:
            if desc is not None:
                return [(desc.name, dict(payload))]
        return []

    def _make_offline_fn(
        self,
        plan: list[tuple[str, dict[str, Any]]],
        payload: dict[str, Any],
        agent_class: "ClassSpec",
        role: str | None,
    ):
        def offline_fn(messages: list[Any], info: AgentInfo) -> ModelResponse:
            available = {tool.name for tool in info.function_tools}
            called = 0
            for message in messages:
                for part in getattr(message, "parts", []):
                    if isinstance(part, ToolCallPart):
                        called += 1
            if called < len(plan):
                name, call_payload = plan[called]
                if name in available:
                    return ModelResponse(parts=[ToolCallPart(tool_name=name, args={"payload": call_payload})])
            decision = offline_decision(payload, agent_class.name, role=role)
            text = json.dumps(
                {
                    "decision": decision["decision"],
                    "reason": decision["reason"],
                    "confidence": float(decision.get("confidence", 0.8)),
                },
                ensure_ascii=False,
            )
            return ModelResponse(parts=[TextPart(content=text)])

        return offline_fn

    # ------------------------------------------------------------------
    # Agent construction / run
    # ------------------------------------------------------------------
    def _instructions(self, agent_class: "ClassSpec", descriptors: list[ToolDescriptor]) -> str:
        caller_key = class_permission_key(agent_class)
        tool_list = "\n".join(f"- {d.name}: {d.description}" for d in descriptors) or "- （无可用工具）"
        role = agent_class.agent_role or "worker"
        if role == "decision_maker":
            role_text = (
                "你是业务决策智能体（decision_maker），通过老板视图与管理者对话。"
                "你拥有调用全部工具的权限：仓储、服务、领域模型、老板视图、员工视图与其他智能体。"
                "请先按需调用工具收集事实，再给出结构化决策。"
            )
        else:
            role_text = (
                "你是执行型智能体（worker），可被领域模型、服务或其他智能体调用。"
                "你可以调用领域模型、仓储、服务、员工视图与智能体，但不能调用老板视图。"
                "请按需调用权限内的工具并返回结构化决策。"
            )
        return (
            f"你是 OntologyFlow Studio 中的智能体类「{agent_class.name}」。\n"
            f"{role_text}\n"
            f"你的权限键：{caller_key}（{CALLER_LABELS.get(caller_key, caller_key)}）。\n"
            f"当前可调用的 Pydantic AI 工具（{len(descriptors)} 个）：\n{tool_list}\n"
            "最终输出必须符合 AgentDecision 结构：decision、reason、confidence。"
        )

    def _make_tool(self, desc: ToolDescriptor):
        async def invoke(ctx: RunContext[AgentDeps], payload: dict[str, Any]) -> str:
            """Invoke one permission-checked OntologyFlow tool."""
            import time

            started = time.perf_counter()
            result = await ctx.deps.tool_runtime.execute(
                desc.class_id,
                desc.operation,
                payload if isinstance(payload, dict) else {},
                caller_key=ctx.deps.caller_key,
                depth=ctx.deps.depth + 1,
            )
            elapsed = round((time.perf_counter() - started) * 1000, 3)
            preview = json.dumps(result.output, ensure_ascii=False, default=str) if result.ok else ""
            event = {
                "tool_name": desc.name,
                "class_id": desc.class_id,
                "class_name": desc.class_name,
                "kind": desc.kind,
                "callee_key": desc.callee_key,
                "operation": desc.operation,
                "ok": result.ok,
                "error": result.error,
                "duration_ms": elapsed,
                "result_preview": preview[:260],
            }
            ctx.deps.invoked.append(event)
            if not result.ok:
                return json.dumps({"ok": False, "error": result.error}, ensure_ascii=False)
            return json.dumps(result.output, ensure_ascii=False, default=str)

        invoke.__name__ = desc.name
        invoke.__qualname__ = desc.name
        invoke.__doc__ = desc.description
        return invoke

    async def run(
        self,
        agent_class: "ClassSpec",
        task: str,
        payload: dict[str, Any] | None = None,
        *,
        caller_key: str | None = None,
        depth: int = 0,
        max_tool_calls: int | None = None,
    ) -> dict[str, Any]:
        if agent_class.kind != "agent":
            raise AgentRuntimeError(f"{agent_class.name} 不是智能体类。")
        if depth > 4:
            raise AgentRuntimeError("智能体嵌套调用超过上限（最多 4 层）。")
        caller_self_key = class_permission_key(agent_class)
        if caller_key is not None:
            if not can_call(caller_key, caller_self_key):
                _, reason = explain_call(caller_key, caller_self_key)
                raise AgentRuntimeError(reason)

        payload = dict(payload or {})
        role = agent_class.agent_role or "worker"
        descriptors = self.build_descriptors(agent_class)
        deps = AgentDeps(tool_runtime=self.tool_runtime, caller_key=caller_self_key, depth=depth, invoked=[])
        instructions = self._instructions(agent_class, descriptors)
        offline = self.is_offline()

        if offline:
            plan = self._build_offline_plan(descriptors, payload, role)
            if max_tool_calls is not None:
                plan = plan[: max(0, max_tool_calls)]
            model: Any = FunctionModel(
                self._make_offline_fn(plan, payload, agent_class, role),
                model_name="offline-decision-model",
            )
            model_label = "offline · FunctionModel (Pydantic AI)"
        else:
            try:
                config = self._resolve_current_config()
                model = build_model(config)
            except AIConfigError as exc:
                raise AgentRuntimeError(f"智能体 {agent_class.name} 的真实模型配置无效：{exc}") from exc
            model_spec = config.spec
            model_label = model_spec

        try:
            agent = Agent(
                model,
                output_type=AgentDecision,
                deps_type=AgentDeps,
                instructions=instructions,
                name=to_snake(agent_class.name, fallback_prefix="agent"),
                retries=2,
            )
            for desc in descriptors:
                agent.tool(self._make_tool(desc), name=desc.name, description=desc.description)

            user_prompt = (
                f"任务：{task}\n\n"
                f"上下文数据（JSON）：{json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
                "请调用你权限内的工具获取必要信息，然后给出结构化决策。"
            )
            result = await agent.run(user_prompt, deps=deps)
        except AgentRuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            key = getattr(locals().get("config"), "api_key", None)
            if key:
                message = message.replace(key, "***")
            raise AgentRuntimeError(f"智能体 {agent_class.name} 调用失败：{message}") from exc

        decision_obj = result.output
        if isinstance(decision_obj, AgentDecision):
            decision_dict = decision_obj.model_dump()
        elif isinstance(decision_obj, BaseModel):
            decision_dict = decision_obj.model_dump()
        elif isinstance(decision_obj, dict):
            decision_dict = {**offline_decision(payload, agent_class.name, role=role), **decision_obj}
        else:
            fallback = offline_decision(payload, agent_class.name, role=role)
            decision_dict = {"decision": str(decision_obj), "reason": fallback["reason"], "confidence": fallback["confidence"]}

        called_tools = [event["tool_name"] for event in deps.invoked]
        result_payload = {
            "decision": str(decision_dict.get("decision", "acknowledged")),
            "reason": str(decision_dict.get("reason", "")),
            "confidence": float(decision_dict.get("confidence", 0.8)),
            "agent": agent_class.name,
            "agent_id": agent_class.id,
            "role": role,
            "agent_mode": "pydantic-ai-offline" if offline else "pydantic-ai-llm",
            "model": model_label,
            "called_tools": called_tools,
            "tool_trace": deps.invoked,
            "allowed_tools": [desc.name for desc in descriptors],
            "allowed_kinds": sorted({CALLER_LABELS.get(desc.callee_key, desc.callee_key) for desc in descriptors}),
            "task": task,
        }
        # Preserve the conventional business keys from the deterministic rule set for
        # any extra metadata the model may not echo.
        return result_payload

"""Tool execution runtime: pure operations + Pydantic AI agents + permission checks."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any

from ontologyflow.core.business_logic import OperationError, execute_pure_operation
from ontologyflow.core.ontology import all_attributes, can_be_tool, coerce_instance_values, operation_valid
from ontologyflow.core.permissions import (
    AGENT,
    BFO_KIND,
    REPOSITORY,
    can_call,
    class_permission_key,
    explain_call,
    kind_label,
    operation_description,
    operation_label,
)
from ontologyflow.services.workspace import StudioWorkspace, WorkspaceError


@dataclass
class ToolResult:
    ok: bool
    class_id: str
    class_name: str
    kind: str
    operation: str
    output: dict[str, Any]
    error: str | None = None
    error_code: str | None = None
    duration_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ToolRuntime:
    """Executes one tool operation on behalf of flows or Pydantic AI agents.

    ``caller_key`` is ``None`` for flow-engine calls (flows orchestrate tools directly)
    and a matrix key such as ``agent:decision_maker`` when an agent invokes a tool.
    Permission checks happen here, at the single execution choke point.
    """

    def __init__(self, workspace: StudioWorkspace):
        self.workspace = workspace
        from ontologyflow.agents.runtime import AgentRuntime

        self.agent_runtime = AgentRuntime(self)

    # ------------------------------------------------------------------
    # Data access helpers
    # ------------------------------------------------------------------
    def records_snapshot(self) -> dict[str, dict[str, Any]]:
        records: dict[str, dict[str, Any]] = {}
        for inst in self.workspace.snapshot.instances:
            cls = self.workspace.class_by_id(inst.class_id)
            if cls is None:
                continue
            record = dict(inst.values)
            record["instance_id"] = inst.id
            record["class_id"] = inst.class_id
            record["class_name"] = cls.name
            record["kind"] = cls.kind
            records[inst.id] = record
        return records

    def _result(
        self,
        *,
        ok: bool,
        cls,
        operation: str,
        output: dict[str, Any] | None = None,
        error: str | None = None,
        error_code: str | None = None,
        started: float,
    ) -> ToolResult:
        return ToolResult(
            ok=ok,
            class_id=cls.id if cls is not None else "",
            class_name=cls.name if cls is not None else "",
            kind=cls.kind if cls is not None else "",
            operation=operation,
            output=output or {},
            error=error,
            error_code=error_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 3),
        )

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    async def execute(
        self,
        class_id: str,
        operation: str,
        inputs: dict[str, Any] | None = None,
        *,
        caller_key: str | None = None,
        depth: int = 0,
    ) -> ToolResult:
        started = time.perf_counter()
        cls = self.workspace.class_by_id(class_id)
        if cls is None:
            return ToolResult(
                ok=False,
                class_id=class_id,
                class_name="",
                kind="",
                operation=operation,
                output={},
                error=f"找不到工具类：{class_id}",
                error_code="missing_class",
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
            )
        if cls.is_bfo or cls.kind == BFO_KIND:
            return self._result(
                ok=False,
                cls=cls,
                operation=operation,
                error=f"{cls.name} 是 BFO 2020 内置类，不能作为流程工具执行。",
                error_code="bfo_not_tool",
                started=started,
            )
        if not can_be_tool(cls) or not operation_valid(cls, operation):
            return self._result(
                ok=False,
                cls=cls,
                operation=operation,
                error=f"{kind_label(cls.kind, cls.agent_role)}「{cls.name}」不支持操作 {operation!r}。",
                error_code="invalid_operation",
                started=started,
            )

        if caller_key is not None:
            callee_key = class_permission_key(cls)
            if not can_call(caller_key, callee_key):
                _, reason = explain_call(caller_key, callee_key)
                return self._result(
                    ok=False,
                    cls=cls,
                    operation=operation,
                    error=reason,
                    error_code="permission_denied",
                    started=started,
                )

        payload = dict(inputs or {})
        try:
            if cls.kind == AGENT:
                task = str(payload.get("task") or f"请基于当前业务上下文完成 {cls.name} 的决策")
                output = await self.agent_runtime.run(
                    cls,
                    task,
                    payload,
                    caller_key=caller_key,
                    depth=depth,
                )
                return self._result(ok=True, cls=cls, operation=operation, output=output, started=started)

            if cls.kind == REPOSITORY and operation == "save":
                target_class_id = payload.get("class_id")
                values = payload.get("values")
                if not target_class_id or not isinstance(values, dict):
                    raise OperationError("仓储 save 需要 payload.class_id 与 payload.values（对象）。")
                target_cls = self.workspace.require_class(str(target_class_id))
                if target_cls.is_bfo:
                    raise OperationError(
                        f"仓储 save 不能保存 BFO 2020 内置类「{target_cls.name}」，请指定自定义业务类。"
                    )
                self.workspace.instantiate(target_cls.id, values)
                new_inst = self.workspace.snapshot.instances[-1]
                record = self.records_snapshot().get(new_inst.id, {})
                output = {
                    "saved": True,
                    "repository": cls.name,
                    "instance_id": new_inst.id,
                    "class_id": target_cls.id,
                    "class_name": target_cls.name,
                    "record": record,
                    "values": dict(new_inst.values),
                }
                return self._result(ok=True, cls=cls, operation=operation, output=output, started=started)

            records = self.records_snapshot()
            output = execute_pure_operation(
                cls.kind,
                operation,
                payload,
                class_name=cls.name,
                class_id=cls.id,
                role=cls.agent_role,
                records=records,
            )
            return self._result(ok=True, cls=cls, operation=operation, output=output, started=started)
        except (OperationError, WorkspaceError) as exc:
            return self._result(ok=False, cls=cls, operation=operation, error=str(exc), error_code="operation_error", started=started)
        except Exception as exc:  # noqa: BLE001
            return self._result(ok=False, cls=cls, operation=operation, error=f"工具执行异常：{exc}", error_code="exception", started=started)

    def operation_hint(self, kind: str, operation: str) -> str:
        return f"{operation_label(kind, operation)}：{operation_description(kind, operation)}"

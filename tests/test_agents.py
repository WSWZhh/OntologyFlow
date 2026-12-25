"""Pydantic AI agent runtime: descriptors, offline FunctionModel runs, governance."""

from __future__ import annotations

import asyncio
import json

import pytest

from ontologyflow.agents.runtime import AgentDecision, AgentRuntime, AgentRuntimeError
from ontologyflow.flow.tools import ToolRuntime


def run(coro):
    return asyncio.run(coro)


@pytest.fixture()
def runtime(workspace) -> ToolRuntime:
    return ToolRuntime(workspace)


RISK_TOOLS = [
    "customer_describe",
    "product_describe",
    "order_describe",
    "order_repository_get",
    "order_repository_list",
    "order_repository_save",
    "pricing_service_run",
    "decision_agent_decide",
    "employee_quote_view_process",
]

DECISION_TOOLS = [
    "customer_describe",
    "product_describe",
    "order_describe",
    "order_repository_get",
    "order_repository_list",
    "order_repository_save",
    "pricing_service_run",
    "risk_agent_decide",
    "employee_quote_view_process",
    "boss_dashboard_present",
]


def test_agent_decision_schema() -> None:
    decision = AgentDecision(decision="approved", reason="ok")
    assert decision.confidence == 0.8
    assert decision.model_dump() == {"decision": "approved", "reason": "ok", "confidence": 0.8}
    with pytest.raises(Exception):
        AgentDecision(decision="x", reason="y", confidence=1.5)


def test_model_mode_and_description(runtime, monkeypatch) -> None:
    agents = runtime.agent_runtime
    assert agents.model_mode() == "offline"
    assert agents.is_offline() is True
    assert agents.model_description().startswith("离线 FunctionModel")
    assert "Pydantic AI" in agents.model_description()

    monkeypatch.setenv("ONTOLOGYFLOW_MODEL", "   ")
    assert agents.is_offline() is True

    monkeypatch.setenv("ONTOLOGYFLOW_MODEL", "Offline")
    assert agents.is_offline() is True

    monkeypatch.setenv("ONTOLOGYFLOW_MODEL", "openai:gpt-4o-mini")
    assert agents.model_mode() == "openai:gpt-4o-mini"
    assert agents.is_offline() is False
    assert agents.model_description() == "真实 LLM：openai:gpt-4o-mini（由 Pydantic AI 驱动）"


def test_allowed_classes_filters_by_matrix_and_excludes_self(runtime, workspace) -> None:
    agents = runtime.agent_runtime
    risk = workspace.require_class("cls_risk_agent")
    decision = workspace.require_class("cls_decision_agent")

    risk_allowed = {cls.id for cls in agents.allowed_classes(risk)}
    # worker can call domain models, repositories, services, employee views and agents,
    # but never BFO built-ins, boss views, or itself
    assert risk_allowed == {
        "cls_customer",
        "cls_product",
        "cls_order",
        "cls_order_repository",
        "cls_pricing_service",
        "cls_employee_quote_view",
        "cls_decision_agent",
    }
    assert risk.id not in risk_allowed
    assert "cls_boss_dashboard" not in risk_allowed
    assert not any(cid.startswith("BFO:") for cid in risk_allowed)

    decision_allowed = {cls.id for cls in agents.allowed_classes(decision)}
    assert decision_allowed == {
        "cls_customer",
        "cls_product",
        "cls_order",
        "cls_order_repository",
        "cls_pricing_service",
        "cls_employee_quote_view",
        "cls_boss_dashboard",
        "cls_risk_agent",
    }
    assert decision.id not in decision_allowed

    # second worker agent is visible to the first one, but still not itself
    second = workspace.add_class("AuditAgent", kind="agent", agent_role="worker")
    risk_allowed_2 = {cls.id for cls in agents.allowed_classes(risk)}
    assert second.id in risk_allowed_2
    assert risk.id not in risk_allowed_2
    assert second.id not in {cls.id for cls in agents.allowed_classes(second)}


def test_tool_descriptors_and_preview(runtime, workspace) -> None:
    agents = runtime.agent_runtime
    risk = workspace.require_class("cls_risk_agent")
    preview = agents.preview(risk)
    assert preview["caller_key"] == "agent:worker"
    assert preview["caller_label"] == "执行智能体"
    assert preview["tool_count"] == 9
    assert preview["is_decision_maker"] is False
    assert [d.name for d in preview["tools"]] == RISK_TOOLS
    assert "老板视图" not in preview["allowed_target_keys"]
    # the worker itself cannot call the boss view; the decision-maker agent it calls can
    assert preview["allowed_kinds"] == ["领域模型", "仓储", "服务", "决策智能体", "员工视图"]
    assert preview["model_description"].startswith("离线 FunctionModel")

    by_name = {d.name: d for d in preview["tools"]}
    assert by_name["order_repository_get"].kind == "repository"
    assert by_name["order_repository_get"].operation == "get"
    assert by_name["order_repository_get"].readonly is True
    assert by_name["order_repository_save"].readonly is False
    assert by_name["order_repository_save"].callee_key == "repository"
    assert by_name["decision_agent_decide"].kind == "agent"
    assert by_name["decision_agent_decide"].callee_role == "decision_maker"
    assert by_name["decision_agent_decide"].readonly is False
    assert by_name["decision_agent_decide"].callee_key == "agent:decision_maker"
    assert by_name["employee_quote_view_process"].readonly is True
    assert by_name["customer_describe"].readonly is True
    desc_dict = by_name["order_describe"].to_dict()
    assert desc_dict["python_name"] == "Order"
    assert desc_dict["class_id"] == "cls_order"
    assert "describe" in desc_dict["description"]

    decision = workspace.require_class("cls_decision_agent")
    d_preview = agents.preview(decision)
    assert d_preview["caller_key"] == "agent:decision_maker"
    assert d_preview["caller_label"] == "决策智能体"
    assert d_preview["tool_count"] == 10
    assert d_preview["is_decision_maker"] is True
    assert [d.name for d in d_preview["tools"]] == DECISION_TOOLS
    assert "老板视图" in d_preview["allowed_target_keys"]
    by_name = {d.name: d for d in d_preview["tools"]}
    assert by_name["risk_agent_decide"].callee_role == "worker"
    assert by_name["boss_dashboard_present"].kind == "boss_view"
    assert by_name["boss_dashboard_present"].callee_key == "boss_view"
    # self-recursion tool is never exposed
    assert "decision_agent_decide" not in by_name


def test_worker_agent_offline_run_with_instance_tool(runtime, workspace) -> None:
    risk = workspace.require_class("cls_risk_agent")
    payload = {"instance_id": "order_001", "total": 6936, "credit_limit": 50000, "customer_level": "VIP"}
    result = run(runtime.agent_runtime.run(risk, "评估订单风险", payload))

    assert result["decision"] == "approved"
    assert result["agent"] == "RiskAgent"
    assert result["agent_id"] == "cls_risk_agent"
    assert result["role"] == "worker"
    assert result["agent_mode"] == "pydantic-ai-offline"
    assert result["model"] == "offline · FunctionModel (Pydantic AI)"
    assert result["called_tools"] == ["order_repository_get"]
    assert result["allowed_tools"] == RISK_TOOLS
    assert result["task"] == "评估订单风险"
    assert isinstance(result["reason"], str) and "VIP" in result["reason"]
    trace = result["tool_trace"]
    assert len(trace) == 1
    assert trace[0]["tool_name"] == "order_repository_get"
    assert trace[0]["class_id"] == "cls_order_repository"
    assert trace[0]["kind"] == "repository"
    assert trace[0]["operation"] == "get"
    assert trace[0]["ok"] is True
    assert trace[0]["error"] is None
    assert trace[0]["duration_ms"] >= 0
    assert "华星科技" in trace[0]["result_preview"]
    assert trace[0]["result_preview"].startswith('{"order_id": "ORD-2026-001"')
    assert len(trace[0]["result_preview"]) <= 260


def test_worker_agent_offline_without_instance_uses_service_or_domain(runtime, workspace) -> None:
    risk = workspace.require_class("cls_risk_agent")
    with_instance = run(runtime.agent_runtime.run(risk, "任务", {"instance_id": "order_001"}))
    # payload has no total -> deterministic rule acknowledges, tool still called (repo get)
    assert with_instance["decision"] == "acknowledged"
    assert with_instance["called_tools"] == ["order_repository_get"]
    assert with_instance["tool_trace"][0]["ok"] is True

    without_instance = run(runtime.agent_runtime.run(risk, "任务", {}))
    assert without_instance["decision"] == "acknowledged"
    assert without_instance["called_tools"] == ["pricing_service_run"]
    assert without_instance["tool_trace"][0]["kind"] == "service"
    assert without_instance["tool_trace"][0]["ok"] is True


def test_decision_agent_offline_run_uses_all_kinds_and_nested_agent(runtime, workspace) -> None:
    decision = workspace.require_class("cls_decision_agent")
    payload = {"instance_id": "order_001", "total": 6936, "credit_limit": 50000, "customer_level": "VIP"}
    result = run(runtime.agent_runtime.run(decision, "是否批准订单？", payload))

    assert result["decision"] == "approved"
    assert result["agent"] == "DecisionAgent"
    assert result["role"] == "decision_maker"
    assert result["agent_mode"] == "pydantic-ai-offline"
    assert result["called_tools"] == [
        "order_repository_get",
        "pricing_service_run",
        "employee_quote_view_process",
        "customer_describe",
        "risk_agent_decide",
        "boss_dashboard_present",
    ]
    assert result["allowed_tools"] == DECISION_TOOLS
    assert set(result["allowed_kinds"]) == {"仓储", "领域模型", "服务", "员工视图", "执行智能体", "老板视图"}
    trace = result["tool_trace"]
    assert len(trace) == 6
    assert all(item["ok"] for item in trace)
    assert [item["kind"] for item in trace] == [
        "repository",
        "service",
        "employee_view",
        "domain_model",
        "agent",
        "boss_view",
    ]
    worker_call = trace[4]
    assert worker_call["tool_name"] == "risk_agent_decide"
    assert "RiskAgent" in worker_call["result_preview"]
    assert "approved" in worker_call["result_preview"]
    assert '"role": "worker"' in worker_call["result_preview"]
    briefing = trace[5]
    assert '"presented": true' in briefing["result_preview"]
    assert '"view": "BossDashboard"' in briefing["result_preview"]
    assert '"decision_label": "已批准"' in briefing["result_preview"]
    assert '"decision": "approved"' in briefing["result_preview"]


def test_decision_agent_offline_without_instance_uses_repository_list(runtime, workspace) -> None:
    decision = workspace.require_class("cls_decision_agent")
    result = run(runtime.agent_runtime.run(decision, "汇总当前业务", {}))
    assert result["decision"] == "acknowledged"
    assert result["called_tools"] == [
        "pricing_service_run",
        "employee_quote_view_process",
        "customer_describe",
        "risk_agent_decide",
        "boss_dashboard_present",
        "order_repository_list",
    ]
    assert all(item["ok"] for item in result["tool_trace"])


def test_max_tool_calls_truncates_offline_plan(runtime, workspace) -> None:
    decision = workspace.require_class("cls_decision_agent")
    result = run(
        runtime.agent_runtime.run(
            decision,
            "限制工具数",
            {"instance_id": "order_001", "total": 100},
            max_tool_calls=2,
        )
    )
    assert result["called_tools"] == ["order_repository_get", "pricing_service_run"]
    assert len(result["tool_trace"]) == 2
    zero = run(runtime.agent_runtime.run(decision, "零工具", {}, max_tool_calls=0))
    assert zero["called_tools"] == []
    assert zero["tool_trace"] == []
    assert zero["decision"] == "acknowledged"


def test_caller_permission_checks_for_agent_runtime(runtime, workspace) -> None:
    agents = runtime.agent_runtime
    risk = workspace.require_class("cls_risk_agent")
    decision = workspace.require_class("cls_decision_agent")

    # boss view may only talk to decision_maker agents
    with pytest.raises(AgentRuntimeError) as excinfo:
        run(agents.run(risk, "x", {}, caller_key="boss_view"))
    assert "禁止" in str(excinfo.value)
    assert "老板视图" in str(excinfo.value)

    allowed = run(agents.run(decision, "x", {"total": 100}, caller_key="boss_view"))
    assert allowed["decision"] == "approved"

    # service / domain model / agent callers follow the matrix as well
    assert run(agents.run(risk, "x", {"total": 100}, caller_key="service"))["decision"] == "approved"
    assert run(agents.run(decision, "x", {"total": 100}, caller_key="agent:worker"))["decision"] == "approved"
    with pytest.raises(AgentRuntimeError):
        run(agents.run(decision, "x", {}, caller_key="unknown:key"))
    with pytest.raises(AgentRuntimeError):
        run(agents.run(decision, "x", {}, caller_key="employee_view"))


def test_agent_runtime_guards(runtime, workspace) -> None:
    agents = runtime.agent_runtime
    with pytest.raises(AgentRuntimeError, match="不是智能体类"):
        run(agents.run(workspace.require_class("cls_order"), "x", {}))
    with pytest.raises(AgentRuntimeError, match="嵌套调用超过上限"):
        run(agents.run(workspace.require_class("cls_risk_agent"), "x", {}, depth=5))
    # depth == 4 is still allowed by the guard
    ok = run(agents.run(workspace.require_class("cls_risk_agent"), "x", {}, depth=4))
    assert ok["decision"] == "acknowledged"


def test_agent_runtime_direct_construction(workspace) -> None:
    agents = AgentRuntime(ToolRuntime(workspace))
    assert agents.workspace is workspace
    preview = agents.preview(workspace.require_class("cls_risk_agent"))
    assert preview["tool_count"] == 9


def test_ai_status_canonicalizes_custom_provider_alias_and_keeps_base_url(monkeypatch) -> None:
    from ontologyflow.repository.memory_repository import MemoryRepository
    from ontologyflow.services.workspace import StudioWorkspace

    for name in ("ONTOLOGYFLOW_MODEL", "ONTOLOGYFLOW_API_KEY", "OPENAI_COMPATIBLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    workspace = StudioWorkspace(MemoryRepository(), seed_if_empty=True)
    workspace.repository.save_settings(
        {
            "ai": {
                "model_spec": "openai-compatible:local-model",
                "base_url": "http://127.0.0.1:9999/v1",
            }
        }
    )
    runtime = ToolRuntime(workspace).agent_runtime
    status = runtime.ai_status()
    assert status["ready"] is False
    assert status["provider_key"] == "openai_compatible"
    assert status["base_url"] == "http://127.0.0.1:9999/v1"
    assert status["model_name"] == "local-model"
    assert "API Key" in status["error"]

    # Supplying the key in-process (e.g. from the GUI dialog) makes the saved Base URL usable.
    ready = runtime.configure_ai(api_key="k", persist=False)
    assert ready["ready"] is True
    assert ready["provider_key"] == "openai_compatible"
    assert ready["base_url"] == "http://127.0.0.1:9999/v1"


def test_ai_config_resolves_providers_and_hides_keys(monkeypatch) -> None:
    from ontologyflow.agents.model_config import (
        AIConfigError,
        build_model,
        compose_model_spec,
        provider_public_list,
        resolve_ai_config,
    )

    for name in (
        "ONTOLOGYFLOW_MODEL",
        "ONTOLOGYFLOW_API_KEY",
        "ONTOLOGYFLOW_BASE_URL",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "DASHSCOPE_API_KEY",
        "QWEN_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_COMPATIBLE_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    offline = resolve_ai_config("offline")
    assert offline.offline is True
    assert offline.description().startswith("离线 FunctionModel")
    assert "Pydantic AI" in offline.description()

    with pytest.raises(AIConfigError, match="提供商:模型名"):
        resolve_ai_config("gpt-4o-mini")
    with pytest.raises(AIConfigError, match="Base URL"):
        resolve_ai_config("openai-compatible:my-model", api_key="k")
    with pytest.raises(AIConfigError, match="DEEPSEEK_API_KEY"):
        resolve_ai_config("deepseek:deepseek-chat")

    deepseek = resolve_ai_config("deepseek:deepseek-chat", api_key="sk-secret-123")
    assert deepseek.provider_key == "deepseek"
    assert deepseek.model_name == "deepseek-chat"
    assert deepseek.base_url == "https://api.deepseek.com"
    assert deepseek.key_configured is True
    assert deepseek.api_key_source == "本次输入"
    assert "sk-secret-123" not in repr(deepseek)
    public = deepseek.public_dict()
    assert "sk-secret-123" not in json.dumps(public)
    assert "api_key" not in public
    assert deepseek.description() == "真实 LLM：deepseek:deepseek-chat（由 Pydantic AI 驱动）"

    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-openai")
    openai_cfg = resolve_ai_config("openai:gpt-4o-mini")
    assert openai_cfg.base_url is None
    assert openai_cfg.api_key == "sk-env-openai"
    assert "OPENAI_API_KEY" in openai_cfg.api_key_source
    assert "sk-env-openai" not in json.dumps(openai_cfg.public_dict())

    qwen = resolve_ai_config("qwen:qwen-plus", api_key="sk-qwen")
    assert qwen.base_url.startswith("https://dashscope.aliyuncs.com/")
    assert resolve_ai_config("dashscope:qwen-plus", api_key="sk-qwen").provider_key == "qwen"

    ollama = resolve_ai_config("ollama:qwen2.5:7b")
    assert ollama.base_url == "http://localhost:11434/v1"
    assert ollama.model_name == "qwen2.5:7b"
    assert ollama.api_key_source.startswith("本地占位")

    custom = resolve_ai_config(
        "openai-compatible:my-model", api_key="sk-local", base_url="http://127.0.0.1:9999/v1"
    )
    assert custom.provider_key == "openai_compatible"
    assert custom.base_url == "http://127.0.0.1:9999/v1"

    assert compose_model_spec("deepseek", "deepseek-reasoner") == "deepseek:deepseek-reasoner"
    assert compose_model_spec("offline", "ignored") == "offline"
    with pytest.raises(AIConfigError, match="模型名称不能为空"):
        compose_model_spec("deepseek", "  ")
    providers = provider_public_list()
    assert any(item["key"] == "openai" for item in providers)
    assert all("api_key" not in item for item in providers)

    # Real Pydantic AI model objects are constructed without any network request.
    from pydantic_ai.models.anthropic import AnthropicModel
    from pydantic_ai.models.google import GoogleModel
    from pydantic_ai.models.openai import OpenAIChatModel

    assert isinstance(build_model(deepseek), OpenAIChatModel)
    assert isinstance(build_model(custom), OpenAIChatModel)
    anthropic = resolve_ai_config("anthropic:claude-3-5-haiku-latest", api_key="sk-ant")
    assert isinstance(build_model(anthropic), AnthropicModel)
    google = resolve_ai_config("google:gemini-2.0-flash", api_key="sk-google")
    assert isinstance(build_model(google), GoogleModel)


def test_runtime_persists_non_secret_ai_config_and_loads_env_key(workspace, monkeypatch) -> None:
    for name in ("ONTOLOGYFLOW_API_KEY", "DEEPSEEK_API_KEY", "ONTOLOGYFLOW_MODEL"):
        monkeypatch.delenv(name, raising=False)
    agents = ToolRuntime(workspace).agent_runtime
    status = agents.configure_ai("deepseek:deepseek-chat", api_key="top-secret-key", persist=True)
    assert status["offline"] is False
    assert status["ready"] is True
    assert status["api_key_configured"] is True
    assert status["spec"] == "deepseek:deepseek-chat"
    assert agents.model_description() == "真实 LLM：deepseek:deepseek-chat（由 Pydantic AI 驱动）"

    settings = workspace.repository.load_settings()
    assert settings["ai"]["model_spec"] == "deepseek:deepseek-chat"
    assert "top-secret-key" not in json.dumps(settings)
    assert "top-secret-key" not in json.dumps(agents.ai_status())

    # A fresh runtime restores the saved model/base URL but never the in-memory key.
    fresh = ToolRuntime(workspace).agent_runtime
    assert fresh.model_mode() == "deepseek:deepseek-chat"
    fresh_status = fresh.ai_status()
    assert fresh_status["offline"] is False
    assert fresh_status["ready"] is False
    assert "DEEPSEEK_API_KEY" in fresh_status["error"]
    with pytest.raises(AgentRuntimeError, match="API Key"):
        run(fresh.run(workspace.require_class("cls_risk_agent"), "x", {}))

    # Error status still exposes provider alias, default Base URL and model name for the GUI.
    assert fresh_status["provider_key"] == "deepseek"
    assert fresh_status["provider_label"] == "DeepSeek"
    assert fresh_status["base_url"] == "https://api.deepseek.com"
    assert fresh_status["model_name"] == "deepseek-chat"

    # Supplying the key through a provider environment variable makes it ready again.
    monkeypatch.setenv("DEEPSEEK_API_KEY", "env-secret-key")
    fresh_env = ToolRuntime(workspace).agent_runtime
    env_status = fresh_env.ai_status()
    assert env_status["ready"] is True
    assert env_status["api_key_source"] == "环境变量 DEEPSEEK_API_KEY"
    assert "env-secret-key" not in json.dumps(env_status)

    # Switching back to offline is persisted too.
    offline_status = fresh_env.configure_ai("offline", persist=True)
    assert offline_status["offline"] is True
    assert workspace.repository.load_settings()["ai"]["model_spec"] == "offline"
    assert ToolRuntime(workspace).agent_runtime.model_mode() == "offline"

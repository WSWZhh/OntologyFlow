"""ToolRuntime permission choke point and pydantic-graph FlowRunner."""

from __future__ import annotations

import asyncio

import pytest

from ontologyflow.core.sample import build_sample_snapshot
from ontologyflow.flow.chain import FlowChainError
from ontologyflow.flow.runner import FlowRunner, run_flow_snapshot
from ontologyflow.flow.tools import ToolRuntime
from ontologyflow.repository.memory_repository import MemoryRepository


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# ToolRuntime
# ---------------------------------------------------------------------------

def test_records_snapshot_and_operation_hint(workspace) -> None:
    runtime = ToolRuntime(workspace)
    records = runtime.records_snapshot()
    assert set(records) == {"order_001", "customer_01", "product_01"}
    order = records["order_001"]
    assert order["instance_id"] == "order_001"
    assert order["class_id"] == "cls_order"
    assert order["class_name"] == "Order"
    assert order["kind"] == "domain_model"
    assert order["customer_name"] == "华星科技"
    assert "读取实例数据" in runtime.operation_hint("repository", "get")


def test_tool_runtime_error_codes(workspace) -> None:
    runtime = ToolRuntime(workspace)
    res = run(runtime.execute("ghost", "get", {}, caller_key=None))
    assert not res.ok and res.error_code == "missing_class"
    assert "找不到工具类" in res.error

    res = run(runtime.execute("BFO:0000001", "describe", {}, caller_key=None))
    assert not res.ok and res.error_code == "bfo_not_tool"
    assert "不能作为流程工具执行" in res.error

    res = run(runtime.execute("cls_pricing_service", "get", {}, caller_key=None))
    assert not res.ok and res.error_code == "invalid_operation"
    assert "不支持操作" in res.error
    assert "操作" in res.to_dict()["error"] or res.to_dict()["error_code"] == "invalid_operation"


@pytest.mark.parametrize(
    ("caller_key", "class_id", "operation"),
    [
        ("employee_view", "cls_pricing_service", "run"),
        ("repository", "cls_pricing_service", "run"),
        ("domain_model", "cls_order_repository", "list"),
        ("domain_model", "cls_pricing_service", "run"),
        ("service", "cls_boss_dashboard", "present"),
        ("agent:worker", "cls_boss_dashboard", "present"),
        ("boss_view", "cls_pricing_service", "run"),
        ("boss_view", "cls_risk_agent", "decide"),
        ("unknown:key", "cls_order", "describe"),
    ],
)
def test_tool_runtime_permission_denied(workspace, caller_key, class_id, operation) -> None:
    runtime = ToolRuntime(workspace)
    res = run(runtime.execute(class_id, operation, {"instance_id": "order_001"}, caller_key=caller_key))
    assert not res.ok
    assert res.error_code == "permission_denied"
    assert res.error.startswith("禁止：")


def test_tool_runtime_allowed_calls_with_caller_keys(workspace) -> None:
    runtime = ToolRuntime(workspace)
    # flow engine (caller_key=None) may orchestrate any non-BFO tool
    res = run(runtime.execute("cls_pricing_service", "run", {"price": 10, "quantity": 2}, caller_key=None))
    assert res.ok
    assert res.output["total"] == 20.0

    # domain model can call domain model
    res = run(runtime.execute("cls_order", "describe", {"instance_id": "order_001", "order_id": "ORD-1"}, caller_key="domain_model"))
    assert res.ok
    assert res.output["described"] is True
    assert res.output["model"] == "Order"

    # service can call service, repository, employee view, agents
    res = run(runtime.execute("cls_order_repository", "get", {"instance_id": "order_001"}, caller_key="service"))
    assert res.ok and res.output["found"] is True
    res = run(runtime.execute("cls_pricing_service", "run", {"price": 10}, caller_key="service"))
    assert res.ok
    res = run(runtime.execute("cls_employee_quote_view", "process", {"customer_name": "A"}, caller_key="service"))
    assert res.ok and res.output["processed"] is True
    res = run(runtime.execute("cls_risk_agent", "decide", {"total": 50}, caller_key="service"))
    assert res.ok and res.output["decision"] == "approved"

    # worker agent can call repository, service, employee view, decision agent
    res = run(runtime.execute("cls_decision_agent", "decide", {"instance_id": "order_001", "total": 100}, caller_key="agent:worker"))
    assert res.ok
    assert res.output["role"] == "decision_maker"

    # boss view talks to the decision-maker agent (which uses all tools internally)
    res = run(
        runtime.execute(
            "cls_decision_agent",
            "decide",
            {"instance_id": "order_001", "total": 6936, "credit_limit": 50000, "customer_level": "VIP"},
            caller_key="boss_view",
        )
    )
    assert res.ok
    assert res.output["decision"] == "approved"
    assert res.output["called_tools"] == [
        "order_repository_get",
        "pricing_service_run",
        "employee_quote_view_process",
        "customer_describe",
        "risk_agent_decide",
        "boss_dashboard_present",
    ]

    # decision agent can call everything including repository list and views
    res = run(runtime.execute("cls_boss_dashboard", "present", {"customer_name": "A", "total": 10}, caller_key="agent:decision_maker"))
    assert res.ok and res.output["presented"] is True


def test_tool_runtime_repository_save_creates_instance_and_rejects_bfo(workspace) -> None:
    runtime = ToolRuntime(workspace)
    before = len(workspace.snapshot.instances)
    res = run(
        runtime.execute(
            "cls_order_repository",
            "save",
            {"class_id": "cls_customer", "values": {"name": "新客户", "level": "VIP", "credit_limit": "20000"}},
            caller_key="agent:decision_maker",
        )
    )
    assert res.ok
    assert res.output["saved"] is True
    assert res.output["class_id"] == "cls_customer"
    assert res.output["class_name"] == "Customer"
    new_id = res.output["instance_id"]
    assert new_id.startswith("customer_")
    assert len(workspace.snapshot.instances) == before + 1
    saved = workspace.require_instance(new_id)
    assert saved.values["name"] == "新客户"
    assert saved.values["credit_limit"] == 20000.0
    assert res.output["record"]["name"] == "新客户"

    # BFO built-in classes cannot be target of repository save
    bfo = run(
        runtime.execute(
            "cls_order_repository",
            "save",
            {"class_id": "BFO:0000030", "values": {}},
            caller_key="agent:decision_maker",
        )
    )
    assert not bfo.ok
    assert bfo.error_code == "operation_error"
    assert "不能保存 BFO 2020 内置类" in bfo.error
    assert len(workspace.snapshot.instances) == before + 1

    missing_payload = run(runtime.execute("cls_order_repository", "save", {}, caller_key="agent:decision_maker"))
    assert not missing_payload.ok
    assert missing_payload.error_code == "operation_error"
    assert "需要 payload.class_id 与 payload.values" in missing_payload.error

    ghost_class = run(
        runtime.execute(
            "cls_order_repository",
            "save",
            {"class_id": "ghost", "values": {}},
            caller_key="agent:decision_maker",
        )
    )
    assert not ghost_class.ok
    assert ghost_class.error_code == "operation_error"
    assert "找不到类" in ghost_class.error

    bad_values = run(
        runtime.execute(
            "cls_order_repository",
            "save",
            {"class_id": "cls_customer", "values": {"credit_limit": "not-a-number"}},
            caller_key="agent:decision_maker",
        )
    )
    assert not bad_values.ok
    assert bad_values.error_code == "operation_error"


def test_tool_runtime_operation_errors(workspace) -> None:
    runtime = ToolRuntime(workspace)
    missing_inst = run(runtime.execute("cls_order_repository", "get", {}, caller_key=None))
    assert not missing_inst.ok
    assert missing_inst.error_code == "operation_error"
    assert "instance_id" in missing_inst.error

    ghost_inst = run(
        runtime.execute("cls_order_repository", "get", {"instance_id": "ghost"}, caller_key=None)
    )
    assert not ghost_inst.ok
    assert "不存在实例 ghost" in ghost_inst.error

    listed = run(runtime.execute("cls_order_repository", "list", {}, caller_key=None))
    assert listed.ok
    assert listed.output["count"] == 3


# ---------------------------------------------------------------------------
# FlowRunner introspection
# ---------------------------------------------------------------------------

def test_build_steps_and_validate_flow(workspace) -> None:
    runner = FlowRunner(workspace)
    flow = workspace.require_flow("flow_order_approval")
    steps = runner.build_steps(flow)
    assert [s["index"] for s in steps] == [1, 2, 3, 4, 5]
    assert [s["label"] for s in steps] == ["读取订单", "定价计算", "风控决策", "生成报价单", "老板看板呈现"]
    assert [s["class_name"] for s in steps] == [
        "OrderRepository",
        "PricingService",
        "RiskAgent",
        "EmployeeQuoteView",
        "BossDashboard",
    ]
    assert [s["python_name"] for s in steps] == [
        "OrderRepository",
        "PricingService",
        "RiskAgent",
        "EmployeeQuoteView",
        "BossDashboard",
    ]
    assert [s["operation"] for s in steps] == ["get", "run", "decide", "process", "present"]
    assert steps[2]["role"] == "worker"
    assert runner.validate_flow(flow) == (True, None)

    empty = workspace.add_flow("空")
    ok, error = runner.validate_flow(empty)
    assert ok is False and "还没有节点" in error

    broken = workspace.add_flow("断")
    workspace.add_flow_node(broken.id, "cls_pricing_service", 0, 0)
    workspace.add_flow_node(broken.id, "cls_employee_quote_view", 100, 0)
    ok, error = runner.validate_flow(broken)
    assert ok is False and "起始节点" in error


# ---------------------------------------------------------------------------
# FlowRunner execution
# ---------------------------------------------------------------------------

def test_run_order_approval_flow(workspace) -> None:
    runner = FlowRunner(workspace)
    events: list[dict] = []
    result = runner.run_sync("flow_order_approval", progress=events.append)

    assert result.flow_id == "flow_order_approval"
    assert result.flow_name == "订单定价与审批流程"
    assert result.ok is True
    assert result.error is None
    assert result.duration_ms >= 0
    assert result.initial_data == {"instance_id": "order_001"}
    assert len(result.steps) == 5
    assert len(result.trace) == 5
    assert result.data == result.output

    for index, event in enumerate(result.trace, start=1):
        assert event["index"] == index
        assert event["ok"] is True
        assert event["error"] is None
        assert event["error_code"] is None
        assert isinstance(event["output"], dict)
        assert event["duration_ms"] >= 0
        assert event["node_id"].startswith("n")

    out = result.output
    assert out["found"] is True
    assert out["record"]["order_id"] == "ORD-2026-001"
    assert out["unit_price"] == 680.0
    assert out["quantity"] == 12
    assert out["subtotal"] == 8160.0
    assert out["discount"] == 1224.0
    assert out["total"] == 6936.0
    assert out["pricing_rule"] == "VIP 客户 15% 折扣"
    assert out["decision"] == "approved"
    assert out["decision_label"] == "已批准"
    assert "VIP" in out["reason"]
    assert "报价单" in out["quote"]
    assert "华星科技" in out["quote"]
    assert "¥6,936.00" in out["quote"]
    assert "已批准" in out["quote"]
    assert out["presented"] is True
    assert out["brief"]["audience"] == "boss"
    assert out["brief"]["headline"] == "华星科技 · ¥6,936.00 · 已批准"
    assert "决策简报" in out["brief_text"]
    assert "华星科技" in out["brief_text"]

    agent_event = result.trace[2]
    assert agent_event["kind"] == "agent"
    assert agent_event["role"] == "worker"
    agent_out = agent_event["output"]
    assert agent_out["agent"] == "RiskAgent"
    assert agent_out["agent_mode"] == "pydantic-ai-offline"
    assert agent_out["role"] == "worker"
    assert agent_out["decision"] == "approved"
    assert agent_out["called_tools"] == ["order_repository_get"]
    assert len(agent_out["allowed_tools"]) == 9
    assert agent_out["tool_trace"][0]["tool_name"] == "order_repository_get"
    assert agent_out["tool_trace"][0]["ok"] is True
    assert "华星科技" in agent_out["tool_trace"][0]["result_preview"]

    # pydantic-graph progress callback fires start/end for each step in order
    assert len(events) == 10
    assert [e["event"] for e in events[::2]] == ["step_start"] * 5
    assert [e["event"] for e in events[1::2]] == ["step_end"] * 5
    assert [e["step"]["index"] if e["event"] == "step_start" else e["step"]["index"] for e in events] == [
        1, 1, 2, 2, 3, 3, 4, 4, 5, 5
    ]


def test_run_decision_agent_flow_uses_all_tool_kinds(workspace) -> None:
    runner = FlowRunner(workspace)
    result = runner.run_sync("flow_decision_agent")
    assert result.ok is True
    assert len(result.steps) == 4
    assert len(result.trace) == 4
    assert [t["kind"] for t in result.trace] == ["repository", "service", "agent", "boss_view"]
    agent_out = result.trace[2]["output"]
    assert agent_out["agent"] == "DecisionAgent"
    assert agent_out["role"] == "decision_maker"
    assert agent_out["decision"] == "approved"
    assert agent_out["called_tools"] == [
        "order_repository_get",
        "pricing_service_run",
        "employee_quote_view_process",
        "customer_describe",
        "risk_agent_decide",
        "boss_dashboard_present",
    ]
    assert set(agent_out["allowed_kinds"]) == {"仓储", "领域模型", "服务", "员工视图", "执行智能体", "老板视图"}
    assert all(tool["ok"] for tool in agent_out["tool_trace"])
    assert [tool["kind"] for tool in agent_out["tool_trace"]] == [
        "repository",
        "service",
        "employee_view",
        "domain_model",
        "agent",
        "boss_view",
    ]
    out = result.output
    assert out["total"] == 6936.0
    assert out["decision"] == "approved"
    assert out["decision_label"] == "已批准"
    assert out["brief"]["headline"] == "华星科技 · ¥6,936.00 · 已批准"


def test_flow_initial_data_and_node_params(workspace) -> None:
    flow = workspace.add_flow("快速报价")
    service = workspace.add_flow_node(flow.id, "cls_pricing_service", 0, 0)
    workspace.add_flow_node(flow.id, "cls_employee_quote_view", 100, 0)
    workspace.add_flow_node(flow.id, "cls_boss_dashboard", 200, 0)
    nodes = flow.nodes
    workspace.add_flow_edge(flow.id, service.id, nodes[1].id)
    workspace.add_flow_edge(flow.id, nodes[1].id, nodes[2].id)

    runner = FlowRunner(workspace)
    initial = {
        "price": 100,
        "quantity": 2,
        "customer_level": "VIP",
        "customer_name": "测试客户",
        "product_name": "测试产品",
    }
    result = runner.run_sync(flow.id, initial)
    assert result.ok is True
    assert result.initial_data == initial
    assert result.output["subtotal"] == 200.0
    assert result.output["discount"] == 30.0
    assert result.output["total"] == 170.0
    assert "测试客户" in result.output["quote"]
    assert "¥170.00" in result.output["quote"]
    assert result.output.get("decision") is None
    assert result.output["decision_label"] == "待处理"
    assert "测试客户 · ¥170.00 · 待处理" in result.output["brief"]["headline"]

    # node params override the merged context for that step
    workspace.update_flow_node(flow.id, service.id, params={"price": 10, "quantity": 1, "customer_level": "normal"})
    overridden = runner.run_sync(flow.id, initial)
    assert overridden.ok is True
    assert overridden.output["subtotal"] == 10.0
    assert overridden.output["discount"] == 0.0
    assert overridden.output["total"] == 10.0
    assert overridden.output["pricing_rule"] == "标准价（无折扣）"
    assert overridden.trace[0]["params"] == {"price": 10, "quantity": 1, "customer_level": "normal"}


def test_flow_failure_stops_chain_and_reports_trace(workspace) -> None:
    runner = FlowRunner(workspace)
    events: list[dict] = []
    result = runner.run_sync("flow_order_approval", {"instance_id": "missing"}, progress=events.append)
    assert result.ok is False
    assert result.error is not None
    assert "步骤「读取订单」失败" in result.error
    assert "仓储中不存在实例 missing" in result.error
    assert len(result.trace) == 1
    assert result.trace[0]["ok"] is False
    assert result.trace[0]["error_code"] == "operation_error"
    assert result.trace[0]["error"] == "仓储中不存在实例 missing。"
    assert result.data == {"instance_id": "missing"}
    assert result.output == {"instance_id": "missing"}
    assert len(result.steps) == 5
    assert [e["event"] for e in events] == ["step_start", "step_end"]


def test_flow_invalid_flow_results(workspace) -> None:
    runner = FlowRunner(workspace)
    missing = runner.run_sync("ghost")
    assert missing.ok is False
    assert missing.error == "找不到流程：ghost"
    assert missing.flow_name == ""

    empty = workspace.add_flow("空流程")
    result = runner.run_sync(empty.id)
    assert result.ok is False
    assert "还没有节点" in result.error
    assert result.trace == []
    assert result.steps == []
    assert result.output == {}

    broken = workspace.add_flow("断链")
    workspace.add_flow_node(broken.id, "cls_pricing_service", 0, 0)
    workspace.add_flow_node(broken.id, "cls_employee_quote_view", 100, 0)
    res = runner.run_sync(broken.id)
    assert res.ok is False
    assert "起始节点" in res.error


def test_run_flow_snapshot_helper() -> None:
    snapshot = build_sample_snapshot()
    result = run_flow_snapshot(snapshot, "flow_order_approval")
    assert result.ok is True
    assert result.output["total"] == 6936.0
    assert result.output["decision"] == "approved"
    # the helper works on an isolated workspace and does not mutate the snapshot's lists
    assert len(snapshot.instances) == 3


def test_flow_runner_async_interface(workspace) -> None:
    runner = FlowRunner(workspace)
    result = run(runner.run("flow_order_approval"))
    assert result.ok is True
    assert result.output["decision_label"] == "已批准"

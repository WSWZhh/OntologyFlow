"""Python code generation: dataclass models, pydantic-graph flows, standalone main."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ontologyflow.core import business_logic as business_logic_module
from ontologyflow.core.codegen import (
    ExportResult,
    export_snapshot,
    generate_python_files,
    preview_json,
    topological_classes,
)
from ontologyflow.core.model import AttributeSpec, ClassSpec, FlowEdgeSpec, FlowNodeSpec, FlowSpec, InstanceSpec, StudioSnapshot
from ontologyflow.core.sample import build_bfo_only_snapshot, build_sample_snapshot
from ontologyflow.core.validation import ValidationError

EXPORTED_FILES = {"models.py", "business_logic.py", "flows.py", "main.py", "README.md", "__init__.py"}


def _subprocess_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("PYTHONPATH", None)
    return env


def test_topological_classes_parent_first() -> None:
    snapshot = build_sample_snapshot()
    ordered = topological_classes(snapshot.classes)
    assert len(ordered) == len(snapshot.classes)
    positions = {cls.id: idx for idx, cls in enumerate(ordered)}
    for cls in snapshot.classes:
        if cls.parent_id:
            assert positions[cls.parent_id] < positions[cls.id]
    assert positions["BFO:0000001"] == 0

    # cycles do not hang and still emit every class once
    a = ClassSpec(id="a", name="A", parent_id="b")
    b = ClassSpec(id="b", name="B", parent_id="a")
    cyclic = topological_classes([a, b])
    assert {c.id for c in cyclic} == {"a", "b"}
    assert len(cyclic) == 2


def test_generated_files_parse_and_match_expected_structure() -> None:
    snapshot = build_sample_snapshot()
    files = generate_python_files(snapshot)
    assert set(files) == EXPORTED_FILES
    for name, content in files.items():
        if name.endswith(".py"):
            ast.parse(content, filename=name)
        assert content.endswith("\n")

    models = files["models.py"]
    assert "from __future__ import annotations" in models
    assert "class Entity:" in models
    assert "class Object(MaterialEntity):" in models
    assert "class Order(Object):" in models
    assert "BFO_ID: ClassVar[str | None] = 'BFO:0000001'" in models
    assert "IRI: ClassVar[str | None] = 'http://purl.obolibrary.org/obo/BFO_0000001'" in models
    assert "KIND: ClassVar[str] = 'repository'" in models
    assert "AGENT_ROLE: ClassVar[str | None] = 'decision_maker'" in models
    assert "order_id: str = 'ORD-001'" in models
    assert "quantity: int = 1" in models
    assert "price: float = 0.0" in models
    assert "order_001 = Order(" in models
    assert "INSTANCE_REGISTRY['order_001'] = order_001" in models
    assert "'class_id': 'cls_order', 'class_name': 'Order'" in models
    assert "INSTANCES: list[object] = list(INSTANCE_REGISTRY.values())" in models
    assert "CUSTOM_CLASS_IDS" in models
    assert models.count("cls_customer") >= 2

    assert files["business_logic.py"] == Path(business_logic_module.__file__).read_text(encoding="utf-8")

    flows = files["flows.py"]
    assert "from pydantic_graph import GraphBuilder, StepContext" in flows
    assert "FLOWS: list[dict[str, Any]] =" in flows
    assert "async def run_flow_order_approval(" in flows
    assert "async def run_flow_decision_agent(" in flows
    assert "FLOW_RUNNERS = {" in flows
    assert "'flow_order_approval': run_flow_order_approval" in flows
    assert "FLOW_NAMES = {" in flows
    assert "async def run_flow(flow_key: str" in flows
    assert "def run_flow_sync(flow_key: str" in flows
    assert "订单定价与审批流程" in flows

    main = files["main.py"]
    assert "async def demo_flows() -> None:" in main
    assert "def main() -> None:" in main
    assert "if __name__ == '__main__':" in main
    assert "models.Customer()" in main

    readme = files["README.md"]
    assert "类数量：45" in readme
    assert "实例数量：3" in readme
    assert "流程数量：2" in readme
    assert "python main.py" in readme

    assert "from . import business_logic, flows, models" in files["__init__.py"]


def test_preview_json_roundtrip() -> None:
    snapshot = build_sample_snapshot()
    data = json.loads(preview_json(snapshot))
    assert data["schema_version"] == 1
    assert len(data["classes"]) == 45
    assert len(data["flows"]) == 2
    assert StudioSnapshot.from_dict(data).to_dict() == snapshot.to_dict()


def test_generate_handles_collisions_chinese_names_and_duplicates() -> None:
    snapshot = build_bfo_only_snapshot()
    snapshot.classes.append(
        ClassSpec(
            id="cls_cn",
            name="订单",
            parent_id="BFO:0000030",
            kind="domain_model",
            namespace="企业",
            definition="中文类",
            attributes=[AttributeSpec("code", "str", "A")],
        )
    )
    snapshot.classes.append(
        ClassSpec(id="cls_obj2", name="Object", parent_id="BFO:0000030", kind="service")
    )
    snapshot.instances.append(InstanceSpec("inst_cn", "cls_cn", {"code": "X"}))
    files = generate_python_files(snapshot)
    models = files["models.py"]
    ast.parse(models)
    import hashlib

    hashed = "Class" + hashlib.sha1("订单".encode("utf-8")).hexdigest()[:6].upper()
    assert f"class {hashed}(Object):" in models
    assert "class Object_2(Object):" in models
    assert f"inst_cn = {hashed}(code='X')" in models


def test_export_snapshot_writes_files_and_reports_paths(tmp_path) -> None:
    snapshot = build_sample_snapshot()
    result = export_snapshot(snapshot, tmp_path / "generated")
    assert isinstance(result, ExportResult)
    output_dir = (tmp_path / "generated").resolve()
    assert result.output_dir == output_dir
    assert result.main_path == output_dir / "main.py"
    assert set(result.files) == EXPORTED_FILES
    assert {p.name for p in result.file_paths()} == EXPORTED_FILES
    for name, content in result.files.items():
        raw = (output_dir / name).read_bytes()
        assert b"\r\n" not in raw  # deterministic LF newlines
        assert raw.decode("utf-8") == content

    # re-exporting into the same directory overwrites cleanly
    again = export_snapshot(snapshot, output_dir)
    assert again.files == result.files


def test_invalid_snapshot_is_rejected_before_writing(tmp_path) -> None:
    snapshot = build_sample_snapshot()
    snapshot.flows.append(FlowSpec(id="bad", name="坏流程", nodes=[], edges=[FlowEdgeSpec("e", "a", "b")]))
    target = tmp_path / "should_not_exist"
    with pytest.raises(ValidationError, match="引用了不存在的节点"):
        export_snapshot(snapshot, target)
    assert not target.exists()


def test_exported_package_runs_standalone_via_main(tmp_path) -> None:
    output = tmp_path / "generated"
    export_snapshot(build_sample_snapshot(), output)
    proc = subprocess.run(
        [sys.executable, "main.py"],
        cwd=output,
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    assert proc.stderr == ""
    assert "OntologyFlow 生成代码演示" in out
    assert "已生成 45 个类（BFO 2020 内置 + 自定义扩展）" in out
    assert "BFO 2020 根类" in out and "Entity" in out
    assert "Customer() = Customer(name='匿名客户', level='normal', credit_limit=10000.0)" in out
    assert "order_001: Order(order_id='ORD-2026-001'" in out
    assert "▶ 流程：订单定价与审批流程" in out
    assert "读取订单 [OrderRepository.get] ✓" in out
    assert "生成报价单 [EmployeeQuoteView.process] ✓" in out
    assert "total: 6936.0" in out
    assert "decision: approved" in out
    assert "decision_label: 已批准" in out
    assert "▶ 流程：老板视图 · 决策智能体全工具流程" in out
    assert "老板决策智能体 [DecisionAgent.decide] ✓" in out
    assert "执行失败" not in out


def test_exported_package_import_and_flow_usage(tmp_path) -> None:
    output = tmp_path / "generated"
    export_snapshot(build_sample_snapshot(), output)
    script = """
import json
from dataclasses import asdict
import generated
from generated import flows, models

assert issubclass(models.Order, models.Object)
assert issubclass(models.Order, models.Entity)
assert issubclass(models.PricingService, models.Process)
assert models.Order.BFO_ID is None
assert models.Object.BFO_ID == "BFO:0000030"
assert models.Entity.IRI == "http://purl.obolibrary.org/obo/BFO_0000001"
assert models.CLASS_REGISTRY["cls_order"] is models.Order
assert models.CLASS_NAME_BY_ID["cls_order"] == "Order"
assert len(models.CLASS_REGISTRY) == 45
assert set(models.INSTANCE_REGISTRY) == {"customer_01", "product_01", "order_001"}

order = models.INSTANCE_REGISTRY["order_001"]
assert order.customer_name == "华星科技"
assert order.quantity == 12
assert asdict(order)["order_id"] == "ORD-2026-001"

new_order = models.Order(order_id="ORD-002", price=100.0, quantity=2, customer_level="normal")
assert new_order.order_id == "ORD-002"
assert new_order.status == "pending"
assert new_order.total == 0.0
assert isinstance(new_order, models.Object)

result = flows.run_flow_sync("flow_order_approval")
assert result["ok"] is True
assert result["output"]["total"] == 6936.0
assert result["output"]["decision"] == "approved"
assert [s["class_name"] for s in result["trace"]] == ["OrderRepository", "PricingService", "RiskAgent", "EmployeeQuoteView", "BossDashboard"]
assert all(s["ok"] for s in result["trace"])

by_name = flows.run_flow_sync("老板视图 · 决策智能体全工具流程")
assert by_name["flow_id"] == "flow_decision_agent"
assert by_name["output"]["decision_label"] == "已批准"

custom = flows.run_flow_sync(
    "flow_order_approval",
    {"instance_id": "order_001", "customer_level": "normal"},
)
assert custom["ok"] is True

agent_flow = flows.run_flow_sync("flow_decision_agent")
agent_step = agent_flow["trace"][2]
assert agent_step["class_name"] == "DecisionAgent"
assert agent_step["output"]["decision"] == "approved"
assert agent_step["output"]["role"] == "decision_maker"

try:
    flows.run_flow_sync("unknown-flow")
except KeyError as exc:
    assert "unknown-flow" in str(exc)
else:
    raise AssertionError("unknown flow must raise KeyError")

try:
    flows.run_flow_sync("flow_order_approval", {"instance_id": "missing"})
except RuntimeError as exc:
    assert "读取订单" in str(exc)
    assert "仓储中不存在实例 missing" in str(exc)
else:
    raise AssertionError("failing step must raise RuntimeError")

print("EXPORTED_OK")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "EXPORTED_OK" in proc.stdout
    assert proc.stderr == ""


def test_exported_package_with_custom_class_instance_and_flow(tmp_path) -> None:
    snapshot = build_sample_snapshot()
    snapshot.classes.append(
        ClassSpec(
            id="cls_vip_order",
            name="VipOrder",
            parent_id="cls_order",
            kind="domain_model",
            namespace="Enterprise",
            definition="VIP 订单",
            attributes=[AttributeSpec("vip_code", "str", "V0"), AttributeSpec("gift_wrap", "bool", True)],
        )
    )
    snapshot.instances.append(InstanceSpec("vip_01", "cls_vip_order", {"order_id": "ORD-VIP", "vip_code": "V8"}))
    flow = FlowSpec(
        id="flow_quick_quote",
        name="快速报价",
        description="服务定价 → 员工视图 → 老板看板",
        sample_input={
            "price": 100,
            "quantity": 2,
            "customer_level": "VIP",
            "customer_name": "演示客户",
            "product_name": "演示产品",
        },
        nodes=[
            FlowNodeSpec("q1", "cls_pricing_service", "run", "定价", "", {}, 0, 0),
            FlowNodeSpec("q2", "cls_employee_quote_view", "process", "报价", "", {}, 100, 0),
            FlowNodeSpec("q3", "cls_boss_dashboard", "present", "呈现", "", {}, 200, 0),
        ],
        edges=[FlowEdgeSpec("qe1", "q1", "q2"), FlowEdgeSpec("qe2", "q2", "q3")],
    )
    snapshot.flows.append(flow)
    files = generate_python_files(snapshot)
    assert "class VipOrder(Order):" in files["models.py"]
    assert "vip_01 = VipOrder(" in files["models.py"]
    assert "vip_code: str = 'V0'" in files["models.py"]
    assert "gift_wrap: bool = True" in files["models.py"]
    assert "async def run_flow_quick_quote(" in files["flows.py"]
    assert "快速报价" in files["flows.py"]
    assert "流程数量：3" in files["README.md"]

    output = tmp_path / "generated"
    export_snapshot(snapshot, output)
    script = """
import generated
from generated import flows, models

vip = models.INSTANCE_REGISTRY["vip_01"]
assert isinstance(vip, models.VipOrder)
assert isinstance(vip, models.Order)
assert vip.vip_code == "V8"
assert vip.gift_wrap is True
assert vip.customer_name == "匿名客户"  # inherited from Order default

result = flows.run_flow_sync("flow_quick_quote")
out = result["output"]
assert result["ok"] is True
assert out["subtotal"] == 200.0
assert out["discount"] == 30.0
assert out["total"] == 170.0
assert "演示客户" in out["quote"]
assert out["brief"]["headline"] == "演示客户 · ¥170.00 · 待处理"

override = flows.run_flow_sync("flow_quick_quote", {"price": 10, "quantity": 1})
assert override["output"]["total"] == 10.0
assert override["output"]["pricing_rule"] == "标准价（无折扣）"
print("CUSTOM_OK")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "CUSTOM_OK" in proc.stdout


def test_bfo_only_export_runs(tmp_path) -> None:
    output = tmp_path / "bfo_generated"
    result = export_snapshot(build_bfo_only_snapshot(), output)
    assert "类数量：36" in result.files["README.md"]
    assert "实例数量：0" in result.files["README.md"]
    assert "流程数量：0" in result.files["README.md"]
    assert "FLOW_RUNNERS = {" in result.files["flows.py"]
    assert "async def run_flow(flow_key: str" in result.files["flows.py"]
    ast.parse(result.files["main.py"])
    proc = subprocess.run(
        [sys.executable, "main.py"],
        cwd=output,
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "已生成 36 个类" in proc.stdout
    assert "-- 运行业务流程（pydantic-graph）--" in proc.stdout
    assert "执行失败" not in proc.stdout

"""StudioWorkspace: class / instance / flow CRUD, guards, templates and export."""

from __future__ import annotations

import pytest

from ontologyflow.core.business_logic import OperationError
from ontologyflow.core.layout import (
    ONTOLOGY_MARGIN,
    ONTOLOGY_NODE_H,
    ONTOLOGY_NODE_W,
    ONTOLOGY_ROW_GAP,
    layout_flow_chain,
    layout_ontology,
    ontology_bounds,
)
from ontologyflow.core.model import AttributeSpec
from ontologyflow.core.ontology import all_attributes, ancestry, bfo_ancestry, instance_label, top_bfo_id
from ontologyflow.repository.memory_repository import MemoryRepository
from ontologyflow.flow.chain import FlowChainError, ordered_flow_nodes
from ontologyflow.flow.templates import (
    DEFAULT_TOOL_CHAIN,
    STANDARD_CHAIN_KINDS,
    append_class_chain,
    append_default_chain,
    chain_hint,
)
from ontologyflow.services.workspace import StudioWorkspace, WorkspaceError, normalize_namespace_input


# ---------------------------------------------------------------------------
# Lookups, stats, layout
# ---------------------------------------------------------------------------

def test_sample_workspace_stats_and_lookups(workspace) -> None:
    assert workspace.stats() == {
        "classes": 45,
        "bfo_classes": 36,
        "custom_classes": 9,
        "instances": 3,
        "flows": 2,
        "bfo_edges": 35,
    }
    assert workspace.require_class("cls_order").name == "Order"
    with pytest.raises(WorkspaceError, match="找不到类"):
        workspace.require_class("ghost")
    assert workspace.instance_by_id("order_001").class_id == "cls_order"
    with pytest.raises(WorkspaceError, match="找不到实例"):
        workspace.require_instance("ghost")
    assert workspace.flow_by_id("flow_order_approval").name == "订单定价与审批流程"
    with pytest.raises(WorkspaceError, match="找不到流程"):
        workspace.require_flow("ghost")

    tool_ids = {cls.id for cls in workspace.tool_classes()}
    assert len(tool_ids) == 9
    assert "BFO:0000001" not in tool_ids

    assert [cls.name for cls in workspace.ancestry("cls_order")] == [
        "entity",
        "continuant",
        "independent continuant",
        "material entity",
        "object",
        "Order",
    ]
    assert [cls.bfo_id for cls in workspace.bfo_ancestry("cls_order")] == [
        "BFO:0000001",
        "BFO:0000002",
        "BFO:0000004",
        "BFO:0000040",
        "BFO:0000030",
    ]
    assert [a.name for a in workspace.all_attributes("cls_order")] == [
        "order_id",
        "customer_name",
        "customer_level",
        "product_name",
        "price",
        "quantity",
        "credit_limit",
        "status",
        "total",
    ]
    order = workspace.require_instance("order_001")
    assert workspace.label_for_instance(order) == "Order · 华星科技"
    assert len(workspace.instances_for_class("cls_order")) == 1
    assert len(workspace.instances_for_class("cls_customer")) == 1
    assert len(workspace.eobjects()) == 3


def test_ontology_and_flow_layout_helpers(workspace) -> None:
    classes = workspace.snapshot.classes
    positions = layout_ontology(classes)
    assert len(positions) == 45
    assert len(set(positions.values())) == 45
    assert positions["BFO:0000001"] == (ONTOLOGY_MARGIN, ONTOLOGY_MARGIN)
    min_x, min_y, max_x, max_y = ontology_bounds(classes)
    assert min_x >= 0 and min_y >= 0
    assert max_x > min_x and max_y > min_y
    # deterministic
    again = layout_ontology(classes)
    assert positions == again
    assert layout_ontology([]) == {}
    # second layer is directly to the right of the root and rows step by node height + gap
    assert positions["BFO:0000002"][0] == ONTOLOGY_MARGIN + ONTOLOGY_NODE_W + 64.0
    ys = sorted({y for (x, y) in positions.values() if x == ONTOLOGY_MARGIN})
    assert ys == [ONTOLOGY_MARGIN]
    assert ontology_bounds([]) == (0.0, 0.0, 0.0, 0.0)

    chain = layout_flow_chain(3, x0=10, y0=20, dx=100)
    assert chain == [(10, 20), (110, 20), (210, 20)]
    assert normalize_namespace_input("acme sales") == "Acme.Sales"
    assert normalize_namespace_input("") == "Enterprise"


def test_top_bfo_id_and_instance_label(workspace) -> None:
    classes = workspace.snapshot.classes
    assert top_bfo_id(classes, "cls_order") == "BFO:0000002"  # continuant branch
    assert top_bfo_id(classes, "cls_pricing_service") == "BFO:0000003"  # occurrent branch
    assert top_bfo_id(classes, "BFO:0000001") == "BFO:0000001"
    assert top_bfo_id(classes, "ghost") is None
    assert ancestry(classes, "ghost") == []
    assert instance_label(type("I", (), {"id": "x", "class_id": "cls_order", "values": {}})(), classes) == "x"
    # cyclic ancestry is cycle-safe
    from ontologyflow.core.model import ClassSpec

    a = ClassSpec(id="a", name="A", parent_id="b")
    b = ClassSpec(id="b", name="B", parent_id="a")
    assert len(ancestry([a, b], "a")) == 2
    assert all_attributes([a, b], "a") == []


# ---------------------------------------------------------------------------
# Classes
# ---------------------------------------------------------------------------

def test_add_class_defaults_and_persistence(workspace) -> None:
    before = workspace.repository.save_count
    cls = workspace.add_class(
        "Invoice",
        parent_id="cls_order",
        kind="domain_model",
        definition="发票",
        examples="INV-1",
        attributes=[AttributeSpec("invoice_no", "str", "INV-001"), AttributeSpec("amount", "float", "12.5")],
    )
    assert cls.id.startswith("cls_")
    assert cls.name == "Invoice"
    assert cls.namespace == "Enterprise"
    assert cls.parent_id == "cls_order"
    assert cls.agent_role is None
    assert cls.attributes[0].default == "INV-001"
    assert cls.attributes[1].default == 12.5
    assert isinstance(cls.attributes[1].default, float)
    # auto layout places child to the right and below parent
    parent = workspace.require_class("cls_order")
    assert cls.x > parent.x
    assert cls.y > parent.y
    assert workspace.repository.save_count == before + 1
    assert workspace.class_by_id(cls.id) is cls
    assert cls.id in workspace.runtime.eclasses

    # duplicate name gets an automatic suffix
    second = workspace.add_class("Invoice", kind="service")
    assert second.name == "Invoice 2"
    # explicit final name refuses duplicates
    with pytest.raises(WorkspaceError, match="已存在同名类"):
        workspace.add_class("Invoice", kind="service", name_is_final=True)
    # blank names fall back to NewClass
    blank = workspace.add_class("   ", kind="service")
    assert blank.name == "NewClass"


def test_add_class_validation_errors(workspace) -> None:
    with pytest.raises(WorkspaceError, match="架构类型不合法"):
        workspace.add_class("Bad", kind="bfo")
    with pytest.raises(WorkspaceError, match="找不到类"):
        workspace.add_class("Bad", parent_id="ghost")
    with pytest.raises(WorkspaceError, match="智能体角色不合法"):
        workspace.add_class("Bad", kind="agent", agent_role="boss")
    agent = workspace.add_class("MyWorker", kind="agent", agent_role="worker")
    assert agent.agent_role == "worker"
    default_agent = workspace.add_class("DefaultWorker", kind="agent")
    assert default_agent.agent_role == "worker"
    decision = workspace.add_class("MyDecider", kind="agent", agent_role="decision_maker")
    assert decision.agent_role == "decision_maker"
    service = workspace.add_class("MyService", kind="service", agent_role="decision_maker")
    assert service.agent_role is None  # forced to None for non-agent kinds

    with pytest.raises(WorkspaceError, match="snake_case"):
        workspace.add_class("BadAttr", attributes=[AttributeSpec("Bad-Name", "str", "")])
    with pytest.raises(WorkspaceError, match="重复定义"):
        workspace.add_class(
            "DupAttr",
            attributes=[AttributeSpec("x", "int", 0), AttributeSpec("x", "int", 1)],
        )
    with pytest.raises(WorkspaceError, match="不受支持"):
        workspace.add_class("BadType", attributes=[AttributeSpec("x", "decimal", 0)])
    with pytest.raises(WorkspaceError, match="整数"):
        workspace.add_class("BadDefault", attributes=[AttributeSpec("x", "int", "abc")])
    with pytest.raises(WorkspaceError, match="与继承自父类的属性冲突"):
        workspace.add_class(
            "Clash",
            parent_id="cls_order",
            attributes=[AttributeSpec("order_id", "str", "X")],
        )


def test_add_class_explicit_position_and_collision(workspace) -> None:
    cls = workspace.add_class("Positioned", x=123.0, y=456.0)
    assert (cls.x, cls.y) == (123.0, 456.0)
    # auto position avoids overlapping an existing node by stepping down
    other = workspace.add_class("AvoidOverlap", x=None, y=None)
    assert (other.x, other.y) != (123.0, 456.0)


def test_update_class_details(workspace) -> None:
    flow = workspace.require_flow("flow_order_approval")
    pricing_node = next(n for n in flow.nodes if n.class_id == "cls_pricing_service")
    assert pricing_node.operation == "run"

    cls = workspace.require_class("cls_pricing_service")
    updated = workspace.update_class_details(
        cls.id,
        name="PricingEngine",
        namespace="Acme.Sales",
        parent_id="cls_order",
        kind="domain_model",
        agent_role="decision_maker",
        definition="新定义",
        examples="新示例",
        attributes=[AttributeSpec("factor", "float", 1.0)],
    )
    assert updated.name == "PricingEngine"
    assert updated.namespace == "Acme.Sales"
    assert updated.parent_id == "cls_order"
    assert updated.kind == "domain_model"
    assert updated.agent_role is None
    assert updated.definition == "新定义"
    assert updated.attributes[0].name == "factor"
    # flow node keeps its custom label but its operation is synchronised
    assert pricing_node.label == "定价计算"
    assert pricing_node.operation == "describe"
    # nodes labelled with the class name follow renames
    flow2 = workspace.add_flow("名称同步")
    product_node = workspace.add_flow_node(flow2.id, "cls_product", 0, 0)
    assert product_node.label == "Product"
    workspace.update_class_details(
        "cls_product",
        name="Goods",
        namespace="Enterprise",
        parent_id="BFO:0000030",
        kind="domain_model",
        agent_role=None,
        definition="商品",
        examples="",
        attributes=[],
    )
    assert product_node.label == "Goods"
    # inherited attribute clash is detected on update as well
    with pytest.raises(WorkspaceError, match="与继承自父类的属性冲突"):
        workspace.update_class_details(
            cls.id,
            name="PricingEngine",
            namespace="Acme.Sales",
            parent_id="cls_order",
            kind="domain_model",
            agent_role=None,
            definition="",
            examples="",
            attributes=[AttributeSpec("order_id", "str", "x")],
        )


def test_update_class_details_errors(workspace) -> None:
    with pytest.raises(WorkspaceError, match="只读"):
        workspace.update_class_details(
            "BFO:0000001",
            name="x",
            namespace="Bfo2020",
            parent_id=None,
            kind="bfo",
            agent_role=None,
            definition="",
            examples="",
            attributes=[],
        )
    base = dict(namespace="Enterprise", parent_id=None, kind="domain_model", agent_role=None, definition="", examples="", attributes=[])
    with pytest.raises(WorkspaceError, match="类名不能为空"):
        workspace.update_class_details("cls_customer", name="  ", **base)
    with pytest.raises(WorkspaceError, match="已存在同名类"):
        workspace.update_class_details("cls_customer", name="Order", **base)
    with pytest.raises(WorkspaceError, match="命名空间不能为空"):
        workspace.update_class_details("cls_customer", name="Customer", **{**base, "namespace": " "})
    with pytest.raises(WorkspaceError, match="架构类型不合法"):
        workspace.update_class_details("cls_customer", name="Customer", **{**base, "kind": "nope"})
    with pytest.raises(WorkspaceError, match="智能体角色不合法"):
        workspace.update_class_details("cls_customer", name="Customer", **{**base, "kind": "agent", "agent_role": "x"})
    with pytest.raises(WorkspaceError, match="不能继承自己"):
        workspace.update_class_details("cls_customer", name="Customer", **{**base, "parent_id": "cls_customer"})

    # descendant cycle guard
    child = workspace.add_class("ChildOfCustomer", parent_id="cls_customer", kind="domain_model")
    grand = workspace.add_class("GrandChild", parent_id=child.id, kind="domain_model")
    with pytest.raises(WorkspaceError, match="后代"):
        workspace.update_class_details(child.id, name="ChildOfCustomer", **{**base, "parent_id": grand.id})

    # custom label on a flow node is preserved across rename
    flow = workspace.add_flow("标签保留")
    node = workspace.add_flow_node(flow.id, "cls_customer", 0, 0, label="我的客户步骤")
    workspace.update_class_details("cls_customer", name="Client", **base)
    assert node.label == "我的客户步骤"
    assert ws_customer_name(workspace) == "Client"


def ws_customer_name(workspace) -> str:
    return workspace.require_class("cls_customer").name


def test_add_and_remove_attribute(workspace) -> None:
    cls = workspace.add_attribute("cls_order", "remark", "str", "无")
    assert cls.attributes[-1].name == "remark"
    inst = workspace.instantiate("cls_order", {"order_id": "ORD-R", "remark": "加急"})
    assert inst.values["remark"] == "加急"
    # inherited attribute values show up through PyEcore validation as well
    with pytest.raises(WorkspaceError, match="整数"):
        workspace.instantiate("cls_order", {"quantity": "many"})

    workspace.remove_attribute("cls_order", "remark")
    assert "remark" not in workspace.require_instance(inst.id).values
    assert "remark" not in workspace.require_instance("order_001").values
    with pytest.raises(WorkspaceError, match="没有自身属性"):
        workspace.remove_attribute("cls_order", "remark")
    with pytest.raises(WorkspaceError, match="只读"):
        workspace.add_attribute("BFO:0000001", "x", "str", "")
    with pytest.raises(WorkspaceError, match="只读"):
        workspace.remove_attribute("BFO:0000001", "x")


def test_delete_class_lifts_children_and_cleans_references(workspace) -> None:
    parent = workspace.add_class("ParentTool", parent_id="BFO:0000030", kind="service")
    child = workspace.add_class("ChildTool", parent_id=parent.id, kind="service")
    inst = workspace.instantiate(parent.id, {})
    flow = workspace.add_flow("删除级联")
    n1 = workspace.add_flow_node(flow.id, parent.id, 0, 0)
    n2 = workspace.add_flow_node(flow.id, child.id, 100, 0)
    n3 = workspace.add_flow_node(flow.id, "cls_pricing_service", 200, 0)
    workspace.add_flow_edge(flow.id, n1.id, n2.id)
    workspace.add_flow_edge(flow.id, n2.id, n3.id)

    workspace.delete_class(parent.id)
    assert workspace.class_by_id(parent.id) is None
    assert workspace.class_by_id(child.id).parent_id == "BFO:0000030"
    assert workspace.instance_by_id(inst.id) is None
    assert [n.id for n in flow.nodes] == [n2.id, n3.id]
    assert [(e.source, e.target) for e in flow.edges] == [(n2.id, n3.id)]

    with pytest.raises(WorkspaceError, match="不能删除"):
        workspace.delete_class("BFO:0000001")
    with pytest.raises(WorkspaceError, match="找不到类"):
        workspace.delete_class("ghost")


def test_move_class_persists(workspace) -> None:
    before = workspace.repository.save_count
    workspace.move_class("cls_order", 321.0, 654.0)
    moved = workspace.require_class("cls_order")
    assert (moved.x, moved.y) == (321.0, 654.0)
    assert workspace.repository.save_count == before + 1
    with pytest.raises(WorkspaceError):
        workspace.move_class("ghost", 0, 0)


def test_auto_layout_ontology_restores_grid(workspace) -> None:
    workspace.move_class("cls_order", 999.0, 999.0)
    workspace.auto_layout_ontology()
    order = workspace.require_class("cls_order")
    assert (order.x, order.y) != (999.0, 999.0)


# ---------------------------------------------------------------------------
# Instances
# ---------------------------------------------------------------------------

def test_bfo_classes_cannot_be_instantiated(workspace) -> None:
    with pytest.raises(WorkspaceError, match="不能实例化"):
        workspace.instantiate("BFO:0000030", {})
    with pytest.raises(WorkspaceError, match="不能实例化"):
        workspace.instantiate("BFO:0000001", {"name": "x"})


def test_instantiate_order_defaults_and_sequence(workspace) -> None:
    first = workspace.instantiate("cls_order", {"order_id": "ORD-002", "quantity": "3", "price": "12.5"})
    assert first.id == "order_02"
    assert first.class_id == "cls_order"
    assert first.values["order_id"] == "ORD-002"
    assert first.values["quantity"] == 3 and isinstance(first.values["quantity"], int)
    assert first.values["price"] == 12.5 and isinstance(first.values["price"], float)
    assert first.values["customer_name"] == "匿名客户"
    assert first.values["credit_limit"] == 50000.0
    assert first.values["status"] == "pending"

    second = workspace.instantiate("cls_order", {})
    assert second.id == "order_03"
    assert second.values["order_id"] == "ORD-001"

    with pytest.raises(WorkspaceError, match="未知属性"):
        workspace.instantiate("cls_order", {"ghost": 1})
    with pytest.raises(WorkspaceError, match="整数"):
        workspace.instantiate("cls_order", {"quantity": "abc"})
    with pytest.raises(WorkspaceError, match="找不到类"):
        workspace.instantiate("ghost", {})


def test_instance_update_delete_and_inheritance(workspace) -> None:
    vip_order = workspace.add_class(
        "VipOrder",
        parent_id="cls_order",
        kind="domain_model",
        attributes=[AttributeSpec("vip_code", "str", "V0"), AttributeSpec("gift", "bool", False)],
    )
    inst = workspace.instantiate(vip_order.id, {"order_id": "ORD-V", "vip_code": "V9", "gift": "是"})
    assert inst.id == "vip_order_01"
    assert inst.values["order_id"] == "ORD-V"
    assert inst.values["vip_code"] == "V9"
    assert inst.values["gift"] is True
    assert inst.values["customer_name"] == "匿名客户"  # inherited default
    eobj = workspace.runtime.instantiate_spec(inst).eobject
    assert workspace.runtime.is_instance_of(eobj, vip_order.id)
    assert workspace.runtime.is_instance_of(eobj, "cls_order")
    assert workspace.runtime.is_instance_of(eobj, "BFO:0000030")

    updated = workspace.update_instance(inst.id, {"gift": "否", "quantity": "7"})
    assert updated.values["gift"] is False
    assert updated.values["quantity"] == 7
    assert updated.values["order_id"] == "ORD-V"  # merged, not overwritten
    with pytest.raises(WorkspaceError, match="整数"):
        workspace.update_instance(inst.id, {"quantity": "lots"})
    assert workspace.require_instance(inst.id).values["quantity"] == 7
    with pytest.raises(WorkspaceError, match="找不到实例"):
        workspace.update_instance("ghost", {})

    workspace.delete_instance(inst.id)
    assert workspace.instance_by_id(inst.id) is None
    with pytest.raises(WorkspaceError, match="找不到实例"):
        workspace.delete_instance(inst.id)


# ---------------------------------------------------------------------------
# Flows
# ---------------------------------------------------------------------------

def test_flow_crud_and_unique_names(workspace) -> None:
    first = workspace.add_flow("新流程")
    assert first.id.startswith("flow_")
    assert first.name == "新流程"
    second = workspace.add_flow("新流程")
    assert second.name == "新流程 2"
    unnamed = workspace.add_flow("   ")
    assert unnamed.name == "新流程 3"
    with pytest.raises(WorkspaceError, match="已存在同名流程"):
        workspace.update_flow_meta(second.id, name="新流程")
    with pytest.raises(WorkspaceError, match="流程名称不能为空"):
        workspace.update_flow_meta(first.id, name="  ")
    with pytest.raises(WorkspaceError, match="JSON 对象"):
        workspace.update_flow_meta(first.id, sample_input=[1, 2])  # type: ignore[arg-type]
    # failed metadata update must be atomic (no partial rename/description change)
    with pytest.raises(WorkspaceError, match="JSON 对象"):
        workspace.update_flow_meta(second.id, name="不应生效", description="不应生效", sample_input=[1])
    assert second.name == "新流程 2"
    assert second.description == ""
    updated = workspace.update_flow_meta(
        first.id, name="重命名流程", description=" 描述 ", sample_input={"x": 1}
    )
    assert updated.name == "重命名流程"
    assert updated.description == "描述"
    assert updated.sample_input == {"x": 1}
    workspace.delete_flow(first.id)
    assert workspace.flow_by_id(first.id) is None
    with pytest.raises(WorkspaceError, match="找不到流程"):
        workspace.delete_flow(first.id)


def test_flow_node_operations(workspace) -> None:
    flow = workspace.add_flow("节点测试")
    node = workspace.add_flow_node(flow.id, "cls_pricing_service", 10, 20, params={"price": 5})
    assert node.operation == "run"
    assert node.label == "PricingService"
    assert node.description == "PricingService"
    assert node.params == {"price": 5}

    with pytest.raises(WorkspaceError, match="BFO 2020 内置类不能作为流程工具节点"):
        workspace.add_flow_node(flow.id, "BFO:0000001", 0, 0)
    with pytest.raises(WorkspaceError, match="操作 'get' 不适用"):
        workspace.add_flow_node(flow.id, "cls_pricing_service", 0, 0, operation="get")
    with pytest.raises(WorkspaceError, match="找不到类"):
        workspace.add_flow_node(flow.id, "ghost", 0, 0)

    agent_node = workspace.add_flow_node(flow.id, "cls_risk_agent", 100, 20)
    assert agent_node.operation == "decide"
    view_node = workspace.add_flow_node(flow.id, "cls_employee_quote_view", 200, 20)
    assert view_node.operation == "process"

    # update fields + class switch
    changed = workspace.update_flow_node(
        flow.id,
        view_node.id,
        class_id="cls_pricing_service",
        params={"unit_price": 2},
        label="改为服务",
        description="新描述",
        x=222.0,
        y=33.0,
    )
    assert changed.class_id == "cls_pricing_service"
    assert changed.operation == "run"  # old "process" is invalid on service -> default
    assert changed.label == "改为服务"
    assert changed.description == "新描述"
    assert changed.params == {"unit_price": 2}
    assert (changed.x, changed.y) == (222.0, 33.0)

    # switching to the same class keeps a valid explicit operation
    same = workspace.update_flow_node(flow.id, changed.id, class_id="cls_pricing_service", operation="run")
    assert same.operation == "run"

    with pytest.raises(WorkspaceError, match="不支持的节点字段"):
        workspace.update_flow_node(flow.id, node.id, bogus=1)
    with pytest.raises(WorkspaceError, match="找不到节点"):
        workspace.update_flow_node(flow.id, "ghost", label="x")
    with pytest.raises(WorkspaceError, match="不适用"):
        workspace.update_flow_node(flow.id, node.id, operation="get")
    assert node.operation == "run"  # failed update must not mutate the node
    with pytest.raises(WorkspaceError, match="节点名称不能为空"):
        workspace.update_flow_node(flow.id, node.id, label="  ")
    assert node.label == "PricingService"
    with pytest.raises(WorkspaceError, match="节点参数必须是 JSON 对象"):
        workspace.update_flow_node(flow.id, node.id, params=["bad"])
    with pytest.raises(WorkspaceError, match="BFO 2020 内置类不能作为流程工具节点"):
        workspace.update_flow_node(flow.id, node.id, class_id="BFO:0000001")

    removed = workspace.remove_flow_node(flow.id, node.id)
    assert removed == node.id
    with pytest.raises(WorkspaceError, match="找不到节点"):
        workspace.remove_flow_node(flow.id, node.id)


def test_flow_edge_rules_and_cycle_guard(workspace) -> None:
    flow = workspace.add_flow("连线测试")
    nodes = [
        workspace.add_flow_node(flow.id, "cls_order_repository", i * 100, 0)
        for i in range(4)
    ]
    a, b, c, d = [n.id for n in nodes]
    edge_ab = workspace.add_flow_edge(flow.id, a, b, label=" 下一步 ")
    assert edge_ab.label == "下一步"
    assert edge_ab.id.startswith("e_")

    with pytest.raises(WorkspaceError, match="已经存在连线"):
        workspace.add_flow_edge(flow.id, a, b)
    with pytest.raises(WorkspaceError, match="不能指向节点自身"):
        workspace.add_flow_edge(flow.id, c, c)
    with pytest.raises(WorkspaceError, match="已有后继"):
        workspace.add_flow_edge(flow.id, a, c)
    workspace.add_flow_edge(flow.id, b, c)
    with pytest.raises(WorkspaceError, match="已有前驱"):
        workspace.add_flow_edge(flow.id, d, c)
    with pytest.raises(WorkspaceError, match="形成环"):
        workspace.add_flow_edge(flow.id, c, a)
    with pytest.raises(WorkspaceError, match="不存在的节点"):
        workspace.add_flow_edge(flow.id, a, "ghost")

    relabeled = workspace.update_flow_edge_label(flow.id, edge_ab.id, "读取 → 下一步")
    assert relabeled.label == "读取 → 下一步"
    with pytest.raises(WorkspaceError, match="找不到连线"):
        workspace.update_flow_edge_label(flow.id, "ghost", "x")
    with pytest.raises(WorkspaceError, match="找不到连线"):
        workspace.remove_flow_edge(flow.id, "ghost")

    workspace.remove_flow_edge(flow.id, edge_ab.id)
    assert all(e.id != edge_ab.id for e in flow.edges)
    # removing node b also removes b->c, freeing c's incoming slot for a -> c
    workspace.remove_flow_node(flow.id, b)
    assert flow.edges == []
    workspace.add_flow_edge(flow.id, a, c)
    assert [(e.source, e.target) for e in flow.edges] == [(a, c)]
    workspace.remove_flow_node(flow.id, c)
    assert flow.edges == []
    assert [n.id for n in flow.nodes] == [a, d]


def test_ordered_flow_nodes_validation(workspace) -> None:
    flow = workspace.require_flow("flow_order_approval")
    ordered = ordered_flow_nodes(flow, workspace.snapshot.classes)
    assert [n.label for n in ordered] == ["读取订单", "定价计算", "风控决策", "生成报价单", "老板看板呈现"]
    assert [n.id for n in workspace.ordered_flow_nodes(flow.id)] == ["n1", "n2", "n3", "n4", "n5"]

    empty = workspace.add_flow("空流程")
    with pytest.raises(FlowChainError, match="还没有节点"):
        workspace.ordered_flow_nodes(empty.id)

    # disconnected nodes -> not a single chain
    broken = workspace.add_flow("断链")
    n1 = workspace.add_flow_node(broken.id, "cls_pricing_service", 0, 0)
    workspace.add_flow_node(broken.id, "cls_pricing_service", 100, 0)
    with pytest.raises(FlowChainError, match="只能有一个起始节点"):
        workspace.ordered_flow_nodes(broken.id)
    workspace.add_flow_node(broken.id, "cls_order_repository", 200, 0)  # keep reference used
    assert n1.id in {n.id for n in broken.nodes}


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

def test_append_class_chain_and_default_chain(workspace) -> None:
    flow = workspace.add_flow("模板测试")
    ids = append_class_chain(workspace, flow.id, ["cls_order_repository", "cls_pricing_service"])
    assert len(ids) == 2
    assert [(n.id) for n in flow.nodes] == ids
    assert len(flow.edges) == 1
    assert edge_pairs(flow) == [(ids[0], ids[1])]
    assert flow.nodes[0].x < flow.nodes[1].x

    # appending continues from the current tail
    more = append_class_chain(workspace, flow.id, ["cls_boss_dashboard"])
    assert edge_pairs(flow) == [(ids[0], ids[1]), (ids[1], more[0])]
    assert flow.nodes[-1].x > flow.nodes[-2].x

    with pytest.raises(WorkspaceError, match="没有可添加的工具类"):
        append_class_chain(workspace, flow.id, ["ghost"])
    with pytest.raises(WorkspaceError, match="BFO 内置类"):
        append_class_chain(workspace, flow.id, ["BFO:0000001"])

    default_flow = workspace.add_flow("默认链路")
    default_ids = append_default_chain(workspace, default_flow.id)
    assert len(default_ids) == len(DEFAULT_TOOL_CHAIN)
    assert [n.class_id for n in default_flow.nodes] == list(DEFAULT_TOOL_CHAIN)
    assert len(default_flow.edges) == len(default_ids) - 1
    assert chain_hint(default_flow).startswith("OrderRepository → ")
    assert chain_hint(type("F", (), {"nodes": []})()) == "（空流程）"


def edge_pairs(flow) -> list[tuple[str, str]]:
    return [(e.source, e.target) for e in flow.edges]


def test_append_default_chain_fallback_on_empty_or_custom_workspace(empty_workspace) -> None:
    ws = empty_workspace
    with pytest.raises(WorkspaceError, match="当前没有可用的工具类"):
        append_default_chain(ws, ws.add_flow("无工具").id)

    # classes that are not in DEFAULT_TOOL_CHAIN are ordered by STANDARD_CHAIN_KINDS
    view = ws.add_class("BossView", kind="boss_view")
    repo = ws.add_class("Repo", kind="repository")
    service = ws.add_class("Svc", kind="service")
    domain = ws.add_class("Domain", kind="domain_model")
    flow = ws.add_flow("按类型排序")
    ids = append_default_chain(ws, flow.id)
    assert [n.class_id for n in flow.nodes] == [repo.id, domain.id, service.id, view.id]
    assert [n.id for n in flow.nodes] == ids
    assert STANDARD_CHAIN_KINDS == ("repository", "domain_model", "service", "employee_view", "agent", "boss_view")


def test_append_default_chain_uses_subset_of_available_default_ids(workspace) -> None:
    workspace.delete_class("cls_risk_agent")
    flow = workspace.add_flow("部分默认")
    ids = append_default_chain(workspace, flow.id)
    assert [n.class_id for n in flow.nodes] == [
        "cls_order_repository",
        "cls_pricing_service",
        "cls_employee_quote_view",
        "cls_boss_dashboard",
    ]
    assert len(ids) == 4


# ---------------------------------------------------------------------------
# Reset / export
# ---------------------------------------------------------------------------

def test_reset_sample_and_bfo_only_persist(workspace) -> None:
    workspace.add_class("Temporary", kind="service")
    workspace.reset_bfo_only()
    assert len(workspace.snapshot.classes) == 36
    assert workspace.snapshot.instances == []
    assert workspace.snapshot.flows == []
    assert workspace.stats()["bfo_classes"] == 36
    assert workspace.class_by_id("cls_order") is None
    assert len(workspace.runtime.eclasses) == 36
    loaded = workspace.repository.load_snapshot()
    assert loaded is not None and len(loaded.classes) == 36

    workspace.reset_sample()
    assert workspace.stats()["classes"] == 45
    assert workspace.stats()["instances"] == 3
    assert workspace.stats()["flows"] == 2
    assert len(workspace.runtime.eclasses) == 45


def test_generate_preview_and_export(workspace, tmp_path) -> None:
    preview = workspace.generate_python_preview()
    assert set(preview) == {"models.py", "business_logic.py", "flows.py", "main.py", "README.md", "__init__.py"}
    assert "class Order(" in preview["models.py"]
    assert "class Entity" in preview["models.py"]

    target = tmp_path / "exported"
    result = workspace.export_python(target)
    assert result.output_dir == target.resolve()
    assert result.main_path == target.resolve() / "main.py"
    for name in preview:
        file_path = target / name
        assert file_path.exists()
        assert file_path.read_text(encoding="utf-8") == preview[name]

    # default export dir honours the workspace constructor argument
    default_ws = StudioWorkspace(
        MemoryRepository(),
        export_dir=tmp_path / "default_out",
        seed_if_empty=True,
    )
    default_result = default_ws.export_python()
    assert default_result.output_dir == (tmp_path / "default_out").resolve()
    assert default_result.main_path.exists()

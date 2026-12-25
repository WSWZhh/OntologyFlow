"""Initial workspace: BFO 2020 + a clean-architecture enterprise sample."""

from __future__ import annotations

from ontologyflow.core.bfo2020 import BFO_ROWS, IRI_PREFIX, NAMESPACE as BFO_NAMESPACE
from ontologyflow.core.layout import apply_ontology_layout
from ontologyflow.core.model import (
    AttributeSpec,
    ClassSpec,
    FlowEdgeSpec,
    FlowNodeSpec,
    FlowSpec,
    InstanceSpec,
    StudioSnapshot,
)
from ontologyflow.core.permissions import (
    AGENT,
    BFO_KIND,
    BOSS_VIEW,
    DOMAIN_MODEL,
    EMPLOYEE_VIEW,
    REPOSITORY,
    SERVICE,
)


def build_bfo_classes() -> list[ClassSpec]:
    classes = [
        ClassSpec(
            id=row.bfo_id,
            name=row.label,
            namespace=BFO_NAMESPACE,
            parent_id=row.parent_id,
            kind=BFO_KIND,
            definition=row.definition,
            examples=row.examples,
            bfo_id=row.bfo_id,
            iri=row.iri,
            is_builtin=True,
        )
        for row in BFO_ROWS
    ]
    apply_ontology_layout(classes)
    return classes


def build_sample_classes() -> list[ClassSpec]:
    custom = [
        ClassSpec(
            id="cls_customer",
            name="Customer",
            namespace="Enterprise",
            parent_id="BFO:0000030",
            kind=DOMAIN_MODEL,
            definition="企业客户主数据：记录客户名称、等级与信用额度，是订单定价与风控的领域模型。",
            examples="华星科技（VIP，信用额度 50,000 元）",
            attributes=[
                AttributeSpec("name", "str", "匿名客户"),
                AttributeSpec("level", "str", "normal"),
                AttributeSpec("credit_limit", "float", 10000.0),
            ],
        ),
        ClassSpec(
            id="cls_product",
            name="Product",
            namespace="Enterprise",
            parent_id="BFO:0000030",
            kind=DOMAIN_MODEL,
            definition="产品主数据：记录产品名称、单价与库存数量。",
            examples="工业传感器（680 元 / 件，库存 120 件）",
            attributes=[
                AttributeSpec("name", "str", "未命名产品"),
                AttributeSpec("price", "float", 0.0),
                AttributeSpec("stock", "int", 0),
            ],
        ),
        ClassSpec(
            id="cls_order",
            name="Order",
            namespace="Enterprise",
            parent_id="BFO:0000030",
            kind=DOMAIN_MODEL,
            definition="销售订单：聚合客户、产品、单价、数量与信用额度，是示例业务流的核心领域对象。",
            examples="ORD-2026-001：华星科技订购 12 件工业传感器，单价 680 元。",
            attributes=[
                AttributeSpec("order_id", "str", "ORD-001"),
                AttributeSpec("customer_name", "str", "匿名客户"),
                AttributeSpec("customer_level", "str", "normal"),
                AttributeSpec("product_name", "str", "未命名产品"),
                AttributeSpec("price", "float", 0.0),
                AttributeSpec("quantity", "int", 1),
                AttributeSpec("credit_limit", "float", 50000.0),
                AttributeSpec("status", "str", "pending"),
                AttributeSpec("total", "float", 0.0),
            ],
        ),
        ClassSpec(
            id="cls_order_repository",
            name="OrderRepository",
            namespace="Enterprise",
            parent_id="BFO:0000031",
            kind=REPOSITORY,
            definition="订单仓储工具：从工作区存储中按实例 ID 读取订单或列出记录，不调用其他工具。",
            examples="OrderRepository.get(instance_id='order_001')",
            attributes=[
                AttributeSpec("name", "str", "订单仓储"),
                AttributeSpec("storage", "str", "sqlite"),
            ],
        ),
        ClassSpec(
            id="cls_pricing_service",
            name="PricingService",
            namespace="Enterprise",
            parent_id="BFO:0000015",
            kind=SERVICE,
            definition="定价服务：以固定算法计算订单小计、VIP / 批量折扣与应付总额。",
            examples="单价 680 × 12 件 = 8,160 元；VIP 15% 折扣后应付 6,936 元。",
            attributes=[
                AttributeSpec("name", "str", "定价服务"),
                AttributeSpec("rule", "str", "VIP 15% / 批量 5%"),
            ],
        ),
        ClassSpec(
            id="cls_risk_agent",
            name="RiskAgent",
            namespace="Enterprise",
            parent_id="BFO:0000034",
            kind=AGENT,
            agent_role="worker",
            definition="执行型风控智能体：由服务、领域模型或决策智能体调用，通过 Pydantic AI 评估订单信用风险。",
            examples="RiskAgent.decide(total=6936, credit_limit=50000, customer_level='VIP') → approved",
            attributes=[
                AttributeSpec("model", "str", "offline"),
                AttributeSpec("scope", "str", "order-risk"),
            ],
        ),
        ClassSpec(
            id="cls_decision_agent",
            name="DecisionAgent",
            namespace="Enterprise",
            parent_id="BFO:0000034",
            kind=AGENT,
            agent_role="decision_maker",
            definition="业务决策智能体：通过老板视图与管理者对话，可调用全部工具（仓储、服务、领域模型、员工视图、其他智能体）。",
            examples="在老板视图中提问「是否批准订单 ORD-2026-001？」→ 调用多个工具后给出批准结论。",
            attributes=[
                AttributeSpec("model", "str", "offline"),
                AttributeSpec("scope", "str", "enterprise-decision"),
            ],
        ),
        ClassSpec(
            id="cls_employee_quote_view",
            name="EmployeeQuoteView",
            namespace="Enterprise",
            parent_id="BFO:0000031",
            kind=EMPLOYEE_VIEW,
            definition="员工报价视图：像服务一样处理信息，把定价与决策上下文整理成结构化字段与报价单文本。",
            examples="生成「报价单｜客户：华星科技｜工业传感器 × 12｜应付 ¥6,936.00｜决策：已批准」。",
            attributes=[
                AttributeSpec("name", "str", "员工报价视图"),
                AttributeSpec("template", "str", "quote"),
            ],
        ),
        ClassSpec(
            id="cls_boss_dashboard",
            name="BossDashboard",
            namespace="Enterprise",
            parent_id="BFO:0000031",
            kind=BOSS_VIEW,
            definition="老板决策看板：面向管理者的视图，呈现金额、决策结论与依据的简报，并作为决策智能体的对话通道。",
            examples="【BossDashboard · 决策简报】华星科技 · ¥6,936.00 · 已批准",
            attributes=[
                AttributeSpec("name", "str", "老板决策看板"),
                AttributeSpec("layout", "str", "briefing"),
            ],
        ),
    ]
    return custom


def build_sample_flows() -> list[FlowSpec]:
    flow_one = FlowSpec(
        id="flow_order_approval",
        name="订单定价与审批流程",
        description="仓储读取订单 → 定价服务计算折扣与总额 → 执行型风控智能体决策 → 员工视图生成报价单 → 老板看板呈现简报。",
        sample_input={"instance_id": "order_001"},
        nodes=[
            FlowNodeSpec(
                "n1",
                "cls_order_repository",
                "get",
                "读取订单",
                "按 instance_id=order_001 从仓储读取订单实例",
                {},
                50.0,
                230.0,
            ),
            FlowNodeSpec(
                "n2",
                "cls_pricing_service",
                "run",
                "定价计算",
                "固定算法：VIP 15% / 批量 5% 折扣",
                {},
                300.0,
                230.0,
            ),
            FlowNodeSpec(
                "n3",
                "cls_risk_agent",
                "decide",
                "风控决策",
                "执行型智能体通过 Pydantic AI 调用权限内工具并给出决策",
                {},
                550.0,
                230.0,
            ),
            FlowNodeSpec(
                "n4",
                "cls_employee_quote_view",
                "process",
                "生成报价单",
                "员工视图像服务一样处理信息并格式化报价单",
                {},
                800.0,
                230.0,
            ),
            FlowNodeSpec(
                "n5",
                "cls_boss_dashboard",
                "present",
                "老板看板呈现",
                "把金额、决策与依据整理为面向管理者的简报",
                {},
                1050.0,
                230.0,
            ),
        ],
        edges=[
            FlowEdgeSpec("e1", "n1", "n2"),
            FlowEdgeSpec("e2", "n2", "n3"),
            FlowEdgeSpec("e3", "n3", "n4"),
            FlowEdgeSpec("e4", "n4", "n5"),
        ],
    )

    flow_two = FlowSpec(
        id="flow_decision_agent",
        name="老板视图 · 决策智能体全工具流程",
        description="仓储读取 → 服务定价 → 决策智能体（通过老板视图对话，可调用全部工具）→ 老板看板呈现。",
        sample_input={"instance_id": "order_001"},
        nodes=[
            FlowNodeSpec(
                "d1",
                "cls_order_repository",
                "get",
                "读取订单",
                "从仓储读取 order_001",
                {},
                60.0,
                230.0,
            ),
            FlowNodeSpec(
                "d2",
                "cls_pricing_service",
                "run",
                "定价计算",
                "计算小计、折扣与应付总额",
                {},
                320.0,
                230.0,
            ),
            FlowNodeSpec(
                "d3",
                "cls_decision_agent",
                "decide",
                "老板决策智能体",
                "决策型智能体：可调用全部工具（含仓储、服务、员工视图、执行智能体）",
                {},
                580.0,
                230.0,
            ),
            FlowNodeSpec(
                "d4",
                "cls_boss_dashboard",
                "present",
                "决策简报",
                "老板视图呈现最终决策简报",
                {},
                840.0,
                230.0,
            ),
        ],
        edges=[
            FlowEdgeSpec("de1", "d1", "d2"),
            FlowEdgeSpec("de2", "d2", "d3"),
            FlowEdgeSpec("de3", "d3", "d4"),
        ],
    )
    return [flow_one, flow_two]


def build_sample_instances() -> list[InstanceSpec]:
    return [
        InstanceSpec(
            "customer_01",
            "cls_customer",
            {"name": "华星科技", "level": "VIP", "credit_limit": 50000.0},
        ),
        InstanceSpec(
            "product_01",
            "cls_product",
            {"name": "工业传感器", "price": 680.0, "stock": 120},
        ),
        InstanceSpec(
            "order_001",
            "cls_order",
            {
                "order_id": "ORD-2026-001",
                "customer_name": "华星科技",
                "customer_level": "VIP",
                "product_name": "工业传感器",
                "price": 680.0,
                "quantity": 12,
                "credit_limit": 50000.0,
                "status": "pending",
                "total": 0.0,
            },
        ),
    ]


def build_sample_snapshot() -> StudioSnapshot:
    classes = build_bfo_classes() + build_sample_classes()
    apply_ontology_layout(classes)
    return StudioSnapshot(
        classes=classes,
        instances=build_sample_instances(),
        flows=build_sample_flows(),
    )


def build_bfo_only_snapshot() -> StudioSnapshot:
    classes = build_bfo_classes()
    apply_ontology_layout(classes)
    return StudioSnapshot(classes=classes, instances=[], flows=[])

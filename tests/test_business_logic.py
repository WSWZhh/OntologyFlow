"""Pure deterministic tool logic shared by the app runtime and exported code."""

from __future__ import annotations

import pytest

from ontologyflow.core.business_logic import (
    SUPPORTED_OPERATIONS,
    OperationError,
    decision_label,
    execute_pure_operation,
    is_vip_level,
    money,
    offline_decision,
)


def test_supported_operations_contract() -> None:
    assert SUPPORTED_OPERATIONS == {
        "domain_model": ("describe",),
        "repository": ("get", "list", "save"),
        "service": ("run",),
        "boss_view": ("present",),
        "employee_view": ("process",),
        "agent": ("decide",),
    }


def test_formatting_helpers() -> None:
    assert money(None) == "—"
    assert money(0) == "¥0.00"
    assert money(6936) == "¥6,936.00"
    assert money(1234.5) == "¥1,234.50"
    assert decision_label("approved") == "已批准"
    assert decision_label("auto_approved") == "已批准"
    assert decision_label("manual_review") == "待人工复核"
    assert decision_label("needs_review") == "待人工复核"
    assert decision_label("rejected") == "已拒绝"
    assert decision_label("acknowledged") == "已确认"
    assert decision_label(None) == "待处理"
    assert decision_label("") == "待处理"
    assert decision_label("custom") == "custom"
    assert is_vip_level("VIP")
    assert is_vip_level("vvip")
    assert is_vip_level("高级")
    assert is_vip_level("贵宾")
    assert not is_vip_level("高级客户")
    assert not is_vip_level("normal")
    assert not is_vip_level(None)


def test_offline_decision_approved_branches() -> None:
    vip = offline_decision(
        {"total": 6936, "credit_limit": 50000, "customer_level": "VIP"}, "RiskAgent", role="worker"
    )
    assert vip["decision"] == "approved"
    assert vip["confidence"] == 0.88
    assert "VIP" in vip["reason"]
    assert "¥6,936.00" in vip["reason"]
    assert vip["agent"] == "RiskAgent"
    assert vip["role"] == "worker"

    small = offline_decision({"total": "4,999.99"}, "Agent")
    assert small["decision"] == "approved"
    assert small["confidence"] == 0.8
    assert "5,000" in small["reason"]

    # level alias is accepted too
    alias = offline_decision({"total": 8000, "level": "贵宾"}, "Agent")
    assert alias["decision"] == "approved"
    assert "VIP" in alias["reason"]


def test_offline_decision_manual_review_branches() -> None:
    non_vip = offline_decision({"total": 8000, "customer_level": "normal"}, "Agent")
    assert non_vip["decision"] == "manual_review"
    assert non_vip["confidence"] == 0.72
    assert "非 VIP" in non_vip["reason"].replace("不是 VIP", "非 VIP")

    over_limit = offline_decision(
        {"total": 60000, "credit_limit": 50000, "customer_level": "VIP"}, "Agent"
    )
    assert over_limit["decision"] == "manual_review"
    assert over_limit["confidence"] == 0.8
    assert "150%" in over_limit["reason"]


def test_offline_decision_rejected_and_acknowledged() -> None:
    way_over = offline_decision(
        {"total": 80000, "credit_limit": 50000, "customer_level": "VIP"}, "Agent"
    )
    assert way_over["decision"] == "rejected"
    assert way_over["confidence"] == 0.9
    assert "严重超出" in way_over["reason"]

    zero = offline_decision({"total": 0}, "Agent")
    assert zero["decision"] == "rejected"
    assert zero["confidence"] == 0.95
    negative = offline_decision({"total": -5}, "Agent")
    assert negative["decision"] == "rejected"

    missing_total = offline_decision({"instance_id": "order_001"}, "RiskAgent", role="worker")
    assert missing_total["decision"] == "acknowledged"
    assert missing_total["confidence"] == 0.6
    assert "RiskAgent" in missing_total["reason"]
    assert missing_total["agent_mode"] == "offline-rule"

    bad_total = offline_decision({"total": "not-a-number"}, "Agent")
    assert bad_total["decision"] == "acknowledged"


def test_describe_operation() -> None:
    out = execute_pure_operation(
        "domain_model",
        "describe",
        {"instance_id": "order_001", "order_id": "ORD-1", "quantity": 2, "record": "meta", "_hidden": 3},
        class_name="Order",
        class_id="cls_order",
    )
    assert out["described"] is True
    assert out["model"] == "Order"
    assert out["instance_id"] == "order_001"
    assert out["fields"] == {"instance_id": "order_001", "order_id": "ORD-1", "quantity": 2}
    assert "Order(" in out["summary"]


def test_repository_operations() -> None:
    records = {
        "order_001": {"instance_id": "order_001", "class_name": "Order", "status": "pending"},
        "customer_01": {"instance_id": "customer_01", "class_name": "Customer", "name": "华星科技"},
    }
    got = execute_pure_operation(
        "repository", "get", {"instance_id": "order_001"}, class_name="OrderRepository", records=records
    )
    assert got["found"] is True
    assert got["instance_id"] == "order_001"
    assert got["record"]["status"] == "pending"
    assert got["repository"] == "OrderRepository"

    with pytest.raises(OperationError, match="需要上下文中的 instance_id"):
        execute_pure_operation("repository", "get", {}, class_name="OrderRepository", records=records)
    with pytest.raises(OperationError, match="不存在实例 missing"):
        execute_pure_operation(
            "repository", "get", {"instance_id": "missing"}, class_name="OrderRepository", records=records
        )

    listed = execute_pure_operation("repository", "list", {}, class_name="OrderRepository", records=records)
    assert listed["listed"] is True
    assert listed["count"] == 2
    filtered = execute_pure_operation(
        "repository", "list", {"class_name": "Customer"}, class_name="OrderRepository", records=records
    )
    assert filtered["count"] == 1
    assert filtered["records"][0]["name"] == "华星科技"
    assert "records" in listed

    saved = execute_pure_operation(
        "repository",
        "save",
        {"values": {"name": "新客户"}},
        class_name="OrderRepository",
        records=records,
    )
    assert saved["saved"] is True
    assert saved["values"] == {"name": "新客户"}
    assert "values" in saved


def test_service_run_pricing_and_general_summary() -> None:
    vip = execute_pure_operation(
        "service",
        "run",
        {"unit_price": 680, "quantity": 12, "customer_level": "VIP"},
        class_name="PricingService",
    )
    assert vip["priced"] is True
    assert vip["unit_price"] == 680.0
    assert vip["quantity"] == 12
    assert vip["subtotal"] == 8160.0
    assert vip["discount_rate"] == 0.15
    assert vip["discount"] == 1224.0
    assert vip["total"] == 6936.0
    assert vip["pricing_rule"] == "VIP 客户 15% 折扣"

    bulk = execute_pure_operation(
        "service", "run", {"price": "100", "quantity": "10"}, class_name="PricingService"
    )
    assert bulk["subtotal"] == 1000.0
    assert bulk["discount_rate"] == 0.05
    assert bulk["discount"] == 50.0
    assert bulk["total"] == 950.0
    assert "批量" in bulk["pricing_rule"]

    normal = execute_pure_operation(
        "service", "run", {"price": 99.5, "quantity": 2}, class_name="PricingService"
    )
    assert normal["discount_rate"] == 0.0
    assert normal["total"] == 199.0
    assert normal["pricing_rule"] == "标准价（无折扣）"

    # quantity fallback to 1 for invalid / zero values
    fallback_qty = execute_pure_operation(
        "service", "run", {"price": 10, "quantity": 0}, class_name="PricingService"
    )
    assert fallback_qty["quantity"] == 1
    assert fallback_qty["total"] == 10.0

    generic = execute_pure_operation(
        "service", "run", {"a": 1, "b": 2.5, "note": "ignored", "decision": "approved"}, class_name="CalcService"
    )
    assert generic["processed"] is True
    assert generic["numeric_sum"] == 3.5
    assert generic["input_keys"] == ["a", "b", "decision", "note"]
    assert "通用汇总" in generic["summary"]


def test_employee_view_process() -> None:
    out = execute_pure_operation(
        "employee_view",
        "process",
        {
            "customer_name": "华星科技",
            "product_name": "工业传感器",
            "quantity": 12,
            "price": 680,
            "subtotal": 8160,
            "discount": 1224,
            "total": 6936,
            "decision": "approved",
        },
        class_name="EmployeeQuoteView",
    )
    assert out["processed"] is True
    assert out["view"] == "EmployeeQuoteView"
    assert "报价单" in out["quote"]
    assert "华星科技" in out["quote"]
    assert "工业传感器 × 12" in out["quote"]
    assert "¥6,936.00" in out["quote"]
    assert "已批准" in out["quote"]
    assert out["normalized"]["customer"] == "华星科技"
    assert out["normalized"]["unit_price"] == 680.0
    assert out["normalized"]["decision_label"] == "已批准"
    assert "规范化信息" in out["summary"]

    pending = execute_pure_operation(
        "employee_view", "process", {"customer": "客户甲", "product": "产品乙"}, class_name="View"
    )
    assert "信息处理单" in pending["quote"]
    assert "金额待定价" in pending["quote"]
    assert pending["normalized"]["decision_label"] is None


def test_boss_view_present() -> None:
    out = execute_pure_operation(
        "boss_view",
        "present",
        {
            "customer_name": "华星科技",
            "total": 6936,
            "decision": "approved",
            "reason": "VIP 自动批准",
            "quote": "报价单",
        },
        class_name="BossDashboard",
    )
    assert out["presented"] is True
    assert out["view"] == "BossDashboard"
    assert out["decision_label"] == "已批准"
    assert out["brief"]["headline"] == "华星科技 · ¥6,936.00 · 已批准"
    assert out["brief"]["audience"] == "boss"
    assert out["brief"]["quote"] == "报价单"
    assert "决策简报" in out["brief_text"]
    assert "VIP 自动批准" in out["brief_text"]
    assert "报价单" in out["brief_text"]

    minimal = execute_pure_operation("boss_view", "present", {}, class_name="BossDashboard")
    assert minimal["brief"]["headline"] == "客户 · 金额待定 · 待处理"
    assert "暂无决策说明" in minimal["brief"]["reason"]
    assert "quote" not in minimal["brief_text"]


def test_agent_operation_delegates_to_offline_decision() -> None:
    out = execute_pure_operation(
        "agent",
        "decide",
        {"total": 100},
        class_name="RiskAgent",
        class_id="cls_risk_agent",
        role="worker",
    )
    assert out["decision"] == "approved"
    assert out["agent"] == "RiskAgent"
    assert out["role"] == "worker"


def test_invalid_kind_or_operation_raises() -> None:
    with pytest.raises(OperationError, match="未知的架构类型"):
        execute_pure_operation("bfo", "describe", {}, class_name="entity")
    with pytest.raises(OperationError, match="不支持操作"):
        execute_pure_operation("service", "get", {}, class_name="PricingService")
    with pytest.raises(OperationError, match="不支持操作"):
        execute_pure_operation("repository", "run", {}, class_name="OrderRepository")

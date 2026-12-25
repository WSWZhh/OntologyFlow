"""Deterministic business-operation logic shared by the app and exported code.

This module deliberately depends only on the Python standard library so it can be
copied verbatim into an exported, standalone Python package.  The in-app
``ToolRuntime`` layers Pydantic AI agents, PyEcore-backed storage and persistence on
top of these pure functions; exported flows call them directly.
"""

from __future__ import annotations

import json
from typing import Any

SUPPORTED_OPERATIONS: dict[str, tuple[str, ...]] = {
    "domain_model": ("describe",),
    "repository": ("get", "list", "save"),
    "service": ("run",),
    "boss_view": ("present",),
    "employee_view": ("process",),
    "agent": ("decide",),
}


class OperationError(ValueError):
    """Raised when a tool operation cannot be completed."""


_META_KEYS = {
    "record",
    "records",
    "repository",
    "found",
    "saved",
    "summary",
    "quote",
    "normalized",
    "brief",
    "brief_text",
    "presented",
    "processed",
    "described",
    "fields",
    "output",
    "trace",
    "tool_trace",
    "tool_outputs",
    "called_tools",
    "allowed_tools",
    "agent_mode",
    "model",
    "reason",
    "confidence",
    "decision_label",
    "view",
    "model_name",
    "service",
    "pricing_rule",
    "input_keys",
    "processed_by",
}


def _as_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if text.startswith("¥"):
            text = text[1:].strip()
        if text == "":
            return None
        try:
            return float(text)
        except ValueError:
            return None
    return None


def money(value: float | int | None) -> str:
    if value is None:
        return "—"
    return f"¥{float(value):,.2f}"


def decision_label(decision: Any) -> str:
    mapping = {
        "approved": "已批准",
        "auto_approved": "已批准",
        "manual_review": "待人工复核",
        "needs_review": "待人工复核",
        "rejected": "已拒绝",
        "acknowledged": "已确认",
    }
    if decision is None or str(decision).strip() == "":
        return "待处理"
    key = str(decision).strip().lower()
    return mapping.get(key, str(decision))


def is_vip_level(level: Any) -> bool:
    text = str(level or "").strip().upper()
    return "VIP" in text or text in {"高级", "贵宾", "VVIP"}


def offline_decision(payload: dict[str, Any], agent_name: str, role: str | None = None) -> dict[str, Any]:
    """Deterministic decision rule used by offline Pydantic AI runs and exported flows."""
    payload = payload or {}
    total = _as_number(payload.get("total"))
    credit_limit = _as_number(payload.get("credit_limit"))
    level = payload.get("customer_level") or payload.get("level")
    vip = is_vip_level(level)

    if total is None:
        return {
            "decision": "acknowledged",
            "reason": f"{agent_name} 已确认收到任务上下文，当前没有可评估的订单金额。",
            "confidence": 0.6,
            "agent": agent_name,
            "role": role or "worker",
            "agent_mode": "offline-rule",
        }

    if total <= 0:
        return {
            "decision": "rejected",
            "reason": f"订单金额 {money(total)} 不合法，无法批准。",
            "confidence": 0.95,
            "agent": agent_name,
            "role": role or "worker",
            "agent_mode": "offline-rule",
        }

    if credit_limit is not None and total > credit_limit:
        if total <= credit_limit * 1.5:
            return {
                "decision": "manual_review",
                "reason": (
                    f"订单金额 {money(total)} 超出客户信用额度 {money(credit_limit)}，"
                    "但未超过额度的 150%，建议转人工复核。"
                ),
                "confidence": 0.8,
                "agent": agent_name,
                "role": role or "worker",
                "agent_mode": "offline-rule",
            }
        return {
            "decision": "rejected",
            "reason": (
                f"订单金额 {money(total)} 严重超出客户信用额度 {money(credit_limit)}（超过 150%），"
                "自动拒绝以控制风险。"
            ),
            "confidence": 0.9,
            "agent": agent_name,
            "role": role or "worker",
            "agent_mode": "offline-rule",
        }

    limit_text = f"，未超过信用额度 {money(credit_limit)}" if credit_limit is not None else ""
    if vip:
        return {
            "decision": "approved",
            "reason": f"客户为 VIP，订单金额 {money(total)}{limit_text}，自动批准。",
            "confidence": 0.88,
            "agent": agent_name,
            "role": role or "worker",
            "agent_mode": "offline-rule",
        }
    if total <= 5000:
        return {
            "decision": "approved",
            "reason": f"订单金额 {money(total)} 在 5,000 元自动批准阈值内{limit_text}，自动批准。",
            "confidence": 0.8,
            "agent": agent_name,
            "role": role or "worker",
            "agent_mode": "offline-rule",
        }
    return {
        "decision": "manual_review",
        "reason": (
            f"订单金额 {money(total)} 超过 5,000 元自动批准阈值且客户不是 VIP{limit_text}，"
            "建议转人工复核。"
        ),
        "confidence": 0.72,
        "agent": agent_name,
        "role": role or "worker",
        "agent_mode": "offline-rule",
    }


def _describe(payload: dict[str, Any], class_name: str) -> dict[str, Any]:
    source = payload.get("record") if isinstance(payload.get("record"), dict) else payload
    fields: dict[str, Any] = {}
    for key, value in source.items():
        if key in _META_KEYS or str(key).startswith("_"):
            continue
        if isinstance(value, (str, int, float, bool)) and len(fields) < 24:
            fields[str(key)] = value
    preview = ", ".join(f"{k}={v!r}" for k, v in list(fields.items())[:5])
    if len(fields) > 5:
        preview += ", …"
    summary = f"{class_name}({preview})"
    if len(summary) > 180:
        summary = summary[:177] + "…"
    return {
        "described": True,
        "model": class_name,
        "instance_id": payload.get("instance_id"),
        "fields": fields,
        "summary": summary,
    }


def _repository_get(payload: dict[str, Any], class_name: str, records: dict[str, dict[str, Any]]) -> dict[str, Any]:
    instance_id = payload.get("instance_id")
    if instance_id is None or str(instance_id).strip() == "":
        raise OperationError("仓储读取（get）需要上下文中的 instance_id。")
    key = str(instance_id)
    record = records.get(key)
    if record is None:
        raise OperationError(f"仓储中不存在实例 {key}。")
    result = dict(record)
    result["record"] = dict(record)
    result["found"] = True
    result["repository"] = class_name
    return result


def _repository_list(payload: dict[str, Any], class_name: str, records: dict[str, dict[str, Any]]) -> dict[str, Any]:
    wanted_class = payload.get("class_name") or payload.get("target_class")
    items = list(records.values())
    if wanted_class:
        items = [rec for rec in items if rec.get("class_name") == wanted_class]
    return {
        "records": [dict(rec) for rec in items],
        "count": len(items),
        "repository": class_name,
        "listed": True,
    }


def _service_run(payload: dict[str, Any], class_name: str) -> dict[str, Any]:
    raw_price = payload.get("unit_price", payload.get("price"))
    price = _as_number(raw_price)
    quantity_num = _as_number(payload.get("quantity", 1))
    quantity = int(quantity_num) if quantity_num is not None and quantity_num > 0 else 1

    if price is not None:
        subtotal = round(price * quantity, 2)
        level = payload.get("customer_level") or payload.get("level")
        vip = is_vip_level(level)
        if vip:
            discount_rate = 0.15
            rule = "VIP 客户 15% 折扣"
        elif quantity >= 10:
            discount_rate = 0.05
            rule = "批量 ≥ 10 件 5% 折扣"
        else:
            discount_rate = 0.0
            rule = "标准价（无折扣）"
        discount = round(subtotal * discount_rate, 2)
        total = round(subtotal - discount, 2)
        return {
            "priced": True,
            "service": class_name,
            "unit_price": price,
            "quantity": quantity,
            "subtotal": subtotal,
            "discount_rate": discount_rate,
            "discount": discount,
            "total": total,
            "pricing_rule": rule,
        }

    numbers = [
        value
        for key, value in payload.items()
        if key not in _META_KEYS and isinstance(value, (int, float)) and not isinstance(value, bool)
    ]
    return {
        "processed": True,
        "service": class_name,
        "input_keys": sorted(k for k in payload if k not in _META_KEYS),
        "numeric_sum": round(sum(float(v) for v in numbers), 4),
        "summary": f"{class_name} 已按固定算法完成通用处理（未发现 price/unit_price，执行通用汇总）。",
    }


def _employee_view_process(payload: dict[str, Any], class_name: str) -> dict[str, Any]:
    customer = payload.get("customer_name") or payload.get("customer") or payload.get("name") or "客户"
    product = payload.get("product_name") or payload.get("product") or "产品"
    quantity = payload.get("quantity")
    total = _as_number(payload.get("total"))
    subtotal = _as_number(payload.get("subtotal"))
    discount = _as_number(payload.get("discount"))
    decision = payload.get("decision")

    line = f"{product} × {quantity}" if quantity not in (None, "") else str(product)
    if total is not None:
        discount_text = money(discount) if discount is not None else money(0)
        quote = (
            f"报价单｜客户：{customer}｜{line}｜小计 {money(subtotal)}｜"
            f"折扣 {discount_text}｜应付 {money(total)}"
        )
    else:
        quote = f"信息处理单｜客户：{customer}｜{line}｜金额待定价"
    if decision not in (None, ""):
        quote += f"｜决策：{decision_label(decision)}"

    normalized = {
        "customer": str(customer),
        "product": str(product),
        "quantity": quantity,
        "unit_price": _as_number(payload.get("price") or payload.get("unit_price")),
        "subtotal": subtotal,
        "discount": discount,
        "total": total,
        "decision": decision,
        "decision_label": decision_label(decision) if decision not in (None, "") else None,
    }
    return {
        "processed": True,
        "view": class_name,
        "quote": quote,
        "normalized": normalized,
        "summary": f"{class_name} 已像服务一样把输入整理为规范化信息与单据文本。",
    }


def _boss_view_present(payload: dict[str, Any], class_name: str) -> dict[str, Any]:
    customer = payload.get("customer_name") or payload.get("customer") or "客户"
    total = _as_number(payload.get("total"))
    decision = payload.get("decision")
    label = decision_label(decision)
    headline = f"{customer} · {money(total) if total is not None else '金额待定'} · {label}"
    reason = payload.get("reason") or "暂无决策说明"
    quote = payload.get("quote") or ""

    brief = {
        "title": class_name,
        "headline": headline,
        "decision": decision,
        "decision_label": label,
        "total": total,
        "reason": str(reason),
        "quote": str(quote),
        "audience": "boss",
    }
    brief_text = f"【{class_name} · 决策简报】{headline}；依据：{reason}"
    if quote:
        brief_text += f"；{quote}"
    return {
        "presented": True,
        "view": class_name,
        "decision_label": label,
        "brief": brief,
        "brief_text": brief_text,
    }


def execute_pure_operation(
    kind: str,
    operation: str,
    payload: dict[str, Any] | None,
    *,
    class_name: str,
    class_id: str = "",
    role: str | None = None,
    records: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute one deterministic tool operation and return a JSON-serializable dict.

    ``payload`` is the merged flow context (or inputs supplied by an agent tool).
    ``records`` maps instance_id to flattened instance records and is used by the
    repository ``get`` / ``list`` operations.
    """
    if kind not in SUPPORTED_OPERATIONS:
        raise OperationError(f"未知的架构类型：{kind}")
    if operation not in SUPPORTED_OPERATIONS[kind]:
        raise OperationError(f"{kind} 不支持操作 {operation}")

    data = dict(payload or {})
    record_map = records or {}

    if kind == "domain_model":
        return _describe(data, class_name)
    if kind == "repository":
        if operation == "get":
            return _repository_get(data, class_name, record_map)
        if operation == "list":
            return _repository_list(data, class_name, record_map)
        if operation == "save":
            values = data.get("values") if isinstance(data.get("values"), dict) else {}
            return {
                "saved": True,
                "repository": class_name,
                "values": dict(values),
                "summary": f"{class_name} 已接收保存请求（通用导出运行时仅返回待保存内容）。",
            }
    if kind == "service":
        return _service_run(data, class_name)
    if kind == "employee_view":
        return _employee_view_process(data, class_name)
    if kind == "boss_view":
        return _boss_view_present(data, class_name)
    if kind == "agent":
        return offline_decision(data, class_name, role=role)
    raise OperationError(f"未实现的操作：{kind}.{operation}")

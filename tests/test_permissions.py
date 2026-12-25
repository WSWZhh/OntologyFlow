"""Clean-architecture permission matrix and kind metadata."""

from __future__ import annotations

import pytest

from ontologyflow.core.model import ClassSpec
from ontologyflow.core.permissions import (
    AGENT,
    AGENT_DECISION_KEY,
    AGENT_ROLES,
    AGENT_WORKER_KEY,
    ALL_KINDS,
    ARCH_KINDS,
    BFO_KIND,
    BOSS_VIEW,
    CALLER_KEYS,
    CALLER_LABELS,
    DOMAIN_MODEL,
    EMPLOYEE_VIEW,
    KINDS,
    REPOSITORY,
    SERVICE,
    agent_key,
    agent_role_label,
    allowed_targets,
    architecture_kinds,
    can_call,
    can_tool_call,
    class_permission_key,
    default_operation,
    denied_targets,
    explain_call,
    kind_label,
    kind_meta,
    matrix_columns,
    matrix_rows,
    operation_choices,
    operation_description,
    operation_label,
    operations_for_kind,
)


EXPECTED = {
    DOMAIN_MODEL: {DOMAIN_MODEL, AGENT_WORKER_KEY, AGENT_DECISION_KEY},
    REPOSITORY: set(),
    SERVICE: {DOMAIN_MODEL, REPOSITORY, SERVICE, EMPLOYEE_VIEW, AGENT_WORKER_KEY, AGENT_DECISION_KEY},
    BOSS_VIEW: {AGENT_DECISION_KEY},
    EMPLOYEE_VIEW: set(),
    AGENT_WORKER_KEY: {DOMAIN_MODEL, REPOSITORY, SERVICE, EMPLOYEE_VIEW, AGENT_WORKER_KEY, AGENT_DECISION_KEY},
    AGENT_DECISION_KEY: set(CALLER_KEYS),
}


def test_meta_constants() -> None:
    assert ALL_KINDS == (BFO_KIND,) + ARCH_KINDS
    assert ARCH_KINDS == (DOMAIN_MODEL, REPOSITORY, SERVICE, BOSS_VIEW, EMPLOYEE_VIEW, AGENT)
    assert AGENT_ROLES == ("worker", "decision_maker")
    assert set(KINDS) == set(ALL_KINDS)
    assert set(CALLER_KEYS) == {
        DOMAIN_MODEL,
        REPOSITORY,
        SERVICE,
        BOSS_VIEW,
        EMPLOYEE_VIEW,
        AGENT_WORKER_KEY,
        AGENT_DECISION_KEY,
    }
    assert set(CALLER_LABELS) == set(CALLER_KEYS)
    assert architecture_kinds() == [(kind, KINDS[kind]) for kind in ARCH_KINDS]
    for kind, meta in KINDS.items():
        assert meta.key == kind
        assert meta.label and meta.short_label and meta.summary
        assert meta.color.startswith("#") and len(meta.color) == 7
        assert meta.rules


def test_matrix_rows_and_columns() -> None:
    assert matrix_rows() == CALLER_KEYS
    assert matrix_columns() == CALLER_KEYS
    assert callable(can_call)


@pytest.mark.parametrize("caller", CALLER_KEYS)
def test_matrix_matches_governance_contract(caller: str) -> None:
    allowed = set(allowed_targets(caller))
    denied = set(denied_targets(caller))
    assert allowed == EXPECTED[caller]
    assert allowed | denied == set(CALLER_KEYS)
    assert allowed & denied == set()
    # allowed_targets keeps canonical column order
    assert list(allowed_targets(caller)) == [key for key in CALLER_KEYS if key in EXPECTED[caller]]
    for callee in CALLER_KEYS:
        assert can_call(caller, callee) is (callee in EXPECTED[caller])


def test_specific_governance_rules() -> None:
    # repository & employee view never call outbound
    assert all(not can_call(REPOSITORY, callee) for callee in CALLER_KEYS)
    assert all(not can_call(EMPLOYEE_VIEW, callee) for callee in CALLER_KEYS)
    # domain model cannot call repository / service / views
    for callee in (REPOSITORY, SERVICE, BOSS_VIEW, EMPLOYEE_VIEW):
        assert not can_call(DOMAIN_MODEL, callee)
    # service can call everything except the boss view
    assert all(can_call(SERVICE, callee) for callee in CALLER_KEYS if callee != BOSS_VIEW)
    assert not can_call(SERVICE, BOSS_VIEW)
    # boss view only talks to the decision-maker agent
    assert allowed_targets(BOSS_VIEW) == (AGENT_DECISION_KEY,)
    # worker agent cannot call boss view
    assert not can_call(AGENT_WORKER_KEY, BOSS_VIEW)
    # decisions may call all tools
    assert set(allowed_targets(AGENT_DECISION_KEY)) == set(CALLER_KEYS)
    # unknown keys are denied
    assert not can_call("unknown", SERVICE)
    assert not can_call(SERVICE, "unknown")
    assert allowed_targets("unknown") == ()
    assert denied_targets("unknown") == CALLER_KEYS


def test_permission_keys_and_helpers() -> None:
    assert agent_key(None) == AGENT_WORKER_KEY
    assert agent_key("worker") == AGENT_WORKER_KEY
    assert agent_key("decision_maker") == AGENT_DECISION_KEY
    worker = ClassSpec(id="w", name="W", kind=AGENT, agent_role="worker")
    decision = ClassSpec(id="d", name="D", kind=AGENT, agent_role="decision_maker")
    service = ClassSpec(id="s", name="S", kind=SERVICE)
    bfo = ClassSpec(id="b", name="B", kind=BFO_KIND, is_builtin=True, bfo_id="BFO:0000001")
    assert class_permission_key(worker) == AGENT_WORKER_KEY
    assert class_permission_key(decision) == AGENT_DECISION_KEY
    assert class_permission_key(service) == SERVICE
    assert class_permission_key(AGENT, "decision_maker") == AGENT_DECISION_KEY
    assert class_permission_key(BFO_KIND) == BFO_KIND
    assert can_tool_call(service, worker)
    assert not can_tool_call(service, bfo)
    assert can_tool_call(service, service)
    assert can_tool_call(worker, service)
    assert not can_tool_call(worker, ClassSpec(id="bv", name="BV", kind=BOSS_VIEW))


def test_explain_call_matches_matrix_and_is_chinese() -> None:
    for caller in CALLER_KEYS:
        for callee in CALLER_KEYS:
            allowed, reason = explain_call(caller, callee)
            assert allowed is can_call(caller, callee)
            assert ("允许" if allowed else "禁止") in reason
            assert CALLER_LABELS[callee] in reason or CALLER_LABELS[caller] in reason

    allowed, reason = explain_call(BOSS_VIEW, AGENT_DECISION_KEY)
    assert allowed and "对话通道" in reason
    allowed, reason = explain_call(REPOSITORY, DOMAIN_MODEL)
    assert not allowed and "存储" in reason
    allowed, reason = explain_call(EMPLOYEE_VIEW, AGENT_WORKER_KEY)
    assert not allowed and "员工视图" in reason
    allowed, reason = explain_call(SERVICE, BOSS_VIEW)
    assert not allowed and "老板视图" in reason
    allowed, reason = explain_call(AGENT_DECISION_KEY, REPOSITORY)
    assert allowed and "全部工具" in reason


def test_kind_labels_and_operations() -> None:
    assert kind_label(BFO_KIND) == "BFO 2020 内置"
    assert kind_label(AGENT) == "智能体 · 执行型"
    assert kind_label(AGENT, "worker") == "智能体 · 执行型"
    assert kind_label(AGENT, "decision_maker") == "智能体 · 决策型"
    assert kind_label(SERVICE, "decision_maker") == "服务"
    assert agent_role_label(None) == "执行型"
    assert agent_role_label("decision_maker") == "决策型（通过老板视图）"
    assert kind_meta("nope") == KINDS[BFO_KIND]

    assert operations_for_kind(DOMAIN_MODEL) == ("describe",)
    assert operations_for_kind(REPOSITORY) == ("get", "list", "save")
    assert operations_for_kind(SERVICE) == ("run",)
    assert operations_for_kind(BOSS_VIEW) == ("present",)
    assert operations_for_kind(EMPLOYEE_VIEW) == ("process",)
    assert operations_for_kind(AGENT) == ("decide",)
    assert operations_for_kind(BFO_KIND) == ()
    assert default_operation(REPOSITORY) == "get"
    assert default_operation(BFO_KIND) == ""
    assert default_operation(AGENT) == "decide"

    assert operation_label(REPOSITORY, "get") == "读取记录"
    assert "instance_id" in operation_description(REPOSITORY, "get")
    assert "读取实例数据" in operation_description(REPOSITORY, "get")
    choices = dict(operation_choices(REPOSITORY))
    assert choices == {
        "get": "读取记录（get）",
        "list": "列出记录（list）",
        "save": "保存记录（save）",
    }
    assert operation_choices(SERVICE) == [("run", "执行算法（run）")]
    assert operation_label(SERVICE, "unknown") == "unknown"
    assert operation_description(SERVICE, "unknown") == ""

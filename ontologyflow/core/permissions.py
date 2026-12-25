"""Clean-architecture ontology kinds and tool-calling governance.

Two orthogonal classifications describe every class:

* **BFO 2020 parent** (ontology): where the class sits in the formal top-level ontology.
* **Architecture kind** (software role): domain model, repository, service, boss view,
  employee view or agent.  Only non-BFO classes are tools and participate in flows.

Tool-calling rules (enforced by ``ToolRuntime`` / ``AgentRuntime`` and shown in the
Governance tab):

* ``repository`` is a storage tool: it calls no tools.
* ``domain_model`` holds business data and logic: it may call other domain models and
  agents, but never repositories, services or views.
* ``service`` runs fixed algorithms / flows: it may call domain models, repositories,
  services, employee views (service-like), and agents.
* ``boss_view`` is the manager's display/interaction tool.  It only talks to the
  decision-maker agent; it does not call ordinary business tools or worker agents.
* ``employee_view`` is the employee's display/interaction tool.  Like a service it
  transforms input into normalized information, but it initiates no tool calls.
* Agents are tools callable by tools other than repository / view: domain models,
  services, other agents and the decision-maker agent can call them.  ``boss_view`` is
  the single explicit exception because it is the conversation channel of the
  decision-maker agent.
* The decision-maker agent (``agent:decision_maker``), talking to the boss view, may
  call **all** tools (all architecture kinds, including repositories, views and agents).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ontologyflow.core.business_logic import SUPPORTED_OPERATIONS

BFO_KIND = "bfo"
DOMAIN_MODEL = "domain_model"
REPOSITORY = "repository"
SERVICE = "service"
BOSS_VIEW = "boss_view"
EMPLOYEE_VIEW = "employee_view"
AGENT = "agent"

ARCH_KINDS: tuple[str, ...] = (
    DOMAIN_MODEL,
    REPOSITORY,
    SERVICE,
    BOSS_VIEW,
    EMPLOYEE_VIEW,
    AGENT,
)
ALL_KINDS: tuple[str, ...] = (BFO_KIND,) + ARCH_KINDS
AGENT_ROLES: tuple[str, ...] = ("worker", "decision_maker")

AGENT_WORKER_KEY = "agent:worker"
AGENT_DECISION_KEY = "agent:decision_maker"


@dataclass(frozen=True)
class KindMeta:
    key: str
    label: str
    short_label: str
    color: str
    summary: str
    rules: tuple[str, ...]
    operations: tuple[str, ...] = ()


KINDS: dict[str, KindMeta] = {
    BFO_KIND: KindMeta(
        key=BFO_KIND,
        label="BFO 2020 内置",
        short_label="BFO",
        color="#94A3B8",
        summary="BFO 2020 顶层本体类（36 个核心类）；作为自定义类的形式化父类，本身不作为流程工具节点。",
        rules=(
            "保留 BFO ID、IRI、英文标签、定义与示例（只读）。",
            "可被自定义类继承，形成「BFO 祖先链 + 企业类」的混合层级。",
        ),
    ),
    DOMAIN_MODEL: KindMeta(
        key=DOMAIN_MODEL,
        label="领域模型",
        short_label="领域",
        color="#60A5FA",
        summary="业务数据与业务逻辑的核心载体；不依赖仓储、服务或视图。",
        rules=(
            "可调用：领域模型、智能体。",
            "不可调用：仓储、服务、老板视图、员工视图。",
            "操作 describe：读取实例 / 上下文字段并生成结构化摘要。",
        ),
        operations=SUPPORTED_OPERATIONS[DOMAIN_MODEL],
    ),
    REPOSITORY: KindMeta(
        key=REPOSITORY,
        label="仓储",
        short_label="仓储",
        color="#34D399",
        summary="存储工具：屏蔽底层存储细节，只负责实例数据的读取、列出与保存。",
        rules=(
            "不调用任何其他工具（纯存储边界）。",
            "可被：服务、智能体（含决策智能体）调用。",
            "操作 get / list / save，面向实例记录工作区。",
        ),
        operations=SUPPORTED_OPERATIONS[REPOSITORY],
    ),
    SERVICE: KindMeta(
        key=SERVICE,
        label="服务",
        short_label="服务",
        color="#FBBF24",
        summary="固定流程 / 算法的业务数据工具：编排仓储、领域模型、员工视图与智能体完成业务用例。",
        rules=(
            "可调用：领域模型、仓储、服务、员工视图、智能体。",
            "不可调用：老板视图。",
            "操作 run：按固定算法计算（价格、数量、VIP / 批量折扣等）。",
        ),
        operations=SUPPORTED_OPERATIONS[SERVICE],
    ),
    BOSS_VIEW: KindMeta(
        key=BOSS_VIEW,
        label="老板视图",
        short_label="老板视图",
        color="#C084FC",
        summary="面向管理者的展示 / 交互工具；通过对话决策智能体完成业务决策，自身不直接调用业务工具。",
        rules=(
            "可调用：仅决策智能体（老板视图是决策智能体的对话通道）。",
            "不可调用：仓储、服务、领域模型、员工视图、执行智能体。",
            "操作 present：把金额、决策与依据整理成决策简报。",
        ),
        operations=SUPPORTED_OPERATIONS[BOSS_VIEW],
    ),
    EMPLOYEE_VIEW: KindMeta(
        key=EMPLOYEE_VIEW,
        label="员工视图",
        short_label="员工视图",
        color="#2DD4BF",
        summary="面向员工的展示 / 交互工具；像服务一样处理信息，把输入整理成规范结构与单据文本。",
        rules=(
            "自身不调用其他工具（也不能调用智能体）。",
            "可被：服务、智能体调用，作为「服务化视图」处理信息。",
            "操作 process：产出标准化字段与报价单等展示文本。",
        ),
        operations=SUPPORTED_OPERATIONS[EMPLOYEE_VIEW],
    ),
    AGENT: KindMeta(
        key=AGENT,
        label="智能体",
        short_label="智能体",
        color="#FB7185",
        summary="可被其他工具调用的业务决策 / 执行工具，基于 Pydantic AI 进行工具调用。",
        rules=(
            "执行型（worker）：可调用领域模型、仓储、服务、员工视图、智能体；不可调用视图（除决策通道外）。",
            "决策型（decision_maker）：通过老板视图对话，可调用全部工具（含仓储、视图、其他智能体）。",
            "智能体可被领域模型、服务与其他智能体调用；仓储与视图不能调用普通智能体。",
        ),
        operations=SUPPORTED_OPERATIONS[AGENT],
    ),
}


def architecture_kinds() -> list[tuple[str, KindMeta]]:
    return [(key, KINDS[key]) for key in ARCH_KINDS]


def kind_meta(kind: str) -> KindMeta:
    return KINDS.get(kind, KINDS[BFO_KIND])


def kind_label(kind: str, role: str | None = None) -> str:
    meta = kind_meta(kind)
    if kind == AGENT and role:
        return f"{meta.label} · {'决策型' if role == 'decision_maker' else '执行型'}"
    if kind == AGENT:
        return f"{meta.label} · 执行型"
    return meta.label


def agent_role_label(role: str | None) -> str:
    return "决策型（通过老板视图）" if role == "decision_maker" else "执行型"


def operations_for_kind(kind: str, role: str | None = None) -> tuple[str, ...]:
    return tuple(SUPPORTED_OPERATIONS.get(kind, ()))


def default_operation(kind: str) -> str:
    ops = operations_for_kind(kind)
    return ops[0] if ops else ""


_OPERATION_LABELS: dict[tuple[str, str], tuple[str, str]] = {
    (DOMAIN_MODEL, "describe"): ("描述实例", "读取实例 / 上下文字段并生成结构化摘要"),
    (REPOSITORY, "get"): ("读取记录", "按 instance_id 从工作区读取实例数据"),
    (REPOSITORY, "list"): ("列出记录", "按类名列出工作区中的实例记录（可留空 class_name 列出全部）"),
    (REPOSITORY, "save"): ("保存记录", "将 values 保存为 class_id 指定的新实例（会写入 SQLite 工作区）"),
    (SERVICE, "run"): ("执行算法", "按固定规则计算小计、折扣与总额；缺少价格时执行通用汇总"),
    (BOSS_VIEW, "present"): ("呈现简报", "把金额、决策结论与依据整理成面向管理者的决策简报"),
    (EMPLOYEE_VIEW, "process"): ("处理信息", "像服务一样把输入整理成结构化字段与报价单文本"),
    (AGENT, "decide"): ("作出决策", "通过 Pydantic AI 运行智能体并执行权限内的工具调用"),
}


def operation_label(kind: str, operation: str) -> str:
    return _OPERATION_LABELS.get((kind, operation), (operation, ""))[0]


def operation_description(kind: str, operation: str) -> str:
    return _OPERATION_LABELS.get((kind, operation), (operation, ""))[1]


def operation_choices(kind: str) -> list[tuple[str, str]]:
    return [(op, f"{operation_label(kind, op)}（{op}）") for op in operations_for_kind(kind)]


# ---------------------------------------------------------------------------
# Permission matrix
# ---------------------------------------------------------------------------

CALLER_KEYS: tuple[str, ...] = (
    DOMAIN_MODEL,
    REPOSITORY,
    SERVICE,
    BOSS_VIEW,
    EMPLOYEE_VIEW,
    AGENT_WORKER_KEY,
    AGENT_DECISION_KEY,
)

CALLER_LABELS: dict[str, str] = {
    DOMAIN_MODEL: "领域模型",
    REPOSITORY: "仓储",
    SERVICE: "服务",
    BOSS_VIEW: "老板视图",
    EMPLOYEE_VIEW: "员工视图",
    AGENT_WORKER_KEY: "执行智能体",
    AGENT_DECISION_KEY: "决策智能体",
}

_CALL_MATRIX: dict[str, frozenset[str]] = {
    # Pure business logic: other domain models and agents only.
    DOMAIN_MODEL: frozenset({DOMAIN_MODEL, AGENT_WORKER_KEY, AGENT_DECISION_KEY}),
    # Storage boundary: never calls tools.
    REPOSITORY: frozenset(),
    # Fixed business flows: domain, storage, services, service-like employee views, agents.
    SERVICE: frozenset(
        {DOMAIN_MODEL, REPOSITORY, SERVICE, EMPLOYEE_VIEW, AGENT_WORKER_KEY, AGENT_DECISION_KEY}
    ),
    # Boss view only talks to the decision-maker agent; it is that agent's conversation channel.
    BOSS_VIEW: frozenset({AGENT_DECISION_KEY}),
    # Employee view processes information itself; it initiates no tool calls.
    EMPLOYEE_VIEW: frozenset(),
    # Worker agents are tools for domain models, services and agents; no boss view.
    AGENT_WORKER_KEY: frozenset(
        {DOMAIN_MODEL, REPOSITORY, SERVICE, EMPLOYEE_VIEW, AGENT_WORKER_KEY, AGENT_DECISION_KEY}
    ),
    # Business decision-maker talking through the boss view may call every tool.
    AGENT_DECISION_KEY: frozenset(CALLER_KEYS),
}


def agent_key(role: str | None) -> str:
    return AGENT_DECISION_KEY if role == "decision_maker" else AGENT_WORKER_KEY


def class_permission_key(cls_or_kind: Any, role: str | None = None) -> str:
    """Return the permission-matrix key for a ClassSpec-like object or (kind, role)."""
    if hasattr(cls_or_kind, "kind"):
        kind = getattr(cls_or_kind, "kind")
        role = getattr(cls_or_kind, "agent_role", None)
    else:
        kind = str(cls_or_kind)
    if kind == AGENT:
        return agent_key(role)
    return kind


def can_call(caller_key: str, callee_key: str) -> bool:
    if caller_key not in _CALL_MATRIX or callee_key not in CALLER_KEYS:
        return False
    return callee_key in _CALL_MATRIX[caller_key]


def allowed_targets(caller_key: str) -> tuple[str, ...]:
    allowed = _CALL_MATRIX.get(caller_key, frozenset())
    return tuple(key for key in CALLER_KEYS if key in allowed)


def denied_targets(caller_key: str) -> tuple[str, ...]:
    allowed = _CALL_MATRIX.get(caller_key, frozenset())
    return tuple(key for key in CALLER_KEYS if key not in allowed)


def can_tool_call(caller: Any, callee: Any) -> bool:
    if getattr(callee, "kind", BFO_KIND) == BFO_KIND:
        return False
    return can_call(class_permission_key(caller), class_permission_key(callee))


def explain_call(caller_key: str, callee_key: str) -> tuple[bool, str]:
    """Return ``(allowed, Chinese explanation)`` for a matrix cell."""
    caller = CALLER_LABELS.get(caller_key, caller_key)
    callee = CALLER_LABELS.get(callee_key, callee_key)
    allowed = can_call(caller_key, callee_key)
    if allowed:
        if caller_key == AGENT_DECISION_KEY:
            return True, f"允许：{caller}通过老板视图对话，拥有调用全部工具的权限，可调用{callee}。"
        if caller_key == BOSS_VIEW and callee_key == AGENT_DECISION_KEY:
            return True, "允许：老板视图是决策智能体的对话通道，管理者通过它与决策智能体交互。"
        if callee_key in {AGENT_WORKER_KEY, AGENT_DECISION_KEY}:
            return True, f"允许：{caller}属于「非仓储 / 非视图」工具，可以调用智能体（{callee}）。"
        if callee_key == EMPLOYEE_VIEW:
            return True, f"允许：员工视图像服务一样处理信息，{caller}可以把它作为服务化视图调用。"
        if caller_key == SERVICE and callee_key == REPOSITORY:
            return True, "允许：服务编排仓储，通过仓储工具读取 / 保存业务实例。"
        if caller_key == DOMAIN_MODEL and callee_key == DOMAIN_MODEL:
            return True, "允许：领域模型之间可以组合纯业务逻辑。"
        if caller_key == SERVICE and callee_key in {DOMAIN_MODEL, SERVICE}:
            return True, f"允许：服务可以编排{callee}以完成固定业务流程。"
        if caller_key == AGENT_WORKER_KEY:
            return True, f"允许：执行型智能体可以调用{callee}完成被委托的任务。"
        return True, f"允许：{caller}可以调用{callee}。"

    if caller_key == REPOSITORY:
        return False, "禁止：仓储是纯存储工具，不调用任何其他工具。"
    if caller_key == EMPLOYEE_VIEW:
        return False, "禁止：员工视图自身只负责处理信息，不主动调用其他工具或智能体。"
    if caller_key == BOSS_VIEW:
        if callee_key in {AGENT_WORKER_KEY, AGENT_DECISION_KEY}:
            return False, "禁止：老板视图不能调用执行型智能体，只与决策智能体对话。"
        return False, f"禁止：老板视图不直接调用{callee}；它只通过决策智能体完成业务决策。"
    if callee_key in {AGENT_WORKER_KEY, AGENT_DECISION_KEY} and caller_key in {
        REPOSITORY,
        EMPLOYEE_VIEW,
        BOSS_VIEW,
    }:
        return False, f"禁止：智能体只能被非仓储 / 非视图工具调用（{caller}不能调用{callee}）。"
    if caller_key == DOMAIN_MODEL:
        return False, f"禁止：领域模型保持纯净，不依赖{callee}（只可调用领域模型与智能体）。"
    if caller_key == SERVICE and callee_key == BOSS_VIEW:
        return False, "禁止：服务不能调用老板视图；视图只面向用户交互。"
    return False, f"禁止：{caller}不能调用{callee}。"


def matrix_rows() -> tuple[str, ...]:
    return CALLER_KEYS


def matrix_columns() -> tuple[str, ...]:
    return CALLER_KEYS

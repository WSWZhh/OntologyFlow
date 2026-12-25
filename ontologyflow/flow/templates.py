"""Small editors / templates that assemble tools into a single-chain flow."""

from __future__ import annotations

from typing import Iterable

from ontologyflow.core.layout import layout_flow_chain
from ontologyflow.core.model import FlowSpec
from ontologyflow.core.permissions import (
    AGENT,
    BOSS_VIEW,
    DOMAIN_MODEL,
    EMPLOYEE_VIEW,
    REPOSITORY,
    SERVICE,
    default_operation,
)
from ontologyflow.services.workspace import StudioWorkspace, WorkspaceError

# Preferred left-to-right narrating order for a standard enterprise chain.
STANDARD_CHAIN_KINDS = (REPOSITORY, DOMAIN_MODEL, SERVICE, EMPLOYEE_VIEW, AGENT, BOSS_VIEW)

# Ordered sample chain used when no explicit class list is supplied.
DEFAULT_TOOL_CHAIN = (
    "cls_order_repository",
    "cls_pricing_service",
    "cls_risk_agent",
    "cls_employee_quote_view",
    "cls_boss_dashboard",
)


def append_class_chain(
    workspace: StudioWorkspace,
    flow_id: str,
    class_ids: Iterable[str],
    *,
    y: float = 230.0,
    x0: float = 60.0,
    dx: float = 250.0,
) -> list[str]:
    """Append the given tool classes to a flow as sequential nodes + edges."""
    flow = workspace.require_flow(flow_id)
    existing = list(flow.nodes)
    wanted = [cid for cid in class_ids if workspace.class_by_id(cid) is not None]
    if not wanted:
        raise WorkspaceError("没有可添加的工具类。")
    # Start after the current chain tail so the new nodes continue the chain.
    new_nodes = []
    offset = len(existing)
    positions = layout_flow_chain(len(existing) + len(wanted), x0=x0, y0=y, dx=dx)
    for index, class_id in enumerate(wanted):
        cls = workspace.require_class(class_id)
        if not cls.is_tool:
            raise WorkspaceError(f"BFO 内置类 {cls.name} 不能加入流程。")
        x, ny = positions[offset + index]
        node = workspace.add_flow_node(
            flow_id,
            class_id,
            x,
            ny,
            operation=default_operation(cls.kind),
            label=cls.name,
            description=cls.definition,
        )
        new_nodes.append(node)
    # Connect tail -> new head, then sequential edges.
    if existing and new_nodes:
        workspace.add_flow_edge(flow_id, existing[-1].id, new_nodes[0].id)
    for left, right in zip(new_nodes, new_nodes[1:]):
        workspace.add_flow_edge(flow_id, left.id, right.id)
    return [node.id for node in new_nodes]


def append_default_chain(workspace: StudioWorkspace, flow_id: str) -> list[str]:
    available = [cid for cid in DEFAULT_TOOL_CHAIN if workspace.class_by_id(cid) is not None]
    if available:
        return append_class_chain(workspace, flow_id, available)
    tools = workspace.tool_classes()
    if not tools:
        raise WorkspaceError("当前没有可用的工具类，请先创建自定义类。")
    ordered = sorted(
        tools,
        key=lambda cls: (
            STANDARD_CHAIN_KINDS.index(cls.kind) if cls.kind in STANDARD_CHAIN_KINDS else 99,
            cls.name,
        ),
    )
    return append_class_chain(workspace, flow_id, [cls.id for cls in ordered])


def chain_hint(flow: FlowSpec) -> str:
    """One-line text summary of a flow's chain for listboxes."""
    if not flow.nodes:
        return "（空流程）"
    return " → ".join(node.label for node in flow.nodes)

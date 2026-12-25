"""Validation / ordering for the single-chain flows executed by pydantic-graph."""

from __future__ import annotations

from ontologyflow.core.model import FlowNodeSpec, FlowSpec
from ontologyflow.core.ontology import can_be_tool, get_class, operation_valid


class FlowChainError(ValueError):
    pass


def ordered_flow_nodes(flow: FlowSpec, classes) -> list[FlowNodeSpec]:
    """Return flow nodes in execution order or raise ``FlowChainError``."""
    nodes = list(flow.nodes)
    if not nodes:
        raise FlowChainError(f"流程「{flow.name}」还没有节点。")
    node_map = {node.id: node for node in nodes}
    if len(node_map) != len(nodes):
        raise FlowChainError("流程中存在重复节点 ID。")

    for node in nodes:
        cls = get_class(classes, node.class_id)
        if cls is None:
            raise FlowChainError(f"节点「{node.label}」引用了不存在的类。")
        if not can_be_tool(cls):
            raise FlowChainError(f"节点「{node.label}」使用了 BFO 内置类，不能作为工具执行。")
        if not operation_valid(cls, node.operation):
            raise FlowChainError(f"节点「{node.label}」的操作 {node.operation!r} 不适用于 {cls.name}。")

    outgoing: dict[str, list[str]] = {node.id: [] for node in nodes}
    incoming: dict[str, list[str]] = {node.id: [] for node in nodes}
    seen_edges: set[tuple[str, str]] = set()
    for edge in flow.edges:
        if edge.source not in node_map or edge.target not in node_map:
            raise FlowChainError(f"连线 {edge.id} 引用了不存在的节点。")
        if edge.source == edge.target:
            raise FlowChainError("连线不能指向节点自身。")
        key = (edge.source, edge.target)
        if key in seen_edges:
            raise FlowChainError("存在重复连线。")
        seen_edges.add(key)
        outgoing[edge.source].append(edge.target)
        incoming[edge.target].append(edge.source)

    for node in nodes:
        if len(outgoing[node.id]) > 1:
            raise FlowChainError(
                f"节点「{node.label}」有 {len(outgoing[node.id])} 条出边；当前执行器只支持单链（每个节点最多 1 个后继）。"
            )
        if len(incoming[node.id]) > 1:
            raise FlowChainError(
                f"节点「{node.label}」有 {len(incoming[node.id])} 条入边；当前执行器只支持单链（每个节点最多 1 个前驱）。"
            )

    starts = [node.id for node in nodes if not incoming[node.id]]
    if len(starts) != 1:
        raise FlowChainError("流程需要且只能有一个起始节点（入度为 0 的节点）。")
    if len(flow.edges) != len(nodes) - 1:
        raise FlowChainError("流程必须是一条连通单链：边数应等于节点数减 1，且不能断开。")

    ordered: list[FlowNodeSpec] = []
    current: str | None = starts[0]
    while current is not None:
        ordered.append(node_map[current])
        next_ids = outgoing[current]
        current = next_ids[0] if next_ids else None
        if len(ordered) > len(nodes):
            raise FlowChainError("流程中存在环。")
    if len(ordered) != len(nodes):
        raise FlowChainError("流程不是单一连通链：存在无法到达的节点。")
    return ordered

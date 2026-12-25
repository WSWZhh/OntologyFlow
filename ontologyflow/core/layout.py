"""Deterministic layered tree layout for the BFO / custom ontology canvas."""

from __future__ import annotations

from typing import Iterable

from ontologyflow.core.model import ClassSpec

ONTOLOGY_NODE_W = 176.0
ONTOLOGY_NODE_H = 52.0
ONTOLOGY_COL_GAP = 64.0
ONTOLOGY_ROW_GAP = 18.0
ONTOLOGY_MARGIN = 40.0


def _depths(classes: list[ClassSpec]) -> dict[str, int]:
    by_id = {cls.id: cls for cls in classes}
    depths: dict[str, int] = {}

    def visit(cls: ClassSpec, trail: set[str]) -> int:
        if cls.id in depths:
            return depths[cls.id]
        parent = by_id.get(cls.parent_id or "")
        if parent is None or parent.id == cls.id or parent.id in trail:
            depths[cls.id] = 0
            return 0
        trail.add(cls.id)
        value = visit(parent, trail) + 1
        trail.discard(cls.id)
        depths[cls.id] = value
        return value

    for cls in classes:
        visit(cls, set())
    return depths


def layout_ontology(classes: Iterable[ClassSpec]) -> dict[str, tuple[float, float]]:
    """Left-to-right layered tree layout.

    All nodes are placed in deterministic columns by depth and stacked in rows,
    with children grouped below their parent to keep BFO inheritance edges readable
    in a roughly 1450 x 800 world area.
    """
    items = list(classes)
    if not items:
        return {}
    depths = _depths(items)
    max_depth = max(depths.values())
    layers: dict[int, list[ClassSpec]] = {depth: [] for depth in range(max_depth + 1)}
    for cls in items:
        layers[depths[cls.id]].append(cls)

    # Reorder each layer by parent order from the previous layer (barycentric-like).
    ordered_layers: dict[int, list[ClassSpec]] = {0: list(layers.get(0, []))}
    for depth in range(1, max_depth + 1):
        ordered: list[ClassSpec] = []
        included: set[str] = set()
        for parent in ordered_layers.get(depth - 1, []):
            for cls in items:
                if cls.id not in included and cls.parent_id == parent.id and depths[cls.id] == depth:
                    ordered.append(cls)
                    included.add(cls.id)
        for cls in layers.get(depth, []):
            if cls.id not in included:
                ordered.append(cls)
                included.add(cls.id)
        ordered_layers[depth] = ordered

    positions: dict[str, tuple[float, float]] = {}
    for depth, layer in ordered_layers.items():
        x = ONTOLOGY_MARGIN + depth * (ONTOLOGY_NODE_W + ONTOLOGY_COL_GAP)
        for row, cls in enumerate(layer):
            y = ONTOLOGY_MARGIN + row * (ONTOLOGY_NODE_H + ONTOLOGY_ROW_GAP)
            positions[cls.id] = (x, y)
    return positions


def apply_ontology_layout(classes: list[ClassSpec]) -> None:
    positions = layout_ontology(classes)
    for cls in classes:
        pos = positions.get(cls.id)
        if pos is not None:
            cls.x, cls.y = pos


def ontology_bounds(classes: Iterable[ClassSpec]) -> tuple[float, float, float, float]:
    items = list(classes)
    if not items:
        return 0.0, 0.0, 0.0, 0.0
    min_x = min(cls.x for cls in items)
    min_y = min(cls.y for cls in items)
    max_x = max(cls.x + ONTOLOGY_NODE_W for cls in items)
    max_y = max(cls.y + ONTOLOGY_NODE_H for cls in items)
    return min_x, min_y, max_x, max_y


def layout_flow_chain(count: int, *, x0: float = 60.0, y0: float = 240.0, dx: float = 250.0) -> list[tuple[float, float]]:
    return [(x0 + index * dx, y0) for index in range(count)]

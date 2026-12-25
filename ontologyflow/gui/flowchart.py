"""A reusable, dependency-free Tkinter flowchart / ontology canvas.

Features
--------
* Infinite-style world coordinates with pan (drag blank area or middle mouse) and
  pointer-centred wheel zoom.
* Rounded node cards with accent colours, kind badge, title and subtitle.
* Bezier edges with arrow heads, optional labels and edge selection.
* Node dragging (snapped to a small grid), port-drag edge creation, double-click
  callbacks and Delete-key handling.
* Status rings (running / success / error) and fit-to-view / focus helpers.

The canvas is deliberately UI-framework agnostic: the surrounding tab supplies plain
``CanvasNode`` / ``CanvasEdge`` dataclasses and reacts to callbacks.
"""

from __future__ import annotations

import json
import math
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, field
from typing import Any, Callable

from ontologyflow.gui import theme


@dataclass
class CanvasNode:
    id: str
    x: float
    y: float
    title: str
    subtitle: str = ""
    badge: str = ""
    accent: str = theme.ACCENT
    width: float = 188.0
    height: float = 82.0
    status: str | None = None
    payload: Any = None


@dataclass
class CanvasEdge:
    id: str
    source: str
    target: str
    label: str = ""


class FlowchartCanvas(tk.Canvas):
    """World-coordinate canvas for flowcharts and ontology graphs."""

    NODE_FILL = "#12213A"
    NODE_FILL_SELECTED = "#162A47"
    GRID_COLOR = "#102036"

    def __init__(
        self,
        parent: tk.Misc,
        *,
        connectable: bool = True,
        on_select: Callable[[str | None, str | None], None] | None = None,
        on_node_moved: Callable[[str, float, float, bool], None] | None = None,
        on_connect: Callable[[str, str], None] | None = None,
        on_delete: Callable[[str, str], None] | None = None,
        on_blank_double_click: Callable[[float, float], None] | None = None,
        on_node_double_click: Callable[[str], None] | None = None,
        empty_text: str = "暂无节点",
        **kwargs: Any,
    ):
        kwargs.setdefault("bg", theme.BG)
        kwargs.setdefault("highlightthickness", 0)
        kwargs.setdefault("bd", 0)
        kwargs.setdefault("takefocus", 1)
        super().__init__(parent, **kwargs)

        self.connectable = connectable
        self.on_select = on_select
        self.on_node_moved = on_node_moved
        self.on_connect = on_connect
        self.on_delete = on_delete
        self.on_blank_double_click = on_blank_double_click
        self.on_node_double_click = on_node_double_click
        self.empty_text = empty_text

        self.nodes: list[CanvasNode] = []
        self.edges: list[CanvasEdge] = []
        self._nodes: dict[str, CanvasNode] = {}
        self._edges: dict[str, CanvasEdge] = {}

        # View transform: screen = offset + world * scale
        self.scale: float = 1.0
        self.offset_x: float = 0.0
        self.offset_y: float = 0.0
        self._fit_pending: bool = True
        self._has_view: bool = False

        self.selected_kind: str | None = None
        self.selected_id: str | None = None

        # Interaction state
        self._mode: str | None = None
        self._drag_node_id: str | None = None
        self._drag_offset: tuple[float, float] = (0.0, 0.0)
        self._connect_source: str | None = None
        self._temp_end: tuple[float, float] | None = None
        self._connect_hover: str | None = None
        self._pan_start: tuple[int, int] = (0, 0)
        self._pan_origin: tuple[float, float] = (0.0, 0.0)
        self._pan_moved: bool = False

        # Hit-test caches (screen coordinates)
        self._node_screen: dict[str, tuple[float, float, float, float]] = {}
        self._edge_screen: dict[str, list[tuple[float, float]]] = {}
        self._font_cache: dict[tuple[int, str, bool], tkfont.Font] = {}

        self.bind("<Configure>", self._on_configure)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<ButtonPress-2>", self._on_middle_press)
        self.bind("<B2-Motion>", self._on_middle_motion)
        self.bind("<ButtonRelease-2>", self._on_middle_release)
        self.bind("<Double-Button-1>", self._on_double_click)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", self._on_wheel)
        self.bind("<Button-5>", self._on_wheel)
        self.bind("<Delete>", self._on_delete_key)
        self.bind("<BackSpace>", self._on_delete_key)
        self.bind("<Home>", lambda _e: self.fit_to_view())

    # ------------------------------------------------------------------
    # Public data / view API
    # ------------------------------------------------------------------
    def set_data(
        self,
        nodes: list[CanvasNode],
        edges: list[CanvasEdge],
        *,
        fit: bool = False,
    ) -> None:
        self.nodes = list(nodes)
        self.edges = list(edges)
        self._nodes = {node.id: node for node in nodes}
        self._edges = {edge.id: edge for edge in edges}
        if self.selected_id is not None:
            if self.selected_kind == "node" and self.selected_id not in self._nodes:
                self.selected_kind = self.selected_id = None
            elif self.selected_kind == "edge" and self.selected_id not in self._edges:
                self.selected_kind = self.selected_id = None
        if fit:
            self._fit_pending = True
            if self.winfo_width() > 80 and self.winfo_height() > 80:
                self.fit_to_view()
                return
        self.redraw()

    def set_connectable(self, value: bool) -> None:
        self.connectable = value
        self.redraw()

    def update_node_position(self, node_id: str, x: float, y: float) -> None:
        node = self._nodes.get(node_id)
        if node is not None:
            node.x, node.y = x, y
            self.redraw()

    def set_node_status(self, statuses: dict[str, str | None]) -> None:
        for node_id, status in statuses.items():
            node = self._nodes.get(node_id)
            if node is not None:
                node.status = status
        self.redraw()

    def clear_statuses(self) -> None:
        changed = False
        for node in self.nodes:
            if node.status is not None:
                node.status = None
                changed = True
        if changed:
            self.redraw()

    def select_node(self, node_id: str | None, *, notify: bool = True) -> None:
        if node_id is not None and node_id not in self._nodes:
            node_id = None
        self.selected_kind = "node" if node_id else None
        self.selected_id = node_id
        if notify and self.on_select:
            self.on_select(self.selected_kind, self.selected_id)
        self.redraw()

    def select_edge(self, edge_id: str | None, *, notify: bool = True) -> None:
        if edge_id is not None and edge_id not in self._edges:
            edge_id = None
        self.selected_kind = "edge" if edge_id else None
        self.selected_id = edge_id
        if notify and self.on_select:
            self.on_select(self.selected_kind, self.selected_id)
        self.redraw()

    def clear_selection(self, *, notify: bool = True) -> None:
        self.selected_kind = None
        self.selected_id = None
        if notify and self.on_select:
            self.on_select(None, None)
        self.redraw()

    def request_fit(self) -> None:
        self._fit_pending = True
        if self.winfo_width() > 80 and self.winfo_height() > 80:
            self.fit_to_view()

    def fit_to_view(self, padding: float = 44.0) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 80 or height <= 80:
            self._fit_pending = True
            return
        self._fit_pending = False
        self._has_view = True
        if not self.nodes:
            self.scale = 1.0
            self.offset_x = width / 2.0
            self.offset_y = height / 2.0
            self.redraw()
            return
        min_x = min(node.x for node in self.nodes)
        min_y = min(node.y for node in self.nodes)
        max_x = max(node.x + node.width for node in self.nodes)
        max_y = max(node.y + node.height for node in self.nodes)
        world_w = max(1.0, max_x - min_x)
        world_h = max(1.0, max_y - min_y)
        avail_w = max(40.0, width - 2 * padding)
        avail_h = max(40.0, height - 2 * padding)
        scale = min(avail_w / world_w, avail_h / world_h)
        scale = max(0.18, min(1.12, scale))
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0
        self.scale = scale
        self.offset_x = width / 2.0 - cx * scale
        self.offset_y = height / 2.0 - cy * scale
        self.redraw()

    def focus_node(self, node_id: str, target_scale: float = 1.0, *, notify_select: bool = True) -> None:
        node = self._nodes.get(node_id)
        if node is None:
            return
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 80 or height <= 80:
            return
        self.scale = max(0.25, min(2.4, target_scale))
        self.offset_x = width / 2.0 - (node.x + node.width / 2.0) * self.scale
        self.offset_y = height / 2.0 - (node.y + node.height / 2.0) * self.scale
        self._fit_pending = False
        if notify_select:
            self.selected_kind = "node"
            self.selected_id = node_id
            if self.on_select:
                self.on_select("node", node_id)
        self.redraw()

    def zoom_by(self, factor: float, center: tuple[float, float] | None = None) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 80 or height <= 80:
            return
        cx, cy = center if center is not None else (width / 2.0, height / 2.0)
        new_scale = max(0.18, min(2.8, self.scale * factor))
        if abs(new_scale - self.scale) < 1e-6:
            return
        wx = (cx - self.offset_x) / self.scale
        wy = (cy - self.offset_y) / self.scale
        self.scale = new_scale
        self.offset_x = cx - wx * new_scale
        self.offset_y = cy - wy * new_scale
        self._fit_pending = False
        self.redraw()

    def zoom_in(self) -> None:
        self.zoom_by(1.2)

    def zoom_out(self) -> None:
        self.zoom_by(1 / 1.2)

    def zoom_reset(self) -> None:
        self.zoom_by(1.0 / self.scale)

    def world_to_screen(self, x: float, y: float) -> tuple[float, float]:
        return self.offset_x + x * self.scale, self.offset_y + y * self.scale

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        return (sx - self.offset_x) / self.scale, (sy - self.offset_y) / self.scale

    def viewport_center_world(self) -> tuple[float, float]:
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        return self.screen_to_world(width / 2.0, height / 2.0)

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def _on_configure(self, event: Any) -> None:
        if event.width > 80 and event.height > 80:
            if self._fit_pending or not self._has_view:
                self.fit_to_view()
            else:
                self.redraw()

    def _node_at(self, sx: float, sy: float) -> str | None:
        for node in reversed(self.nodes):
            rect = self._node_screen.get(node.id)
            if rect is None:
                continue
            x1, y1, x2, y2 = rect
            if x1 - 2 <= sx <= x2 + 2 and y1 - 2 <= sy <= y2 + 2:
                return node.id
        return None

    def _port_at(self, sx: float, sy: float) -> str | None:
        if not self.connectable:
            return None
        for node in reversed(self.nodes):
            rect = self._node_screen.get(node.id)
            if rect is None:
                continue
            x1, y1, x2, y2 = rect
            px, py = x2, (y1 + y2) / 2.0
            if math.hypot(sx - px, sy - py) <= 13:
                return node.id
        return None

    def _edge_at(self, sx: float, sy: float) -> str | None:
        best_id: str | None = None
        best_dist = 10.0
        for edge_id, points in self._edge_screen.items():
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                dist = _point_segment_distance(sx, sy, ax, ay, bx, by)
                if dist < best_dist:
                    best_dist = dist
                    best_id = edge_id
        return best_id

    def _on_press(self, event: Any) -> None:
        self.focus_set()
        sx, sy = float(event.x), float(event.y)
        port_node = self._port_at(sx, sy)
        if port_node is not None:
            self._begin_connect(port_node, sx, sy)
            return
        node_id = self._node_at(sx, sy)
        if node_id is not None:
            node = self._nodes[node_id]
            wx, wy = self.screen_to_world(sx, sy)
            self._mode = "node"
            self._drag_node_id = node_id
            self._drag_offset = (wx - node.x, wy - node.y)
            self.selected_kind = "node"
            self.selected_id = node_id
            if self.on_select:
                self.on_select("node", node_id)
            self.configure(cursor="fleur")
            self.redraw()
            return
        edge_id = self._edge_at(sx, sy)
        if edge_id is not None:
            self.selected_kind = "edge"
            self.selected_id = edge_id
            self._mode = None
            if self.on_select:
                self.on_select("edge", edge_id)
            self.redraw()
            return
        # Blank area: clear selection and start panning.
        changed = self.selected_id is not None
        self.selected_kind = None
        self.selected_id = None
        if changed and self.on_select:
            self.on_select(None, None)
        self._mode = "pan"
        self._pan_start = (int(sx), int(sy))
        self._pan_origin = (self.offset_x, self.offset_y)
        self._pan_moved = False
        self.configure(cursor="fleur")
        self.redraw()

    def _begin_connect(self, source_id: str, sx: float, sy: float) -> None:
        if not self.connectable:
            return
        self._mode = "connect"
        self._connect_source = source_id
        self._temp_end = (sx, sy)
        self._connect_hover = None
        self.selected_kind = "node"
        self.selected_id = source_id
        if self.on_select:
            self.on_select("node", source_id)
        self.configure(cursor="crosshair")
        self.redraw()

    def _on_motion(self, event: Any) -> None:
        sx, sy = float(event.x), float(event.y)
        if self._mode == "connect":
            self._temp_end = (sx, sy)
            target = self._node_at(sx, sy)
            self._connect_hover = target if target != self._connect_source else None
            self.redraw()
            return
        if self._mode == "node" and self._drag_node_id:
            node = self._nodes.get(self._drag_node_id)
            if node is None:
                return
            wx, wy = self.screen_to_world(sx, sy)
            new_x = _snap(wx - self._drag_offset[0], 5.0)
            new_y = _snap(wy - self._drag_offset[1], 5.0)
            node.x, node.y = new_x, new_y
            if self.on_node_moved:
                self.on_node_moved(node.id, new_x, new_y, False)
            self.redraw()
            return
        if self._mode == "pan":
            dx = sx - self._pan_start[0]
            dy = sy - self._pan_start[1]
            if abs(dx) > 2 or abs(dy) > 2:
                self._pan_moved = True
            self.offset_x = self._pan_origin[0] + dx
            self.offset_y = self._pan_origin[1] + dy
            self._fit_pending = False
            self.redraw()
            return
        # Hover cursor feedback
        if self._port_at(sx, sy) is not None:
            self.configure(cursor="crosshair")
        elif self._node_at(sx, sy) is not None:
            self.configure(cursor="hand2")
        elif self._edge_at(sx, sy) is not None:
            self.configure(cursor="hand2")
        else:
            self.configure(cursor="")

    def _on_release(self, event: Any) -> None:
        sx, sy = float(event.x), float(event.y)
        mode = self._mode
        self._mode = None
        if mode == "connect":
            source = self._connect_source
            target = self._node_at(sx, sy)
            self._connect_source = None
            self._temp_end = None
            self._connect_hover = None
            self.configure(cursor="")
            if source and target and source != target and self.on_connect:
                self.on_connect(source, target)
            self.redraw()
            return
        if mode == "node":
            node_id = self._drag_node_id
            self._drag_node_id = None
            self.configure(cursor="")
            if node_id and node_id in self._nodes and self.on_node_moved:
                node = self._nodes[node_id]
                self.on_node_moved(node_id, node.x, node.y, True)
            self.redraw()
            return
        if mode == "pan":
            self.configure(cursor="")
            self.redraw()

    def _on_middle_press(self, event: Any) -> None:
        self.focus_set()
        self._mode = "pan"
        self._pan_start = (event.x, event.y)
        self._pan_origin = (self.offset_x, self.offset_y)
        self._pan_moved = True
        self.configure(cursor="fleur")

    def _on_middle_motion(self, event: Any) -> None:
        if self._mode != "pan":
            return
        self.offset_x = self._pan_origin[0] + (event.x - self._pan_start[0])
        self.offset_y = self._pan_origin[1] + (event.y - self._pan_start[1])
        self._fit_pending = False
        self.redraw()

    def _on_middle_release(self, _event: Any) -> None:
        if self._mode == "pan":
            self._mode = None
            self.configure(cursor="")

    def _on_double_click(self, event: Any) -> None:
        # Release any press state first; double click is a distinct gesture.
        mode = self._mode
        self._mode = None
        self._drag_node_id = None
        self._connect_source = None
        self._temp_end = None
        self._connect_hover = None
        self.configure(cursor="")
        if mode == "pan" and self._pan_moved:
            return
        sx, sy = float(event.x), float(event.y)
        node_id = self._node_at(sx, sy)
        if node_id is not None:
            if self.on_node_double_click:
                self.on_node_double_click(node_id)
            return
        if self.on_blank_double_click and self._edge_at(sx, sy) is None:
            wx, wy = self.screen_to_world(sx, sy)
            self.on_blank_double_click(wx, wy)

    def _on_wheel(self, event: Any) -> str:
        if getattr(event, "num", None) == 4:
            factor = 1.12
        elif getattr(event, "num", None) == 5:
            factor = 1 / 1.12
        else:
            delta = getattr(event, "delta", 0)
            if delta == 0:
                return "break"
            factor = 1.12 if delta > 0 else 1 / 1.12
        self.zoom_by(factor, (float(event.x), float(event.y)))
        return "break"

    def _on_delete_key(self, _event: Any) -> str | None:
        if not self.connectable:
            return None
        if self.selected_kind and self.selected_id:
            kind, item_id = self.selected_kind, self.selected_id
            self.selected_kind = None
            self.selected_id = None
            if self.on_delete:
                self.on_delete(kind, item_id)
            else:
                self.redraw()
            return "break"
        return None

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _font(self, pixels: int, weight: str = "normal", *, mono: bool = False) -> tkfont.Font:
        pixels = max(8, int(pixels))
        key = (pixels, weight, mono)
        cached = self._font_cache.get(key)
        if cached is None:
            family = theme.mono(10)[0] if mono else theme.font(10)[0]
            cached = tkfont.Font(family=family, size=-pixels, weight=weight)
            self._font_cache[key] = cached
        return cached

    def _fit_text(self, text: str, font_obj: tkfont.Font, max_width: float) -> str:
        if max_width <= 8:
            return ""
        if font_obj.measure(text) <= max_width:
            return text
        ellipsis = "…"
        low, high = 0, len(text)
        while low < high:
            mid = (low + high + 1) // 2
            if font_obj.measure(text[:mid] + ellipsis) <= max_width:
                low = mid
            else:
                high = mid - 1
        return text[:low] + ellipsis if low > 0 else ellipsis

    def _rounded_rect(self, x1: float, y1: float, x2: float, y2: float, radius: float, **kwargs: Any) -> int:
        r = max(0.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
        points = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return self.create_polygon(points, smooth=True, splinesteps=18, **kwargs)

    def redraw(self) -> None:
        self.delete("all")
        self._node_screen.clear()
        self._edge_screen.clear()
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        self._draw_grid(width, height)

        for edge in self.edges:
            self._draw_edge(edge, width, height)

        if not self.nodes:
            cx, cy = width / 2.0, height / 2.0
            self.create_text(cx, cy - 12, text=self.empty_text, fill=theme.MUTED, font=self._font(14, "bold"))
            hint = (
                "从左侧选择工具后双击画布空白处添加节点；拖动节点右侧圆点连接到另一个节点"
                if self.connectable
                else "在左侧层级树或画布中选择一个类查看详情"
            )
            self.create_text(cx, cy + 16, text=hint, fill=theme.MUTED_DIM, font=self._font(11))

        for node in self.nodes:
            self._draw_node(node)

        if self._mode == "connect" and self._connect_source and self._temp_end is not None:
            self._draw_temp_edge(self._connect_source, self._temp_end)

    def _draw_grid(self, width: int, height: int) -> None:
        self.create_rectangle(0, 0, width, height, fill=theme.BG, outline="")
        if not self._has_view and not self.nodes:
            return
        world_step = 48.0
        step_px = world_step * self.scale
        # Keep on-screen spacing sensible when zoomed far in / out.
        while step_px < 22 and step_px > 0:
            world_step *= 2
            step_px *= 2
        if step_px <= 0 or step_px > 160:
            return
        left_w = (0 - self.offset_x) / self.scale
        top_w = (0 - self.offset_y) / self.scale
        right_w = (width - self.offset_x) / self.scale
        bottom_w = (height - self.offset_y) / self.scale
        start_x = math.floor(left_w / world_step) * world_step
        start_y = math.floor(top_w / world_step) * world_step
        x = start_x
        while x <= right_w + world_step:
            sx = self.offset_x + x * self.scale
            self.create_line(sx, 0, sx, height, fill=self.GRID_COLOR)
            x += world_step
        y = start_y
        while y <= bottom_w + world_step:
            sy = self.offset_y + y * self.scale
            self.create_line(0, sy, width, sy, fill=self.GRID_COLOR)
            y += world_step

    def _edge_geometry(self, source: CanvasNode, target: CanvasNode) -> tuple[tuple[float, float], tuple[float, float], list[tuple[float, float]]]:
        srect = self._node_screen[source.id]
        trect = self._node_screen[target.id]
        sx, sy = srect[2], (srect[1] + srect[3]) / 2.0
        tx, ty = trect[0], (trect[1] + trect[3]) / 2.0
        bend = max(48.0 * self.scale, abs(tx - sx) * 0.45, 34.0)
        c1 = (sx + bend, sy)
        c2 = (tx - bend, ty)
        points: list[tuple[float, float]] = []
        steps = 26
        for index in range(steps + 1):
            t = index / steps
            mt = 1 - t
            px = mt**3 * sx + 3 * mt**2 * t * c1[0] + 3 * mt * t**2 * c2[0] + t**3 * tx
            py = mt**3 * sy + 3 * mt**2 * t * c1[1] + 3 * mt * t**2 * c2[1] + t**3 * ty
            points.append((px, py))
        return (sx, sy), (tx, ty), points

    def _draw_edge(self, edge: CanvasEdge, _width: int, _height: int) -> None:
        source = self._nodes.get(edge.source)
        target = self._nodes.get(edge.target)
        if source is None or target is None:
            return
        # Targets are drawn later; their rectangles exist only if we draw edges after
        # nodes.  To keep edges underneath nodes we precompute rectangles here.
        if target.id not in self._node_screen:
            tx, ty = self.world_to_screen(target.x, target.y)
            self._node_screen[target.id] = (tx, ty, tx + target.width * self.scale, ty + target.height * self.scale)
        if source.id not in self._node_screen:
            sx, sy = self.world_to_screen(source.x, source.y)
            self._node_screen[source.id] = (sx, sy, sx + source.width * self.scale, sy + source.height * self.scale)
        _, _, points = self._edge_geometry(source, target)
        self._edge_screen[edge.id] = points
        flat: list[float] = []
        for px, py in points:
            flat.extend((px, py))
        selected = self.selected_kind == "edge" and self.selected_id == edge.id
        base_color = theme.ACCENT if selected else "#4E79A8"
        line_width = max(2.0, 3.2 * self.scale) if selected else max(1.6, 2.2 * self.scale)
        if selected:
            self.create_line(*flat, fill=theme.ACCENT_SOFT, width=line_width + 5, smooth=True, capstyle="round", joinstyle="round")
        self.create_line(*flat, fill=base_color, width=line_width, smooth=True, capstyle="round", joinstyle="round")
        # Start dot
        sx0, sy0 = points[0]
        self.create_oval(sx0 - 3.5, sy0 - 3.5, sx0 + 3.5, sy0 + 3.5, fill=base_color, outline="")
        # Arrow head at target port.
        end_x, end_y = points[-1]
        prev_x, prev_y = points[-3] if len(points) >= 3 else points[-2]
        angle = math.atan2(end_y - prev_y, end_x - prev_x)
        size = max(8.0, min(13.0, 10.0 * max(self.scale, 0.6)))
        wing = math.radians(26)
        p1 = (end_x - size * math.cos(angle - wing), end_y - size * math.sin(angle - wing))
        p2 = (end_x - size * math.cos(angle + wing), end_y - size * math.sin(angle + wing))
        self.create_polygon(end_x, end_y, p1[0], p1[1], p2[0], p2[1], fill=base_color, outline=base_color)
        # Label pill at curve midpoint
        if edge.label:
            mid_x, mid_y = points[len(points) // 2]
            label_font = self._font(max(8, int(round(10 * self.scale))), "bold")
            text = self._fit_text(edge.label, label_font, 150 * max(self.scale, 0.8))
            tw = label_font.measure(text)
            th = label_font.metrics("linespace")
            pad_x, pad_y = 7, 3
            self._rounded_rect(
                mid_x - tw / 2 - pad_x,
                mid_y - th / 2 - pad_y,
                mid_x + tw / 2 + pad_x,
                mid_y + th / 2 + pad_y,
                6,
                fill="#0B172A",
                outline=theme.ACCENT if selected else theme.BORDER_LIGHT,
                width=1,
            )
            self.create_text(mid_x, mid_y, text=text, fill=theme.TEXT if selected else theme.TEXT_SOFT, font=label_font)

    def _draw_temp_edge(self, source_id: str, end_screen: tuple[float, float]) -> None:
        source = self._nodes.get(source_id)
        if source is None:
            return
        rect = self._node_screen.get(source_id)
        if rect is None:
            return
        sx, sy = rect[2], (rect[1] + rect[3]) / 2.0
        tx, ty = end_screen
        bend = max(44.0, abs(tx - sx) * 0.45)
        points: list[float] = []
        steps = 20
        for index in range(steps + 1):
            t = index / steps
            mt = 1 - t
            c1x, c1y = sx + bend, sy
            c2x, c2y = tx - bend, ty
            px = mt**3 * sx + 3 * mt**2 * t * c1x + 3 * mt * t**2 * c2x + t**3 * tx
            py = mt**3 * sy + 3 * mt**2 * t * c1y + 3 * mt * t**2 * c2y + t**3 * ty
            points.extend((px, py))
        self.create_line(*points, fill=theme.ACCENT, width=2.4, dash=(6, 4), smooth=True)
        r = 7.0 if self._connect_hover else 4.5
        fill = theme.SUCCESS if self._connect_hover else theme.ACCENT
        self.create_oval(tx - r, ty - r, tx + r, ty + r, fill=fill, outline="#FFFFFF", width=1)
        self.create_oval(tx - 2, ty - 2, tx + 2, ty + 2, fill="#04121F", outline="")

    def _draw_node(self, node: CanvasNode) -> None:
        x1, y1 = self.world_to_screen(node.x, node.y)
        x2 = x1 + node.width * self.scale
        y2 = y1 + node.height * self.scale
        self._node_screen[node.id] = (x1, y1, x2, y2)
        h = y2 - y1
        w = x2 - x1
        selected = self.selected_kind == "node" and self.selected_id == node.id
        is_connect_source = self._mode == "connect" and self._connect_source == node.id
        is_connect_target = self._mode == "connect" and self._connect_hover == node.id
        radius = max(5.0, min(14.0, 12.0 * max(self.scale, 0.55)))

        # Drop shadow
        self._rounded_rect(x1 + 3, y1 + 4, x2 + 3, y2 + 4, radius, fill=theme.BG_DEEP, outline="")
        fill = self.NODE_FILL_SELECTED if selected else self.NODE_FILL
        border_color = theme.BORDER_LIGHT
        border_width = max(1.0, 1.2)
        if node.status == "running":
            border_color, border_width = theme.WARNING, 2.5
        elif node.status == "success":
            border_color, border_width = theme.SUCCESS, 2.3
        elif node.status == "error":
            border_color, border_width = theme.DANGER, 2.5
        if is_connect_target:
            border_color, border_width = theme.SUCCESS, 2.7
            fill = "#143328"
        elif is_connect_source:
            border_color, border_width = theme.ACCENT, 2.5
        elif selected:
            border_color, border_width = theme.ACCENT, 2.4

        # Subtle outer highlight for selection/status.
        if selected or node.status or is_connect_target or is_connect_source:
            glow = border_color
            self._rounded_rect(x1 - 3, y1 - 3, x2 + 3, y2 + 3, radius + 3, fill="", outline=glow, width=1)
        self._rounded_rect(x1, y1, x2, y2, radius, fill=fill, outline=border_color, width=border_width)
        # Left accent bar
        bar_w = max(2.0, min(5.0, w * 0.035))
        bar_top = y1 + 7
        bar_bottom = y2 - 7
        if bar_bottom > bar_top:
            self.create_line(x1 + bar_w + 1, bar_top, x1 + bar_w + 1, bar_bottom, fill=node.accent,
                             width=bar_w, capstyle="round")

        content_left = x1 + max(10.0, bar_w * 2 + 7)
        content_right = x2 - 9
        max_text_w = max(10.0, content_right - content_left)

        if h >= 64:
            pad_y = max(8.0, min(12.0, h * 0.13))
            badge_px = max(9, int(round(10 * max(self.scale, 0.75))))
            badge_font = self._font(badge_px, "bold")
            cursor_y = y1 + pad_y * 0.72
            if node.badge:
                text = self._fit_text(node.badge, badge_font, max_text_w * 0.7)
                tw = badge_font.measure(text)
                th = badge_font.metrics("linespace")
                self._rounded_rect(
                    content_left - 2, cursor_y - 2, content_left + tw + 8, cursor_y + th + 2, 6,
                    fill=theme.blend(node.accent, fill, 0.2), outline="",
                )
                self.create_text(content_left + 3, cursor_y + th / 2, text=text, anchor="w", fill=node.accent, font=badge_font)
            title_px = max(11, int(round(14 * max(self.scale, 0.65))))
            title_font = self._font(title_px, "bold")
            title_th = title_font.metrics("linespace")
            title_y = cursor_y + badge_font.metrics("linespace") + max(3.0, 4 * self.scale)
            title_text = self._fit_text(node.title, title_font, max_text_w)
            self.create_text(content_left, title_y, text=title_text, anchor="nw", fill="#F4F8FF", font=title_font)
            subtitle_px = max(9, int(round(10 * max(self.scale, 0.65))))
            subtitle_font = self._font(subtitle_px)
            subtitle_y = title_y + title_th + max(1.0, 2 * self.scale)
            if node.subtitle and subtitle_y + subtitle_font.metrics("linespace") <= y2 - 3:
                sub_text = self._fit_text(node.subtitle, subtitle_font, max_text_w)
                self.create_text(content_left, subtitle_y, text=sub_text, anchor="nw", fill="#9DB4D2", font=subtitle_font)
        elif h >= 40:
            pad_y = max(5.0, min(8.0, h * 0.14))
            title_px = max(10, int(round(13 * max(self.scale, 0.6))))
            title_font = self._font(title_px, "bold")
            title_th = title_font.metrics("linespace")
            title_y = y1 + pad_y
            title_text = self._fit_text(node.title, title_font, max_text_w)
            self.create_text(content_left, title_y, text=title_text, anchor="nw", fill="#F4F8FF", font=title_font)
            subtitle_px = max(8, int(round(9.5 * max(self.scale, 0.6))))
            subtitle_font = self._font(subtitle_px)
            sub_th = subtitle_font.metrics("linespace")
            sub_y = y2 - pad_y * 0.75 - sub_th
            if node.subtitle and sub_y >= title_y + title_th - 1:
                sub_text = self._fit_text(node.subtitle, subtitle_font, max_text_w)
                self.create_text(content_left, sub_y, text=sub_text, anchor="nw", fill="#9DB4D2", font=subtitle_font)
        else:
            title_px = max(8, int(round(11 * max(self.scale, 0.55))))
            title_font = self._font(title_px, "bold")
            title_th = title_font.metrics("linespace")
            title_text = self._fit_text(node.title, title_font, max_text_w)
            self.create_text(content_left, (y1 + y2) / 2.0, text=title_text, anchor="w", fill="#F4F8FF", font=title_font)

        # Connection ports (only when edges can be created).
        if self.connectable:
            cy = (y1 + y2) / 2.0
            # Input port
            self.create_oval(x1 - 4, cy - 4, x1 + 4, cy + 4, fill=theme.BG, outline=theme.BORDER_LIGHT, width=1.5)
            # Output port (drag source)
            active = selected or is_connect_source or self._port_at(0, 0) == node.id
            r = 6.5 if (selected or is_connect_source) else 5.0
            port_fill = node.accent if (selected or is_connect_source) else theme.PANEL_ALT
            port_outline = node.accent if (selected or is_connect_source) else theme.BORDER_LIGHT
            self.create_oval(x2 - r, cy - r, x2 + r, cy + r, fill=port_fill, outline=port_outline, width=1.8)
            if selected or is_connect_source:
                self.create_oval(x2 - 2.5, cy - 2.5, x2 + 2.5, cy + 2.5, fill="#04121F", outline="")


def _snap(value: float, step: float) -> float:
    return round(value / step) * step


def _point_segment_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)

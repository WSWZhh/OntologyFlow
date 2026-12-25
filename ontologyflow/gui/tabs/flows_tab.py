"""Business-flow tab: flowchart editor + pydantic-graph runner."""

from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from ontologyflow.core.model import FlowEdgeSpec, FlowNodeSpec, FlowSpec
from ontologyflow.core.permissions import (
    BFO_KIND,
    KINDS,
    default_operation,
    kind_label,
    operation_choices,
    operation_description,
)
from ontologyflow.flow.chain import FlowChainError
from ontologyflow.flow.runner import FlowRunResult
from ontologyflow.flow.templates import append_default_chain
from ontologyflow.gui import theme
from ontologyflow.gui.flowchart import CanvasEdge, CanvasNode, FlowchartCanvas
from ontologyflow.gui.tabs.ontology_tab import kind_color, short_kind
from ontologyflow.gui.widgets import ScrollableFrame, make_tree

FLOW_NODE_WIDTH = 190.0
FLOW_NODE_HEIGHT = 82.0


def _clear_children(widget: tk.Misc) -> None:
    for child in widget.winfo_children():
        child.destroy()


class FlowsTab(tk.Frame):
    def __init__(self, parent: tk.Misc, app: Any):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        self.workspace = app.workspace
        self.selected_flow_id: str | None = None
        self.selected_node_id: str | None = None
        self.selected_edge_id: str | None = None
        self.selected_palette_class_id: str | None = None

        self._syncing_palette = False
        self._syncing_combo = False
        self._flow_display_to_id: dict[str, str] = {}
        self._id_to_flow_display: dict[str, str] = {}
        self._run_token = 0
        self._running = False
        self._run_flow_id: str | None = None
        self._run_trace_count = 0
        self._event_queue: queue.Queue[tuple[Any, ...]] = queue.Queue()

        self._flow_name_var = tk.StringVar()
        self._run_input_var = tk.StringVar()
        self._run_status_var = tk.StringVar(value="就绪")
        self._canvas_title_var = tk.StringVar(value="流程画布")
        self._palette_count_var = tk.StringVar(value="")
        self._palette_hint_var = tk.StringVar(value="选择左侧工具后双击画布空白处，或双击工具添加到流程。")
        self._inspector_refs: dict[str, Any] = {}

        self._build_ui()
        self.refresh_all(initial=True)
        self._drain_after_id: str | None = self.after(40, self._drain_worker_events)

    def destroy(self) -> None:
        if self._drain_after_id is not None:
            try:
                self.after_cancel(self._drain_after_id)
            except Exception:
                pass
            self._drain_after_id = None
        super().destroy()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        toolbar = tk.Frame(self, bg=theme.BG)
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        toolbar.grid_columnconfigure(2, weight=1)

        title_box = tk.Frame(toolbar, bg=theme.BG)
        title_box.grid(row=0, column=0, sticky="w")
        tk.Label(title_box, text="业务流程", bg=theme.BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(side="left")
        tk.Label(
            title_box,
            text="拖拽连线绘制单链，pydantic-graph 动态编译执行",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))

        selector = tk.Frame(toolbar, bg=theme.BG)
        selector.grid(row=0, column=1, sticky="w", padx=(18, 0))
        tk.Label(selector, text="流程", bg=theme.BG, fg=theme.MUTED, font=theme.font(9)).pack(side="left", padx=(0, 6))
        self.flow_combo = ttk.Combobox(selector, state="readonly", width=30)
        self.flow_combo.pack(side="left")
        self.flow_combo.bind("<<ComboboxSelected>>", self._on_flow_combo)

        actions = tk.Frame(toolbar, bg=theme.BG)
        actions.grid(row=0, column=3, sticky="e")
        ttk.Button(actions, text="＋ 新建流程", style="Accent.TButton", command=self._new_flow).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="追加默认链路", command=self._append_default_chain).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="删除流程", style="Danger.TButton", command=self._delete_flow).pack(side="left")

        content = tk.Frame(self, bg=theme.BG)
        content.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=0, minsize=238)
        content.grid_columnconfigure(1, weight=1)
        content.grid_columnconfigure(2, weight=0, minsize=342)

        self._build_palette(content)
        self._build_center(content)
        self._build_inspector(content)

    def _build_palette(self, parent: tk.Misc) -> None:
        panel = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        panel.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        header = tk.Frame(panel, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 4))
        tk.Label(header, text="工具面板", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(header, textvariable=self._palette_count_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8)).pack(
            side="right", pady=(3, 0)
        )

        tk.Label(
            panel,
            text="仅自定义类可以作为流程工具；BFO 2020 内置类不参与执行。",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
            justify="left",
            wraplength=210,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        wrap, self.palette_tree = make_tree(
            panel,
            [("kind", "类型", 84, "w")],
            show="tree headings",
            height=12,
            tree_column=("工具类", 116, "w"),
        )
        wrap.grid(row=2, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))
        for kind, color in theme.KIND_COLORS.items():
            if kind != BFO_KIND:
                self.palette_tree.tag_configure(kind, foreground=color)
        self.palette_tree.bind("<<TreeviewSelect>>", self._on_palette_select)
        self.palette_tree.bind("<Double-1>", self._on_palette_double_click)

        actions = tk.Frame(panel, bg=theme.PANEL)
        actions.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 8))
        ttk.Button(actions, text="＋ 添加到流程", style="Accent.TButton", command=self._add_selected_palette).pack(fill="x")
        tk.Label(
            panel,
            textvariable=self._palette_hint_var,
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
            justify="left",
            wraplength=210,
            anchor="w",
        ).grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 10))

        tips = tk.Frame(panel, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        tips.grid(row=5, column=0, sticky="ew", padx=10, pady=(0, 10))
        tk.Label(tips, text="画布操作", bg=theme.PANEL_ALT, fg=theme.ACCENT, font=theme.font(9, "bold"), anchor="w").pack(
            fill="x", padx=10, pady=(8, 3)
        )
        tk.Label(
            tips,
            text="• 拖动节点右侧圆点到目标节点连线\n• 拖动节点调整位置\n• 拖空白平移，滚轮缩放\n• Delete 删除选中的节点或连线\n• 双击空白处按当前工具添加节点",
            bg=theme.PANEL_ALT,
            fg=theme.TEXT_SOFT,
            font=theme.font(8),
            justify="left",
            anchor="w",
            wraplength=198,
        ).pack(fill="x", padx=10, pady=(0, 9))

    def _build_center(self, parent: tk.Misc) -> None:
        center = tk.Frame(parent, bg=theme.BG)
        center.grid(row=0, column=1, sticky="nsew", padx=(0, 10))
        center.grid_rowconfigure(0, weight=5, minsize=260)
        center.grid_rowconfigure(1, weight=4, minsize=258)
        center.grid_columnconfigure(0, weight=1)

        canvas_card = tk.Frame(center, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        canvas_card.grid(row=0, column=0, sticky="nsew")
        canvas_card.grid_rowconfigure(1, weight=1)
        canvas_card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(canvas_card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 6))
        tk.Label(header, textvariable=self._canvas_title_var, bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(
            header,
            text="从节点右侧圆点拖出连线",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
        ).pack(side="left", padx=(8, 0))
        controls = tk.Frame(header, bg=theme.PANEL)
        controls.pack(side="right")
        ttk.Button(controls, text="适应", style="Tiny.TButton", command=lambda: self.canvas.fit_to_view()).pack(side="left", padx=2)
        ttk.Button(controls, text="−", style="Tiny.TButton", width=3, command=lambda: self.canvas.zoom_out()).pack(side="left", padx=2)
        ttk.Button(controls, text="1:1", style="Tiny.TButton", width=4, command=lambda: self.canvas.zoom_reset()).pack(side="left", padx=2)
        ttk.Button(controls, text="＋", style="Tiny.TButton", width=3, command=lambda: self.canvas.zoom_in()).pack(side="left", padx=2)

        canvas_wrap = tk.Frame(canvas_card, bg=theme.BG, bd=0, highlightthickness=0)
        canvas_wrap.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))
        canvas_wrap.grid_rowconfigure(0, weight=1)
        canvas_wrap.grid_columnconfigure(0, weight=1)
        self.canvas = FlowchartCanvas(
            canvas_wrap,
            connectable=True,
            on_select=self._on_canvas_select,
            on_node_moved=self._on_canvas_node_moved,
            on_connect=self._on_canvas_connect,
            on_delete=self._on_canvas_delete,
            on_blank_double_click=self._on_canvas_blank_double_click,
            on_node_double_click=self._on_canvas_node_double_click,
            empty_text="空流程：双击左侧工具，或点击「追加默认链路」",
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self._build_run_panel(center)

    def _build_run_panel(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        card.grid_rowconfigure(2, weight=1)
        card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(9, 4))
        tk.Label(header, text="运行与追踪", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(
            header,
            text="pydantic-graph · 异步步骤 · 智能体走 Pydantic AI",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
        ).pack(side="left", padx=(8, 0))
        self.run_status_label = tk.Label(header, textvariable=self._run_status_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9, "bold"))
        self.run_status_label.pack(side="right")

        input_row = tk.Frame(card, bg=theme.PANEL)
        input_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 7))
        input_row.grid_columnconfigure(1, weight=1)
        tk.Label(input_row, text="输入 JSON", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9)).grid(row=0, column=0, padx=(0, 7))
        self.run_input_entry = ttk.Entry(input_row, textvariable=self._run_input_var)
        self.run_input_entry.grid(row=0, column=1, sticky="ew")
        self.run_input_entry.bind("<Return>", lambda _e: self._on_run())
        ttk.Button(input_row, text="示例", style="Tiny.TButton", command=self._reset_run_input).grid(row=0, column=2, padx=(6, 6))
        self.run_button = ttk.Button(input_row, text="▶ 运行流程", style="Accent.TButton", command=self._on_run)
        self.run_button.grid(row=0, column=3)

        body = tk.Frame(card, bg=theme.PANEL)
        body.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=5)
        body.grid_columnconfigure(1, weight=4)

        trace_wrap, self.trace_tree = make_tree(
            body,
            [
                ("step", "#", 34, "center"),
                ("label", "节点", 86, "w"),
                ("tool", "工具.操作", 142, "w"),
                ("status", "状态", 52, "center"),
                ("ms", "耗时 ms", 64, "e"),
            ],
            show="headings",
            height=5,
        )
        trace_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.trace_tree.tag_configure("ok", foreground=theme.SUCCESS)
        self.trace_tree.tag_configure("fail", foreground=theme.DANGER)

        output_wrap = tk.Frame(body, bg=theme.PANEL)
        output_wrap.grid(row=0, column=1, sticky="nsew")
        output_wrap.grid_rowconfigure(0, weight=1)
        output_wrap.grid_columnconfigure(0, weight=1)
        self.run_output_text = theme.make_readonly_text(output_wrap, height=6, width=32, mono_font=True, wrap="word")
        self.run_output_text.configure(bg="#0B1526")
        self.run_output_text.grid(row=0, column=0, sticky="nsew")
        out_scroll = ttk.Scrollbar(output_wrap, orient="vertical", command=self.run_output_text.yview)
        out_scroll.grid(row=0, column=1, sticky="ns")
        self.run_output_text.configure(yscrollcommand=out_scroll.set)
        theme.set_text(self.run_output_text, "选择或绘制流程后点击「运行流程」。\n\n左侧显示 pydantic-graph 每一步的追踪记录，右侧显示最终累积上下文（JSON）。", readonly=True)

    def _build_inspector(self, parent: tk.Misc) -> None:
        panel = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        panel.grid(row=0, column=2, sticky="nsew")
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)
        header = tk.Frame(panel, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        tk.Label(header, text="流程检查器", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        self.inspector_mode_badge = tk.Label(header, text="流程设置", bg=theme.ACCENT_SOFT, fg="#BAE6FD", font=theme.font(8, "bold"), padx=8, pady=2)
        self.inspector_mode_badge.pack(side="right")
        self.inspector = ScrollableFrame(panel, bg=theme.PANEL)
        self.inspector.grid(row=1, column=0, sticky="nsew", padx=(4, 2), pady=(0, 6))

    # ------------------------------------------------------------------
    # Refresh / data loading
    # ------------------------------------------------------------------
    def refresh_all(self, *, initial: bool = False, select_flow_id: str | None = None, fit: bool = True) -> None:
        self._refresh_palette()
        target = select_flow_id if (select_flow_id and self.workspace.flow_by_id(select_flow_id)) else None
        if target is None and self.selected_flow_id and self.workspace.flow_by_id(self.selected_flow_id):
            target = self.selected_flow_id
        if target is None and self.workspace.snapshot.flows:
            target = self.workspace.snapshot.flows[0].id
        self._refresh_flow_combo(select_id=target)
        self._load_flow(target, fit=fit or initial)

    def refresh_after_ontology_change(self) -> None:
        """Called when classes changed in another tab: refresh palette + current flow."""
        self._refresh_palette()
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            if self.workspace.snapshot.flows:
                self.selected_flow_id = self.workspace.snapshot.flows[0].id
                self._refresh_flow_combo(select_id=self.selected_flow_id)
                self._load_flow(self.selected_flow_id, fit=False)
            else:
                self.selected_flow_id = None
                self._refresh_flow_combo()
                self._load_flow(None, fit=False)
            return
        # Drop selections referring to removed nodes/edges.
        if self.selected_node_id and not any(n.id == self.selected_node_id for n in flow.nodes):
            self.selected_node_id = None
        if self.selected_edge_id and not any(e.id == self.selected_edge_id for e in flow.edges):
            self.selected_edge_id = None
        self._refresh_flow_combo(select_id=flow.id)
        self._refresh_canvas_data(fit=False)
        if self.selected_node_id:
            self.canvas.select_node(self.selected_node_id, notify=False)
        elif self.selected_edge_id:
            self.canvas.select_edge(self.selected_edge_id, notify=False)
        else:
            self.canvas.clear_selection(notify=False)
        self._update_canvas_title()
        self._render_inspector()

    def _refresh_palette(self) -> None:
        tools = self.workspace.tool_classes()
        previous = self.selected_palette_class_id
        self._syncing_palette = True
        try:
            self.palette_tree.delete(*self.palette_tree.get_children())
            for cls in tools:
                self.palette_tree.insert("", "end", iid=cls.id, text=cls.name, values=(short_kind(cls),), tags=(cls.kind,))
            ids = {cls.id for cls in tools}
            if previous in ids:
                self.selected_palette_class_id = previous
            elif tools:
                self.selected_palette_class_id = tools[0].id
            else:
                self.selected_palette_class_id = None
            if self.selected_palette_class_id:
                self.palette_tree.selection_set(self.selected_palette_class_id)
                self.palette_tree.see(self.selected_palette_class_id)
        finally:
            self._syncing_palette = False
        self._palette_count_var.set(f"{len(tools)} 个工具")
        if self.selected_palette_class_id:
            cls = self.workspace.class_by_id(self.selected_palette_class_id)
            if cls:
                self._palette_hint_var.set(
                    f"当前工具：{cls.name}（{kind_label(cls.kind, cls.agent_role)}，默认操作 {default_operation(cls.kind) or '—'}）。双击画布空白处或点击上方按钮添加节点。"
                )
        else:
            self._palette_hint_var.set("暂无自定义工具类。请先在本体类页新建领域模型 / 仓储 / 服务 / 视图 / 智能体类。")

    def _flow_display(self, flow: FlowSpec) -> str:
        return f"{flow.name}  ·  {len(flow.nodes)} 节点"

    def _refresh_flow_combo(self, *, select_id: str | None = None) -> None:
        self._flow_display_to_id = {}
        self._id_to_flow_display = {}
        displays: list[str] = []
        for flow in self.workspace.snapshot.flows:
            display = self._flow_display(flow)
            suffix = 2
            unique_display = display
            while unique_display in self._flow_display_to_id:
                unique_display = f"{display} ({suffix})"
                suffix += 1
            self._flow_display_to_id[unique_display] = flow.id
            self._id_to_flow_display[flow.id] = unique_display
            displays.append(unique_display)
        self._syncing_combo = True
        try:
            self.flow_combo.configure(values=displays)
            if select_id and select_id in self._id_to_flow_display:
                self.flow_combo.set(self._id_to_flow_display[select_id])
            elif not displays:
                self.flow_combo.set("")
        finally:
            self._syncing_combo = False

    def _load_flow(self, flow_id: str | None, *, fit: bool = False) -> None:
        self.selected_flow_id = flow_id
        self.selected_node_id = None
        self.selected_edge_id = None
        self._refresh_flow_combo(select_id=flow_id)
        if flow_id is None or self.workspace.flow_by_id(flow_id) is None:
            self.selected_flow_id = None
            self.canvas.set_data([], [], fit=False)
            self.canvas.empty_text = "还没有流程：点击上方「＋ 新建流程」开始，或到「本体类」页恢复示例工作区。"
            self._update_canvas_title()
            self._run_input_var.set("{}")
            self.run_button.configure(state="disabled")
            self._clear_run_results()
            self._run_status_var.set("无流程")
            self._render_inspector()
            return
        flow = self.workspace.require_flow(flow_id)
        self.canvas.empty_text = "空流程：双击左侧工具，或点击「追加默认链路」"
        self._run_token += 1
        self._refresh_canvas_data(fit=fit, clear_selection=True)
        self._update_canvas_title()
        self._run_input_var.set(json.dumps(flow.sample_input, ensure_ascii=False))
        self.run_button.configure(state="normal")
        self._clear_run_results()
        self._set_run_status("就绪", "muted")
        self._render_inspector()
        self.inspector.scroll_to_top()

    def _update_canvas_title(self) -> None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            self._canvas_title_var.set("流程画布")
        else:
            self._canvas_title_var.set(f"画布 · {flow.name}（{len(flow.nodes)} 节点 / {len(flow.edges)} 连线）")

    def _flow_canvas_nodes(self, flow: FlowSpec) -> list[CanvasNode]:
        nodes: list[CanvasNode] = []
        for node in flow.nodes:
            cls = self.workspace.class_by_id(node.class_id)
            if cls is None:
                continue
            accent = kind_color(cls, self.workspace.snapshot.classes)
            nodes.append(
                CanvasNode(
                    id=node.id,
                    x=node.x,
                    y=node.y,
                    title=node.label,
                    subtitle=f"{cls.name}.{node.operation}",
                    badge=short_kind(cls),
                    accent=accent,
                    width=FLOW_NODE_WIDTH,
                    height=FLOW_NODE_HEIGHT,
                    payload=node.id,
                )
            )
        return nodes

    def _refresh_canvas_data(self, *, fit: bool = False, clear_selection: bool = False) -> None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            self.canvas.set_data([], [], fit=False)
            return
        nodes = self._flow_canvas_nodes(flow)
        edges = [CanvasEdge(id=edge.id, source=edge.source, target=edge.target, label=edge.label) for edge in flow.edges]
        if clear_selection:
            self.selected_node_id = None
            self.selected_edge_id = None
        self.canvas.set_data(nodes, edges, fit=fit)
        if not clear_selection:
            if self.selected_node_id and any(n.id == self.selected_node_id for n in nodes):
                self.canvas.selected_kind = "node"
                self.canvas.selected_id = self.selected_node_id
            elif self.selected_edge_id and any(e.id == self.selected_edge_id for e in edges):
                self.canvas.selected_kind = "edge"
                self.canvas.selected_id = self.selected_edge_id
            else:
                self.canvas.selected_kind = None
                self.canvas.selected_id = None
            self.canvas.redraw()
        self._update_canvas_title()

    # ------------------------------------------------------------------
    # Flow combo / toolbar commands
    # ------------------------------------------------------------------
    def _on_flow_combo(self, _event: Any = None) -> None:
        if self._syncing_combo:
            return
        flow_id = self._flow_display_to_id.get(self.flow_combo.get())
        if flow_id and flow_id != self.selected_flow_id:
            self._load_flow(flow_id, fit=True)
            self.app.set_status(f"已切换到流程「{self.workspace.require_flow(flow_id).name}」。")
        elif flow_id is None and self.selected_flow_id is not None:
            self._refresh_flow_combo(select_id=self.selected_flow_id)

    def _on_palette_select(self, _event: Any = None) -> None:
        if self._syncing_palette:
            return
        selection = self.palette_tree.selection()
        if not selection:
            return
        self.selected_palette_class_id = selection[0]
        cls = self.workspace.class_by_id(self.selected_palette_class_id)
        if cls:
            self._palette_hint_var.set(
                f"当前工具：{cls.name}（{kind_label(cls.kind, cls.agent_role)}，默认操作 {default_operation(cls.kind) or '—'}）。双击画布空白处或点击上方按钮添加节点。"
            )

    def _on_palette_double_click(self, event: Any) -> None:
        row = self.palette_tree.identify_row(event.y)
        if row:
            self.selected_palette_class_id = row
            self._add_tool_to_flow(row)

    def _add_selected_palette(self) -> None:
        if not self.selected_palette_class_id:
            messagebox.showinfo("添加工具", "请先在工具面板中选择一个自定义工具类。", parent=self)
            return
        self._add_tool_to_flow(self.selected_palette_class_id)

    def _ensure_flow(self) -> FlowSpec | None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is not None:
            return flow
        flow = self.workspace.add_flow("新流程")
        self.selected_flow_id = flow.id
        self._refresh_flow_combo(select_id=flow.id)
        self._refresh_canvas_data(fit=False, clear_selection=True)
        self._update_canvas_title()
        self._run_input_var.set(json.dumps(flow.sample_input, ensure_ascii=False))
        self.run_button.configure(state="normal")
        return flow

    def _add_tool_to_flow(self, class_id: str) -> None:
        cls = self.workspace.class_by_id(class_id)
        if cls is None or cls.is_bfo:
            return
        flow = self._ensure_flow()
        if flow is None:
            return
        # Place new node after the current chain tail, or at the start position.
        if flow.nodes:
            outgoing = {edge.source for edge in flow.edges}
            tails = [node for node in flow.nodes if node.id not in outgoing]
            anchor = tails[-1] if tails else flow.nodes[-1]
            x = max(node.x for node in flow.nodes) + 252.0
            if tails:
                x = anchor.x + 252.0
            y = anchor.y
        else:
            x, y = 50.0, 230.0
        try:
            node = self.workspace.add_flow_node(flow.id, class_id, x, y)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法添加节点", str(exc), parent=self)
            return
        self.selected_node_id = node.id
        self.selected_edge_id = None
        flow = self.workspace.require_flow(flow.id)
        self._refresh_flow_combo(select_id=flow.id)
        self._refresh_canvas_data(fit=False)
        self.canvas.select_node(node.id, notify=False)
        self._render_inspector()
        self.app.notify_change("flows")
        self.app.set_status(f"已添加节点「{node.label}」：拖动节点右侧圆点连接到下一个节点。")

    def _on_canvas_blank_double_click(self, wx: float, wy: float) -> None:
        class_id = self.selected_palette_class_id
        if not class_id or self.workspace.class_by_id(class_id) is None:
            self.app.set_status("请先在左侧工具面板选择一个工具类，再双击画布空白处添加节点。", kind="warning")
            try:
                self.bell()
            except Exception:
                pass
            return
        flow = self._ensure_flow()
        if flow is None:
            return
        x = round(wx / 5.0) * 5.0 - FLOW_NODE_WIDTH / 2.0
        y = round(wy / 5.0) * 5.0 - FLOW_NODE_HEIGHT / 2.0
        try:
            node = self.workspace.add_flow_node(flow.id, class_id, x, y)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法添加节点", str(exc), parent=self)
            return
        self.selected_node_id = node.id
        self.selected_edge_id = None
        flow = self.workspace.require_flow(flow.id)
        self._refresh_flow_combo(select_id=flow.id)
        self._refresh_canvas_data(fit=False)
        self.canvas.select_node(node.id, notify=False)
        self._render_inspector()
        self.app.notify_change("flows")
        self.app.set_status(f"已在画布中创建节点「{node.label}」。")

    def _new_flow(self) -> None:
        try:
            flow = self.workspace.add_flow("新流程")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法新建流程", str(exc), parent=self)
            return
        self.selected_flow_id = flow.id
        self._refresh_flow_combo(select_id=flow.id)
        self._load_flow(flow.id, fit=False)
        self.app.notify_change("flows")
        self.app.set_status(f"已新建流程「{flow.name}」，可在右侧「流程设置」中重命名并编辑示例输入。")
        self.after_idle(self._focus_flow_name_entry)

    def _delete_flow(self) -> None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            messagebox.showinfo("删除流程", "当前没有可删除的流程。", parent=self)
            return
        if not messagebox.askyesno(
            "删除流程",
            f"确定删除流程「{flow.name}」吗？\n流程中的 {len(flow.nodes)} 个节点和 {len(flow.edges)} 条连线将一并移除（不会删除本体类与实例）。",
            parent=self,
        ):
            return
        flows_before = list(self.workspace.snapshot.flows)
        index = next((i for i, item in enumerate(flows_before) if item.id == flow.id), 0)
        self.workspace.delete_flow(flow.id)
        remaining = self.workspace.snapshot.flows
        next_flow = remaining[min(index, len(remaining) - 1)] if remaining else None
        self.selected_flow_id = next_flow.id if next_flow else None
        self._refresh_flow_combo(select_id=self.selected_flow_id)
        self._load_flow(self.selected_flow_id, fit=False)
        self.app.notify_change("flows")
        self.app.set_status(f"已删除流程「{flow.name}」。")

    def _append_default_chain(self) -> None:
        if self.workspace.flow_by_id(self.selected_flow_id) is None:
            # Create a flow automatically so the button also works from the empty state.
            flow = self.workspace.add_flow("新流程")
            self.selected_flow_id = flow.id
            self._refresh_flow_combo(select_id=flow.id)
            self._load_flow(flow.id, fit=False)
        flow = self.workspace.require_flow(self.selected_flow_id or "")
        if flow.nodes:
            if not messagebox.askyesno(
                "追加默认链路",
                f"流程「{flow.name}」已有 {len(flow.nodes)} 个节点。\n将在现有链尾继续追加默认工具链（仓储 → 定价服务 → 执行智能体 → 员工视图 → 老板看板）。\n\n确定继续吗？",
                parent=self,
            ):
                return
        try:
            new_ids = append_default_chain(self.workspace, flow.id)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法追加链路", str(exc), parent=self)
            return
        self.selected_node_id = None
        self.selected_edge_id = None
        flow = self.workspace.require_flow(flow.id)
        self._refresh_flow_combo(select_id=flow.id)
        self._refresh_canvas_data(fit=True, clear_selection=True)
        self._render_inspector()
        self.app.notify_change("flows")
        self.app.set_status(f"已追加 {len(new_ids)} 个默认工具节点并自动串联为单链。")

    # ------------------------------------------------------------------
    # Canvas callbacks
    # ------------------------------------------------------------------
    def _on_canvas_select(self, kind: str | None, item_id: str | None) -> None:
        if kind == "node" and item_id:
            self.selected_node_id = item_id
            self.selected_edge_id = None
        elif kind == "edge" and item_id:
            self.selected_edge_id = item_id
            self.selected_node_id = None
        else:
            self.selected_node_id = None
            self.selected_edge_id = None
        self._render_inspector()

    def _on_canvas_node_moved(self, node_id: str, x: float, y: float, final: bool) -> None:
        if not final or not self.selected_flow_id:
            return
        try:
            self.workspace.update_flow_node(self.selected_flow_id, node_id, x=x, y=y)
            self.app.set_status(f"已移动流程节点到 ({x:.0f}, {y:.0f})，位置已自动保存。")
        except Exception as exc:  # noqa: BLE001
            self.app.set_status(f"保存节点位置失败：{exc}", kind="error")

    def _on_canvas_connect(self, source_id: str, target_id: str) -> None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            return
        try:
            edge = self.workspace.add_flow_edge(flow.id, source_id, target_id)
        except Exception as exc:  # noqa: BLE001
            messagebox.showwarning("无法创建连线", str(exc), parent=self)
            self.app.set_status(f"连线未创建：{exc}", kind="warning")
            return
        self.selected_edge_id = edge.id
        self.selected_node_id = None
        flow = self.workspace.require_flow(flow.id)
        self._refresh_canvas_data(fit=False)
        self.canvas.select_edge(edge.id, notify=False)
        self._render_inspector()
        self.app.notify_change("flows")
        self.app.set_status("已创建连线：流程保持单链结构，可运行 pydantic-graph。")

    def _on_canvas_delete(self, kind: str, item_id: str) -> None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            return
        if kind == "node":
            node = next((n for n in flow.nodes if n.id == item_id), None)
            if node is None:
                return
            linked = sum(1 for e in flow.edges if e.source == item_id or e.target == item_id)
            if not messagebox.askyesno(
                "删除节点",
                f"确定删除节点「{node.label}」（{node.operation}）吗？\n与之相连的 {linked} 条连线会一并删除。",
                parent=self,
            ):
                self.canvas.select_node(item_id, notify=False)
                return
            try:
                self.workspace.remove_flow_node(flow.id, item_id)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("删除节点失败", str(exc), parent=self)
                return
            label = node.label
        else:
            edge = next((e for e in flow.edges if e.id == item_id), None)
            if edge is None:
                return
            try:
                self.workspace.remove_flow_edge(flow.id, item_id)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("删除连线失败", str(exc), parent=self)
                return
            label = "连线"
        self.selected_node_id = None
        self.selected_edge_id = None
        flow = self.workspace.require_flow(flow.id)
        self._refresh_flow_combo(select_id=flow.id)
        self._refresh_canvas_data(fit=False, clear_selection=True)
        self.canvas.clear_selection(notify=False)
        self._render_inspector()
        self.app.notify_change("flows")
        self.app.set_status(f"已删除{ '节点' if kind == 'node' else '连线' }「{label}」。")

    def _on_canvas_node_double_click(self, node_id: str) -> None:
        self.canvas.focus_node(node_id, target_scale=1.05, notify_select=False)
        self.selected_node_id = node_id
        self.selected_edge_id = None
        self.canvas.select_node(node_id, notify=False)
        self._render_inspector()

    # ------------------------------------------------------------------
    # Inspector rendering
    # ------------------------------------------------------------------
    def _set_inspector_badge(self, text: str, color: str) -> None:
        self.inspector_mode_badge.configure(text=text, bg=theme.blend(color, theme.PANEL, 0.22), fg=color)

    def _render_inspector(self) -> None:
        self._inspector_refs = {}
        inner = self.inspector.inner
        _clear_children(inner)
        root = tk.Frame(inner, bg=theme.PANEL)
        root.pack(fill="both", expand=True, padx=14, pady=(2, 14))
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            self._set_inspector_badge("未选择流程", theme.MUTED)
            self._render_no_flow(root)
            return
        if self.selected_node_id:
            node = next((n for n in flow.nodes if n.id == self.selected_node_id), None)
            if node is not None:
                self._set_inspector_badge("节点配置", theme.ACCENT)
                self._render_node_inspector(root, flow, node)
                return
            self.selected_node_id = None
        if self.selected_edge_id:
            edge = next((e for e in flow.edges if e.id == self.selected_edge_id), None)
            if edge is not None:
                self._set_inspector_badge("连线配置", theme.INDIGO)
                self._render_edge_inspector(root, flow, edge)
                return
            self.selected_edge_id = None
        self._set_inspector_badge("流程设置", "#34D399")
        self._render_flow_inspector(root, flow)

    def _render_no_flow(self, root: tk.Misc) -> None:
        tk.Label(root, text="还没有流程", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold"), anchor="w").pack(fill="x")
        tk.Label(
            root,
            text="点击顶部「＋ 新建流程」创建一个空流程，然后从左侧工具栏添加节点，或使用「追加默认链路」一键生成示例流程。\n\n如果当前工作区被清空，也可以在本体类页点击「恢复示例」重新载入完整示例。",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(9),
            justify="left",
            wraplength=300,
            anchor="w",
        ).pack(fill="x", pady=(8, 12))

    def _field_label(self, parent: tk.Misc, text: str) -> tk.Label:
        return tk.Label(parent, text=text, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w")

    def _render_flow_inspector(self, root: tk.Misc, flow: FlowSpec) -> None:
        tk.Label(root, text="流程信息", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold"), anchor="w").pack(fill="x")
        tk.Label(root, text=f"ID：{flow.id}", bg=theme.PANEL, fg=theme.MUTED, font=theme.mono(8), anchor="w").pack(fill="x", pady=(2, 10))

        self._field_label(root, "流程名称").pack(fill="x", pady=(0, 3))
        name_var = tk.StringVar(value=flow.name)
        self._flow_name_var = name_var
        self._inspector_refs["flow_name_entry"] = ttk.Entry(root, textvariable=name_var)
        self._inspector_refs["flow_name_entry"].pack(fill="x")

        self._field_label(root, "流程说明").pack(fill="x", pady=(10, 3))
        desc_text = theme.text_widget(root, height=4, width=24, wrap="word")
        desc_text.insert("1.0", flow.description)
        desc_text.pack(fill="x")

        self._field_label(root, "示例输入（JSON 对象，运行时作为初始上下文）").pack(fill="x", pady=(10, 3))
        sample_text = theme.text_widget(root, height=4, width=24, wrap="word", mono_font=True)
        sample_text.insert("1.0", json.dumps(flow.sample_input, ensure_ascii=False, indent=2))
        sample_text.pack(fill="x")
        tk.Label(
            root,
            text="运行面板中的「输入 JSON」留空时使用这里的示例输入；节点参数可覆盖同名键。",
            bg=theme.PANEL,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
            justify="left",
            wraplength=300,
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        def apply_flow_meta() -> None:
            try:
                raw_sample = sample_text.get("1.0", "end").strip()
                sample_input = self._parse_json_object(raw_sample, "示例输入")
                updated = self.workspace.update_flow_meta(
                    flow.id,
                    name=name_var.get().strip(),
                    description=desc_text.get("1.0", "end").strip(),
                    sample_input=sample_input,
                )
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("无法保存流程信息", str(exc), parent=self)
                self.app.set_status(f"保存流程信息失败：{exc}", kind="error")
                return
            self._refresh_flow_combo(select_id=updated.id)
            self._update_canvas_title()
            self._run_input_var.set(json.dumps(updated.sample_input, ensure_ascii=False))
            self.canvas.set_data(self._flow_canvas_nodes(updated), [CanvasEdge(e.id, e.source, e.target, e.label) for e in updated.edges], fit=False)
            self._render_inspector()
            self.app.notify_change("flows")
            self.app.set_status(f"已保存流程「{updated.name}」的信息与示例输入。")

        action_row = tk.Frame(root, bg=theme.PANEL)
        action_row.pack(fill="x", pady=(14, 6))
        ttk.Button(action_row, text="应用流程信息", style="Accent.TButton", command=apply_flow_meta).pack(side="left", padx=(0, 6))
        ttk.Button(action_row, text="删除流程", style="Danger.TButton", command=self._delete_flow).pack(side="right")

        tk.Frame(root, bg=theme.BORDER, height=1).pack(fill="x", pady=(10, 10))

        valid, message = self.app.flow_runner.validate_flow(flow)
        if valid:
            status_bg, status_fg, title = theme.SUCCESS_BG, theme.SUCCESS, "✓ pydantic-graph 单链校验通过"
            detail = (
                f"执行顺序：{' → '.join(node.label for node in self._ordered_labels(flow))}\n"
                "流程会被动态编译为 GraphBuilder 步骤；智能体节点通过 Pydantic AI 执行。"
            ) if flow.nodes else "空流程：添加至少一个工具节点并连成单链后即可运行。"
            if not flow.nodes:
                status_bg, status_fg, title = theme.WARNING_BG, theme.WARNING, "○ 空流程（尚未添加节点）"
        else:
            status_bg, status_fg, title = theme.DANGER_BG, theme.DANGER, "✗ 流程结构未通过校验"
            detail = f"{message}\n\n运行前请确保：每个节点最多 1 个前驱 / 后继，且所有节点连成一条单链、无环。"
        box = tk.Frame(root, bg=status_bg, highlightbackground=status_fg, highlightthickness=1)
        box.pack(fill="x")
        tk.Label(box, text=title, bg=status_bg, fg=status_fg, font=theme.font(9, "bold"), anchor="w", justify="left", wraplength=300).pack(
            fill="x", padx=10, pady=(8, 3)
        )
        tk.Label(box, text=detail, bg=status_bg, fg=theme.TEXT_SOFT, font=theme.font(8), anchor="w", justify="left", wraplength=300).pack(
            fill="x", padx=10, pady=(0, 9)
        )

        meta = tk.Frame(root, bg=theme.PANEL)
        meta.pack(fill="x", pady=(10, 0))
        for index, (label, value) in enumerate((("节点", str(len(flow.nodes))), ("连线", str(len(flow.edges))), ("示例输入键", str(len(flow.sample_input))))):
            cell = tk.Frame(meta, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
            cell.pack(side="left", fill="x", expand=True, padx=(0, 6) if index < 2 else 0)
            tk.Label(cell, text=value, bg=theme.PANEL_ALT, fg=theme.TEXT, font=theme.font(13, "bold")).pack(pady=(7, 0))
            tk.Label(cell, text=label, bg=theme.PANEL_ALT, fg=theme.MUTED, font=theme.font(8)).pack(pady=(0, 7))

    def _ordered_labels(self, flow: FlowSpec) -> list[FlowNodeSpec]:
        try:
            steps = self.app.flow_runner.build_steps(flow)
        except FlowChainError:
            return list(flow.nodes)
        by_id = {node.id: node for node in flow.nodes}
        return [by_id[step["id"]] for step in steps if step["id"] in by_id]

    def _render_node_inspector(self, root: tk.Misc, flow: FlowSpec, node: FlowNodeSpec) -> None:
        cls = self.workspace.class_by_id(node.class_id)
        if cls is None:
            tk.Label(root, text="节点引用的类已不存在，请删除该节点后重新添加。", bg=theme.PANEL, fg=theme.DANGER, wraplength=300, justify="left").pack(fill="x")
            return
        tk.Label(root, text="节点配置", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold"), anchor="w").pack(fill="x")
        tk.Label(root, text=f"ID：{node.id}", bg=theme.PANEL, fg=theme.MUTED, font=theme.mono(8), anchor="w").pack(fill="x", pady=(2, 10))

        accent = kind_color(cls, self.workspace.snapshot.classes)
        info = tk.Frame(root, bg=theme.blend(accent, theme.PANEL, 0.13), highlightbackground=theme.blend(accent, theme.PANEL, 0.45), highlightthickness=1)
        info.pack(fill="x", pady=(0, 10))
        tk.Label(info, text=f"{cls.name}", bg=info.cget("bg"), fg=accent, font=theme.font(10, "bold"), anchor="w").pack(fill="x", padx=10, pady=(7, 1))
        tk.Label(
            info,
            text=f"{kind_label(cls.kind, cls.agent_role)} · PyEcore EClass {self.workspace.runtime.python_name_for(cls.id)}",
            bg=info.cget("bg"),
            fg=theme.TEXT_SOFT,
            font=theme.font(8),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 8))

        # Class selector
        tools = [c for c in self.workspace.snapshot.classes if c.is_tool]
        class_display_to_id: dict[str, str] = {}
        id_to_class_display: dict[str, str] = {}
        for candidate in tools:
            display = f"{short_kind(candidate)} · {candidate.name}"
            suffix = 2
            unique_display = display
            while unique_display in class_display_to_id:
                unique_display = f"{display} ({suffix})"
                suffix += 1
            class_display_to_id[unique_display] = candidate.id
            id_to_class_display[candidate.id] = unique_display
        class_var = tk.StringVar(value=id_to_class_display.get(cls.id, ""))

        self._field_label(root, "工具类（可更换，操作会自动适配）").pack(fill="x", pady=(0, 3))
        class_combo = ttk.Combobox(root, textvariable=class_var, values=list(class_display_to_id), state="readonly")
        class_combo.pack(fill="x")

        # Operation selector
        op_display_to_key: dict[str, str] = {}
        op_key_to_display: dict[str, str] = {}
        for key, label in operation_choices(cls.kind):
            op_display_to_key[label] = key
            op_key_to_display[key] = label
        op_var = tk.StringVar(value=op_key_to_display.get(node.operation, next(iter(op_key_to_display.values()), "")))
        self._field_label(root, "操作").pack(fill="x", pady=(10, 3))
        op_combo = ttk.Combobox(root, textvariable=op_var, values=list(op_display_to_key), state="readonly")
        op_combo.pack(fill="x")
        op_hint_var = tk.StringVar(value=operation_description(cls.kind, node.operation))
        tk.Label(root, textvariable=op_hint_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8), anchor="w", justify="left", wraplength=300).pack(
            fill="x", pady=(4, 0)
        )
        op_state: dict[str, Any] = {"display_to_key": op_display_to_key, "key_to_display": op_key_to_display}

        def on_class_changed(_event: Any = None) -> None:
            new_class_id = class_display_to_id.get(class_var.get())
            new_cls = self.workspace.class_by_id(new_class_id) if new_class_id else None
            if new_cls is None:
                return
            new_display_to_key: dict[str, str] = {}
            new_key_to_display: dict[str, str] = {}
            for key, label in operation_choices(new_cls.kind):
                new_display_to_key[label] = key
                new_key_to_display[key] = label
            op_combo.configure(values=list(new_display_to_key))
            current_key = op_state["display_to_key"].get(op_var.get())
            if current_key not in new_key_to_display:
                current_key = default_operation(new_cls.kind)
            op_var.set(new_key_to_display.get(current_key, ""))
            op_hint_var.set(operation_description(new_cls.kind, current_key))
            op_state["display_to_key"] = new_display_to_key
            op_state["key_to_display"] = new_key_to_display

        def on_op_changed(_event: Any = None) -> None:
            new_class_id = class_display_to_id.get(class_var.get())
            new_cls = self.workspace.class_by_id(new_class_id) if new_class_id else None
            if new_cls is None:
                return
            current_key = op_state["display_to_key"].get(op_var.get(), "")
            op_hint_var.set(operation_description(new_cls.kind, current_key))

        class_combo.bind("<<ComboboxSelected>>", on_class_changed)
        op_combo.bind("<<ComboboxSelected>>", on_op_changed)

        self._field_label(root, "节点名称").pack(fill="x", pady=(10, 3))
        label_var = tk.StringVar(value=node.label)
        ttk.Entry(root, textvariable=label_var).pack(fill="x")

        self._field_label(root, "节点描述").pack(fill="x", pady=(10, 3))
        desc_text = theme.text_widget(root, height=3, width=24, wrap="word")
        desc_text.insert("1.0", node.description)
        desc_text.pack(fill="x")

        self._field_label(root, "节点参数（JSON 对象，覆盖上下文同名键）").pack(fill="x", pady=(10, 3))
        params_text = theme.text_widget(root, height=4, width=24, wrap="word", mono_font=True)
        params_text.insert("1.0", json.dumps(node.params, ensure_ascii=False, indent=2) if node.params else "{}")
        params_text.pack(fill="x")
        tk.Label(
            root,
            text="留空或 {} 表示不覆盖；例如 {\"price\": 700, \"quantity\": 5}。",
            bg=theme.PANEL,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
            justify="left",
            wraplength=300,
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        def apply_node() -> None:
            try:
                new_class_id = class_display_to_id.get(class_var.get(), cls.id)
                new_op = op_state["display_to_key"].get(op_var.get(), default_operation(cls.kind))
                params = self._parse_json_object(params_text.get("1.0", "end").strip(), "节点参数")
                updated = self.workspace.update_flow_node(
                    flow.id,
                    node.id,
                    class_id=new_class_id,
                    operation=new_op,
                    label=label_var.get().strip(),
                    description=desc_text.get("1.0", "end").strip(),
                    params=params,
                )
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("无法保存节点", str(exc), parent=self)
                self.app.set_status(f"保存节点失败：{exc}", kind="error")
                return
            self.selected_node_id = updated.id
            self.selected_edge_id = None
            flow_now = self.workspace.require_flow(flow.id)
            self._refresh_canvas_data(fit=False)
            self.canvas.select_node(updated.id, notify=False)
            self._render_inspector()
            self.app.notify_change("flows")
            self.app.set_status(f"已保存节点「{updated.label}」。")

        def delete_node() -> None:
            self._delete_node_with_confirm(flow, node)

        action_row = tk.Frame(root, bg=theme.PANEL)
        action_row.pack(fill="x", pady=(14, 4))
        ttk.Button(action_row, text="应用修改", style="Accent.TButton", command=apply_node).pack(side="left", padx=(0, 6))
        ttk.Button(action_row, text="删除节点", style="Danger.TButton", command=delete_node).pack(side="right")

    def _delete_node_with_confirm(self, flow: FlowSpec, node: FlowNodeSpec) -> None:
        linked = sum(1 for e in flow.edges if e.source == node.id or e.target == node.id)
        if not messagebox.askyesno(
            "删除节点",
            f"确定删除节点「{node.label}」（{node.operation}）吗？\n与之相连的 {linked} 条连线会一并删除。",
            parent=self,
        ):
            self.canvas.select_node(node.id, notify=False)
            self._render_inspector()
            return
        try:
            self.workspace.remove_flow_node(flow.id, node.id)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("删除节点失败", str(exc), parent=self)
            return
        self.selected_node_id = None
        self.selected_edge_id = None
        flow_now = self.workspace.require_flow(flow.id)
        self._refresh_flow_combo(select_id=flow_now.id)
        self._refresh_canvas_data(fit=False, clear_selection=True)
        self.canvas.clear_selection(notify=False)
        self._render_inspector()
        self.app.notify_change("flows")
        self.app.set_status(f"已删除节点「{node.label}」。")

    def _render_edge_inspector(self, root: tk.Misc, flow: FlowSpec, edge: FlowEdgeSpec) -> None:
        source = next((n for n in flow.nodes if n.id == edge.source), None)
        target = next((n for n in flow.nodes if n.id == edge.target), None)
        tk.Label(root, text="连线配置", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold"), anchor="w").pack(fill="x")
        tk.Label(root, text=f"ID：{edge.id}", bg=theme.PANEL, fg=theme.MUTED, font=theme.mono(8), anchor="w").pack(fill="x", pady=(2, 10))
        box = tk.Frame(root, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        box.pack(fill="x", pady=(0, 10))
        tk.Label(box, text="连线方向", bg=theme.PANEL_ALT, fg=theme.MUTED, font=theme.font(8), anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(
            box,
            text=f"{source.label if source else edge.source}  →  {target.label if target else edge.target}",
            bg=theme.PANEL_ALT,
            fg=theme.TEXT,
            font=theme.font(10, "bold"),
            anchor="w",
            justify="left",
            wraplength=290,
        ).pack(fill="x", padx=10, pady=(0, 9))

        self._field_label(root, "连线标签（可选）").pack(fill="x", pady=(0, 3))
        label_var = tk.StringVar(value=edge.label)
        ttk.Entry(root, textvariable=label_var).pack(fill="x")
        tk.Label(
            root,
            text="标签会绘制在连线中点，也会随流程一起导出到生成代码。",
            bg=theme.PANEL,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
            justify="left",
            wraplength=300,
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        def apply_edge() -> None:
            try:
                updated = self.workspace.update_flow_edge_label(flow.id, edge.id, label_var.get())
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("无法保存连线", str(exc), parent=self)
                return
            self.selected_edge_id = updated.id
            self.selected_node_id = None
            self._refresh_canvas_data(fit=False)
            self.canvas.select_edge(updated.id, notify=False)
            self._render_inspector()
            self.app.notify_change("flows")
            self.app.set_status("已保存连线标签。")

        def delete_edge() -> None:
            try:
                self.workspace.remove_flow_edge(flow.id, edge.id)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("删除连线失败", str(exc), parent=self)
                return
            self.selected_edge_id = None
            self.selected_node_id = None
            flow_now = self.workspace.require_flow(flow.id)
            self._refresh_flow_combo(select_id=flow_now.id)
            self._refresh_canvas_data(fit=False, clear_selection=True)
            self.canvas.clear_selection(notify=False)
            self._render_inspector()
            self.app.notify_change("flows")
            self.app.set_status("已删除连线。")

        action_row = tk.Frame(root, bg=theme.PANEL)
        action_row.pack(fill="x", pady=(14, 4))
        ttk.Button(action_row, text="保存标签", style="Accent.TButton", command=apply_edge).pack(side="left", padx=(0, 6))
        ttk.Button(action_row, text="删除连线", style="Danger.TButton", command=delete_edge).pack(side="right")

    def _focus_flow_name_entry(self) -> None:
        entry = self._inspector_refs.get("flow_name_entry")
        if entry is not None and entry.winfo_exists():
            try:
                entry.focus_set()
                entry.selection_range(0, "end")
            except Exception:
                pass

    # ------------------------------------------------------------------
    # JSON / run panel helpers
    # ------------------------------------------------------------------
    def _parse_json_object(self, text: str, label: str) -> dict[str, Any]:
        if not text.strip():
            return {}
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{label} 不是合法 JSON：第 {exc.lineno} 行第 {exc.colno} 列，{exc.msg}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"{label} 必须是 JSON 对象（形如 {{...}}），当前是 {type(value).__name__}。")
        return value

    def _reset_run_input(self) -> None:
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            return
        self._run_input_var.set(json.dumps(flow.sample_input, ensure_ascii=False))
        self.app.set_status("已恢复流程示例输入。")

    def _set_run_status(self, text: str, kind: str = "muted") -> None:
        self._run_status_var.set(text)
        color = {"success": theme.SUCCESS, "error": theme.DANGER, "warning": theme.WARNING, "info": theme.ACCENT}.get(kind, theme.MUTED)
        self.run_status_label.configure(fg=color)

    def _clear_run_results(self) -> None:
        self.trace_tree.delete(*self.trace_tree.get_children())
        self._run_trace_count = 0
        theme.set_text(
            self.run_output_text,
            "选择或绘制流程后点击「运行流程」。\n\n左侧显示 pydantic-graph 每一步的追踪记录，右侧显示最终累积上下文（JSON）。",
            readonly=True,
        )

    def _append_trace_row(self, event: dict[str, Any]) -> None:
        self._run_trace_count += 1
        iid = f"trace_{self._run_trace_count}"
        status_text = "✓ 成功" if event.get("ok") else "✗ 失败"
        self.trace_tree.insert(
            "",
            "end",
            iid=iid,
            values=(
                event.get("index", self._run_trace_count),
                event.get("label", ""),
                f"{event.get('class_name', '')}.{event.get('operation', '')}",
                status_text,
                f"{float(event.get('duration_ms', 0.0)):.2f}",
            ),
            tags=("ok" if event.get("ok") else "fail",),
        )
        self.trace_tree.see(iid)

    def _populate_trace(self, trace: list[dict[str, Any]]) -> None:
        self.trace_tree.delete(*self.trace_tree.get_children())
        self._run_trace_count = 0
        for event in trace:
            self._append_trace_row(event)

    def _write_output(self, text: str) -> None:
        theme.set_text(self.run_output_text, text, readonly=True)

    def _on_run(self) -> None:
        if self._running:
            return
        flow = self.workspace.flow_by_id(self.selected_flow_id)
        if flow is None:
            messagebox.showinfo("运行流程", "请先选择或新建一个流程。", parent=self)
            return
        try:
            payload = self._parse_json_object(self._run_input_var.get(), "输入 JSON")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("输入 JSON 无效", str(exc), parent=self)
            self.app.set_status(f"输入 JSON 无效：{exc}", kind="error")
            return
        self._run_token += 1
        token = self._run_token
        flow_id = flow.id
        self._running = True
        self._run_flow_id = flow_id
        self.run_button.configure(state="disabled", text="运行中…")
        self._set_run_status("运行中…", "warning")
        self.trace_tree.delete(*self.trace_tree.get_children())
        self._run_trace_count = 0
        self._write_output("正在通过 pydantic-graph 执行步骤，请稍候…")
        current_flow = self.workspace.require_flow(flow_id)
        self.canvas.set_data(
            self._flow_canvas_nodes(current_flow),
            [CanvasEdge(e.id, e.source, e.target, e.label) for e in current_flow.edges],
            fit=False,
        )
        self.canvas.clear_statuses()
        self.app.set_status(f"正在运行流程「{flow.name}」…")

        def progress(event: dict[str, Any]) -> None:
            # Called from the background worker thread: never touch Tk here.
            self._event_queue.put(("progress", token, flow_id, event))

        def worker() -> None:
            try:
                result = self.app.flow_runner.run_sync(flow_id, payload, progress=progress)
            except Exception as exc:  # noqa: BLE001
                self._event_queue.put(("crashed", token, flow_id, f"流程执行异常：{exc}"))
                return
            self._event_queue.put(("complete", token, flow_id, result))

        threading.Thread(target=worker, name=f"flow-{flow_id}", daemon=True).start()

    def _drain_worker_events(self) -> None:
        try:
            while True:
                message = self._event_queue.get_nowait()
                kind = message[0]
                if kind == "progress":
                    _, token, flow_id, event = message
                    if event.get("event") == "step_start":
                        step = event["step"]
                        self._on_progress_start(token, flow_id, step["id"])
                    elif event.get("event") == "step_end":
                        self._on_progress_end(token, flow_id, event["step"])
                elif kind == "crashed":
                    _, token, flow_id, error = message
                    self._on_run_crashed(token, flow_id, error)
                elif kind == "complete":
                    _, token, flow_id, result = message
                    self._on_run_complete(token, flow_id, result)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self._drain_after_id = self.after(40, self._drain_worker_events)

    def _on_progress_start(self, token: int, flow_id: str, node_id: str) -> None:
        if token != self._run_token or self.selected_flow_id != flow_id:
            return
        self.canvas.set_node_status({node_id: "running"})

    def _on_progress_end(self, token: int, flow_id: str, event: dict[str, Any]) -> None:
        if token != self._run_token or self.selected_flow_id != flow_id:
            return
        node_id = event.get("node_id")
        if node_id:
            self.canvas.set_node_status({node_id: "success" if event.get("ok") else "error"})
        self._append_trace_row(event)

    def _finish_run_controls(self) -> None:
        self._running = False
        self.run_button.configure(state="normal", text="▶ 运行流程")

    def _on_run_crashed(self, token: int, flow_id: str, error: str) -> None:
        if token != self._run_token:
            return
        self._finish_run_controls()
        self._set_run_status("✗ 失败", "error")
        self._write_output(error)
        if self.selected_flow_id == flow_id:
            self.app.set_status(error, kind="error")
        messagebox.showerror("流程运行失败", error, parent=self)

    def _on_run_complete(self, token: int, flow_id: str, result: FlowRunResult) -> None:
        if token != self._run_token:
            return
        self._finish_run_controls()
        if self.selected_flow_id != flow_id:
            self.app.set_status("后台流程已执行完成（当前已切换到其它流程，结果未显示）。")
            return
        # Ensure final node statuses match trace (validation errors have no trace).
        statuses = {
            event["node_id"]: ("success" if event.get("ok") else "error")
            for event in result.trace
            if event.get("node_id")
        }
        if statuses:
            self.canvas.set_node_status(statuses)
        self._populate_trace(result.trace)
        if result.ok:
            self._set_run_status(f"✓ 完成 · {result.duration_ms:.1f} ms", "success")
            output = result.output
            self._write_output(json.dumps(output, ensure_ascii=False, indent=2, default=str))
            self.app.set_status(
                f"流程「{result.flow_name}」执行成功：{len(result.trace)} 个步骤，耗时 {result.duration_ms:.1f} ms。"
            )
            self.app.notify_change("flows")
        else:
            self._set_run_status(f"✗ 失败 · {result.duration_ms:.1f} ms", "error")
            header = f"✗ 运行失败：{result.error}\n\n"
            partial = json.dumps(result.data, ensure_ascii=False, indent=2, default=str) if result.data else "{}"
            self._write_output(header + "失败前已累积的上下文：\n" + partial)
            self.app.set_status(f"流程运行失败：{result.error}", kind="error")

    # ------------------------------------------------------------------
    # App integration
    # ------------------------------------------------------------------
    def on_workspace_changed(self, source: str) -> None:
        if source == "ontology":
            self.refresh_after_ontology_change()
        elif source == "instances":
            # Instance changes do not alter flow structure.
            return

    def on_show(self) -> None:
        if self.canvas._fit_pending:
            self.canvas.fit_to_view()

"""Ontology tab: BFO 2020 hierarchy, custom classes and live PyEcore metamodel."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from ontologyflow.core import ontology as onto
from ontologyflow.core.layout import ONTOLOGY_NODE_H, ONTOLOGY_NODE_W
from ontologyflow.core.model import AttributeSpec, ClassSpec
from ontologyflow.core.naming import ATTRIBUTE_TYPES, format_default
from ontologyflow.core.ontology import bfo_ancestry, top_bfo_id
from ontologyflow.core.permissions import (
    AGENT,
    ARCH_KINDS,
    BFO_KIND,
    KINDS,
    DOMAIN_MODEL,
    kind_label,
)
from ontologyflow.gui import theme
from ontologyflow.gui.flowchart import CanvasEdge, CanvasNode, FlowchartCanvas
from ontologyflow.gui.widgets import ScrollableFrame, make_tree


def short_kind(cls: Any) -> str:
    if cls.kind == BFO_KIND:
        return "BFO"
    if cls.kind == AGENT:
        return "智能体·决策" if cls.agent_role == "decision_maker" else "智能体·执行"
    return KINDS.get(cls.kind, KINDS[DOMAIN_MODEL]).short_label


def kind_color(cls: Any, classes: list[ClassSpec] | None = None) -> str:
    if cls.kind != BFO_KIND:
        return theme.KIND_COLORS.get(cls.kind, theme.ACCENT)
    if classes:
        branch = top_bfo_id(classes, cls.id)
        if branch and branch in theme.BFO_BRANCH_COLORS:
            return theme.BFO_BRANCH_COLORS[branch]
    return theme.KIND_COLORS.get(BFO_KIND, "#94A3B8")


def _clear_children(widget: tk.Misc) -> None:
    for child in widget.winfo_children():
        child.destroy()


class OntologyTab(tk.Frame):
    def __init__(self, parent: tk.Misc, app: Any):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        self.workspace = app.workspace
        self.selected_class_id: str | None = None
        self._syncing_tree = False
        self._search_var = tk.StringVar()
        self._stats_var = tk.StringVar(value="")
        self._lineage_var = tk.StringVar(value="")
        self._parent_display_to_id: dict[str, str | None] = {}
        self._kind_display_to_key: dict[str, str] = {}
        self._role_display_to_key: dict[str, str] = {}
        self._attr_rows: list[dict[str, Any]] = []
        self._inspector_built_for: str | None = None

        self._build_ui()
        self.refresh_all(fit=True)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        toolbar = tk.Frame(self, bg=theme.BG)
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        toolbar.grid_columnconfigure(1, weight=1)

        title_box = tk.Frame(toolbar, bg=theme.BG)
        title_box.grid(row=0, column=0, sticky="w")
        tk.Label(title_box, text="本体类", bg=theme.BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(side="left")
        tk.Label(
            title_box,
            text="BFO 2020 顶层本体 + 企业自定义类，实时编译为 PyEcore 元模型",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))
        tk.Label(toolbar, textvariable=self._stats_var, bg=theme.BG, fg=theme.ACCENT, font=theme.font(9, "bold")).grid(
            row=0, column=1, sticky="w", padx=(16, 0)
        )

        buttons = tk.Frame(toolbar, bg=theme.BG)
        buttons.grid(row=0, column=2, sticky="e")
        ttk.Button(buttons, text="＋ 新建根类", style="Accent.TButton", command=self._new_root).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="＋ 新建子类", command=self._new_child).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="自动布局", command=self._auto_layout).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="恢复示例", style="Ghost.TButton", command=self._reset_sample).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="仅保留 BFO", style="Ghost.TButton", command=self._reset_bfo).pack(side="left")

        content = tk.Frame(self, bg=theme.BG)
        content.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=0, minsize=286)
        content.grid_columnconfigure(1, weight=1)
        content.grid_columnconfigure(2, weight=0, minsize=362)

        self._build_tree_panel(content)
        self._build_canvas_panel(content)
        self._build_inspector_panel(content)

    def _build_tree_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        panel.grid_rowconfigure(2, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        header = tk.Frame(panel, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        tk.Label(header, text="类层级", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(header, text="BFO 2020 · 自定义类", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8)).pack(
            side="left", padx=(8, 0), pady=(4, 0)
        )

        search_row = tk.Frame(panel, bg=theme.PANEL)
        search_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        search_row.grid_columnconfigure(0, weight=1)
        self.search_entry = ttk.Entry(search_row, textvariable=self._search_var)
        self.search_entry.grid(row=0, column=0, sticky="ew")
        self._search_var.trace_add("write", lambda *_: self._on_search_changed())
        ttk.Button(search_row, text="清除", style="Tiny.TButton", command=lambda: self._search_var.set("")).grid(
            row=0, column=1, padx=(6, 0)
        )

        wrapper, self.tree = make_tree(
            panel,
            [("kind", "类型", 78, "w")],
            show="tree headings",
            height=18,
            tree_column=("类名（继承缩进）", 160, "w"),
        )
        wrapper.grid(row=2, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))
        self.tree.tag_configure("bfo", foreground="#9FB4CF")
        for kind, color in theme.KIND_COLORS.items():
            if kind != BFO_KIND:
                self.tree.tag_configure(kind, foreground=color)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", self._on_tree_double_click)

        hint = tk.Label(
            panel,
            text="双击层级节点可在画布中聚焦该类；拖动画布节点可调整位置。",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
            justify="left",
            wraplength=250,
            anchor="w",
        )
        hint.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 10))

    def _build_canvas_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        panel.grid(row=0, column=1, sticky="nsew", padx=(0, 10))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        header = tk.Frame(panel, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 6))
        tk.Label(header, text="本体图谱", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(
            header,
            text="滚轮缩放 · 拖拽平移 · 拖节点调整",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
        ).pack(side="left", padx=(8, 0))
        controls = tk.Frame(header, bg=theme.PANEL)
        controls.pack(side="right")
        ttk.Button(controls, text="适应", style="Tiny.TButton", command=self._on_fit).pack(side="left", padx=2)
        ttk.Button(controls, text="聚焦选中", style="Tiny.TButton", command=self._focus_selected).pack(side="left", padx=2)
        ttk.Button(controls, text="−", style="Tiny.TButton", width=3, command=lambda: self.canvas.zoom_out()).pack(side="left", padx=2)
        ttk.Button(controls, text="1:1", style="Tiny.TButton", width=4, command=lambda: self.canvas.zoom_reset()).pack(side="left", padx=2)
        ttk.Button(controls, text="＋", style="Tiny.TButton", width=3, command=lambda: self.canvas.zoom_in()).pack(side="left", padx=2)

        canvas_wrap = tk.Frame(panel, bg=theme.BG, highlightthickness=0, bd=0)
        canvas_wrap.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 1))
        canvas_wrap.grid_rowconfigure(0, weight=1)
        canvas_wrap.grid_columnconfigure(0, weight=1)
        self.canvas = FlowchartCanvas(
            canvas_wrap,
            connectable=False,
            on_select=self._on_canvas_select,
            on_node_moved=self._on_canvas_node_moved,
            on_node_double_click=self._on_canvas_node_double_click,
            empty_text="暂无类。点击「新建根类」开始构建企业本体。",
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")

    def _build_inspector_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        panel.grid(row=0, column=2, sticky="nsew")
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)
        tk.Label(
            panel,
            text="类检查器",
            bg=theme.PANEL,
            fg=theme.TEXT,
            font=theme.font(11, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        self.inspector = ScrollableFrame(panel, bg=theme.PANEL)
        self.inspector.grid(row=1, column=0, sticky="nsew", padx=(4, 2), pady=(0, 6))
        self._render_empty_inspector()

    # ------------------------------------------------------------------
    # Data refresh
    # ------------------------------------------------------------------
    def refresh_all(self, *, fit: bool = False) -> None:
        stats = self.workspace.stats()
        self._stats_var.set(f"{stats['classes']} 个类 · {stats['bfo_classes']} BFO · {stats['custom_classes']} 自定义")
        self._rebuild_tree()
        self._refresh_canvas_data(fit=fit)
        if self.selected_class_id and self.workspace.class_by_id(self.selected_class_id):
            self._render_inspector(self.selected_class_id)
        else:
            self.selected_class_id = None
            self._render_empty_inspector()

    def _filtered_class_ids(self) -> set[str] | None:
        query = self._search_var.get().strip().lower()
        if not query:
            return None
        classes = self.workspace.snapshot.classes
        matched: set[str] = set()
        for cls in classes:
            haystack = " ".join(
                [cls.name, cls.id, cls.definition, cls.examples, cls.bfo_id or "", cls.iri or "", cls.namespace, kind_label(cls.kind, cls.agent_role)]
            ).lower()
            if query in haystack:
                matched.add(cls.id)
                for ancestor in onto.ancestry(classes, cls.id):
                    matched.add(ancestor.id)
        return matched

    def _rebuild_tree(self) -> None:
        self._syncing_tree = True
        try:
            self.tree.delete(*self.tree.get_children())
            classes = self.workspace.snapshot.classes
            by_id = {cls.id: cls for cls in classes}
            visible = self._filtered_class_ids()
            children: dict[str | None, list[ClassSpec]] = {}
            for cls in classes:
                parent = cls.parent_id if cls.parent_id in by_id else None
                children.setdefault(parent, []).append(cls)

            def add_nodes(parent_id: str | None) -> None:
                for cls in children.get(parent_id, []):
                    if visible is not None and cls.id not in visible:
                        continue
                    tag = "bfo" if cls.kind == BFO_KIND else cls.kind
                    self.tree.insert(
                        parent_id or "",
                        "end",
                        iid=cls.id,
                        text=cls.name,
                        values=(short_kind(cls),),
                        tags=(tag,),
                        open=True,
                    )
                    add_nodes(cls.id)

            add_nodes(None)
            if self.selected_class_id and self.tree.exists(self.selected_class_id):
                self.tree.selection_set(self.selected_class_id)
                self.tree.see(self.selected_class_id)
            elif self.selected_class_id:
                self.tree.selection_remove(*self.tree.selection())
        finally:
            self._syncing_tree = False

    def _refresh_canvas_data(self, *, fit: bool = False) -> None:
        classes = self.workspace.snapshot.classes
        by_id = {cls.id: cls for cls in classes}
        nodes: list[CanvasNode] = []
        for cls in classes:
            accent = kind_color(cls, classes)
            if cls.kind == BFO_KIND:
                subtitle = cls.bfo_id or "BFO 2020"
                badge = "BFO 2020"
            else:
                py_name = self.workspace.runtime.python_name_for(cls.id)
                subtitle = f"{py_name} · {kind_label(cls.kind, cls.agent_role)}"
                badge = short_kind(cls)
            nodes.append(
                CanvasNode(
                    id=cls.id,
                    x=cls.x,
                    y=cls.y,
                    title=cls.name,
                    subtitle=subtitle,
                    badge=badge,
                    accent=accent,
                    width=ONTOLOGY_NODE_W,
                    height=ONTOLOGY_NODE_H,
                    payload=cls.id,
                )
            )
        edges = [
            CanvasEdge(id=f"inherit:{cls.id}", source=cls.parent_id or "", target=cls.id)
            for cls in classes
            if cls.parent_id in by_id
        ]
        self.canvas.set_data(nodes, edges, fit=fit)

    # ------------------------------------------------------------------
    # Selection & callbacks
    # ------------------------------------------------------------------
    def _on_search_changed(self) -> None:
        self._rebuild_tree()

    def _on_tree_select(self, _event: Any = None) -> None:
        if self._syncing_tree:
            return
        selection = self.tree.selection()
        if not selection:
            return
        class_id = selection[0]
        if class_id != self.selected_class_id:
            self._select_class(class_id, source="tree")

    def _on_tree_double_click(self, event: Any) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.canvas.focus_node(row, target_scale=1.0, notify_select=True)

    def _on_canvas_select(self, kind: str | None, item_id: str | None) -> None:
        if kind == "node" and item_id:
            if item_id != self.selected_class_id or self._inspector_built_for != item_id:
                self._select_class(item_id, source="canvas")
        elif kind is None and self.selected_class_id is not None:
            self._select_class(None, source="canvas")

    def _on_canvas_node_moved(self, class_id: str, x: float, y: float, final: bool) -> None:
        if not final:
            return
        try:
            self.workspace.move_class(class_id, x, y)
            cls = self.workspace.class_by_id(class_id)
            if cls:
                self.app.set_status(f"已移动类「{cls.name}」到 ({x:.0f}, {y:.0f})，位置已自动保存。")
        except Exception as exc:  # noqa: BLE001
            self.app.set_status(f"移动类失败：{exc}", kind="error")

    def _on_canvas_node_double_click(self, class_id: str) -> None:
        self.canvas.focus_node(class_id, target_scale=1.15, notify_select=False)
        self._select_class(class_id, source="canvas")
        self._focus_inspector_name()

    def _focus_inspector_name(self) -> None:
        entry = getattr(self, "_name_entry", None)
        if entry is not None and entry.winfo_exists():
            try:
                entry.focus_set()
                entry.selection_range(0, "end")
            except Exception:
                pass

    def _select_class(self, class_id: str | None, *, source: str) -> None:
        if class_id is not None and self.workspace.class_by_id(class_id) is None:
            class_id = None
        changed = class_id != self.selected_class_id
        self.selected_class_id = class_id
        # Sync tree selection.
        self._syncing_tree = True
        try:
            if class_id and self.tree.exists(class_id):
                self.tree.selection_set(class_id)
                self.tree.see(class_id)
            else:
                self.tree.selection_remove(*self.tree.selection())
        finally:
            self._syncing_tree = False
        # Sync canvas selection.
        if source != "canvas":
            if class_id:
                self.canvas.select_node(class_id, notify=False)
            else:
                self.canvas.clear_selection(notify=False)
        if changed or self._inspector_built_for != class_id:
            if class_id:
                self._render_inspector(class_id)
                self.inspector.scroll_to_top()
            else:
                self._render_empty_inspector()

    def _on_fit(self) -> None:
        self.canvas.fit_to_view()

    def _focus_selected(self) -> None:
        if self.selected_class_id:
            self.canvas.focus_node(self.selected_class_id, target_scale=1.15, notify_select=False)
        else:
            self.canvas.fit_to_view()

    # ------------------------------------------------------------------
    # Inspector rendering
    # ------------------------------------------------------------------
    def _render_empty_inspector(self) -> None:
        self._inspector_built_for = None
        inner = self.inspector.inner
        _clear_children(inner)
        wrap = tk.Frame(inner, bg=theme.PANEL)
        wrap.pack(fill="both", expand=True, padx=16, pady=18)
        tk.Label(wrap, text="选择一个类查看详情", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold"), anchor="w").pack(fill="x")
        tk.Label(
            wrap,
            text="在左侧层级树或中间图谱中选择 BFO 2020 内置类或自定义类，检查器会显示它的定义、BFO 祖先链、属性以及对应 PyEcore EClass。",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(9),
            justify="left",
            wraplength=310,
            anchor="w",
        ).pack(fill="x", pady=(8, 16))
        self._inspector_tip_card(
            wrap,
            "BFO 2020 内置类",
            "36 个核心类只读，保留 BFO ID、IRI、英文标签、定义和示例；新建子类会同时继承 BFO 祖先链与架构类型。",
        )
        self._inspector_tip_card(
            wrap,
            "PyEcore 动态元模型",
            "每次保存后重建 EPackage / EClass / EAttribute；实例页创建的对象是真实的 EObject，类型与默认值由 Ecore 校验。",
        )
        self._inspector_tip_card(
            wrap,
            "建模建议",
            "为业务类选择最贴近的 BFO 父类（如 Customer → object、PricingService → process），再设置领域模型 / 仓储 / 服务 / 视图 / 智能体等架构类型。",
        )

    def _inspector_tip_card(self, parent: tk.Misc, title: str, body: str) -> None:
        card = tk.Frame(parent, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(0, 10))
        tk.Label(card, text=title, bg=theme.PANEL_ALT, fg=theme.ACCENT, font=theme.font(9, "bold"), anchor="w").pack(
            fill="x", padx=10, pady=(8, 2)
        )
        tk.Label(
            card,
            text=body,
            bg=theme.PANEL_ALT,
            fg=theme.TEXT_SOFT,
            font=theme.font(9),
            justify="left",
            wraplength=290,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 9))

    def _field_label(self, parent: tk.Misc, text: str) -> tk.Label:
        return tk.Label(parent, text=text, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w")

    def _form_entry(self, parent: tk.Misc, variable: tk.StringVar) -> ttk.Entry:
        return ttk.Entry(parent, textvariable=variable)

    def _render_inspector(self, class_id: str) -> None:
        cls = self.workspace.class_by_id(class_id)
        if cls is None:
            self._render_empty_inspector()
            return
        self._inspector_built_for = class_id
        self._attr_rows = []
        self._name_entry = None
        inner = self.inspector.inner
        _clear_children(inner)
        root = tk.Frame(inner, bg=theme.PANEL)
        root.pack(fill="both", expand=True, padx=14, pady=(2, 14))

        accent = kind_color(cls, self.workspace.snapshot.classes)
        top = tk.Frame(root, bg=theme.PANEL)
        top.pack(fill="x")
        badge = tk.Label(
            top,
            text=kind_label(cls.kind, cls.agent_role),
            bg=theme.blend(accent, theme.PANEL, 0.2),
            fg=accent,
            font=theme.font(9, "bold"),
            padx=8,
            pady=3,
        )
        badge.pack(side="left")
        tk.Label(top, text=cls.id, bg=theme.PANEL, fg=theme.MUTED, font=theme.mono(8)).pack(side="right", pady=(3, 0))
        tk.Label(
            root,
            text=cls.name,
            bg=theme.PANEL,
            fg=theme.TEXT,
            font=theme.font(16, "bold"),
            anchor="w",
            justify="left",
            wraplength=320,
        ).pack(fill="x", pady=(8, 2))

        # PyEcore badge
        py_name = self.workspace.runtime.python_name_for(cls.id)
        parent_py = self.workspace.runtime.python_name_for(cls.parent_id) if cls.parent_id else "（无）"
        attr_count = len(self.workspace.all_attributes(cls.id))
        ecore_bar = tk.Frame(root, bg=theme.ACCENT_SOFT, highlightbackground=theme.BORDER, highlightthickness=1)
        ecore_bar.pack(fill="x", pady=(8, 12))
        tk.Label(
            ecore_bar,
            text=f"PyEcore EClass: {py_name}  ·  eSuperTypes: {parent_py}  ·  EAttribute: {attr_count}",
            bg=theme.ACCENT_SOFT,
            fg="#BAE6FD",
            font=theme.mono(8),
            anchor="w",
            justify="left",
            wraplength=320,
        ).pack(fill="x", padx=9, pady=7)

        if cls.is_builtin:
            self._render_bfo_inspector(root, cls)
        else:
            self._render_custom_inspector(root, cls)
        self.inspector.canvas.yview_moveto(0.0)

    def _readonly_box(self, parent: tk.Misc, text: str, *, height: int = 3, mono_font: bool = False) -> tk.Text:
        widget = theme.make_readonly_text(parent, height=height, width=24, mono_font=mono_font, wrap="word")
        theme.set_text(widget, text, readonly=True)
        widget.configure(bg="#0C1729", highlightbackground=theme.BORDER)
        return widget

    def _render_bfo_inspector(self, root: tk.Misc, cls: ClassSpec) -> None:
        tk.Label(
            root,
            text="BFO 2020 内置类 · 只读",
            bg=theme.PANEL,
            fg=theme.WARNING,
            font=theme.font(9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 8))
        info = tk.Frame(root, bg=theme.PANEL)
        info.pack(fill="x")
        rows = [
            ("BFO ID", cls.bfo_id or "—"),
            ("IRI", cls.iri or "—"),
            ("命名空间", cls.namespace),
            ("父类", self.workspace.class_by_id(cls.parent_id).name if cls.parent_id and self.workspace.class_by_id(cls.parent_id) else "（根类）"),
        ]
        for index, (label, value) in enumerate(rows):
            tk.Label(info, text=label, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").grid(
                row=index, column=0, sticky="nw", padx=(0, 10), pady=3
            )
            tk.Label(
                info,
                text=value,
                bg=theme.PANEL,
                fg=theme.TEXT,
                font=theme.mono(9) if label in {"BFO ID", "IRI"} else theme.font(9),
                anchor="w",
                justify="left",
                wraplength=245,
            ).grid(row=index, column=1, sticky="w", pady=3)
        info.grid_columnconfigure(1, weight=1)

        tk.Label(root, text="定义", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(fill="x", pady=(10, 3))
        self._readonly_box(root, cls.definition or "（无定义）", height=5).pack(fill="x")
        tk.Label(root, text="示例", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(fill="x", pady=(10, 3))
        self._readonly_box(root, cls.examples or "（无示例）", height=3).pack(fill="x")

        chain = bfo_ancestry(self.workspace.snapshot.classes, cls.id)
        chain_text = " → ".join(f"{c.bfo_id} {c.name}" for c in chain)
        tk.Label(root, text="BFO 祖先链", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(
            fill="x", pady=(10, 3)
        )
        tk.Label(
            root,
            text=chain_text,
            bg=theme.PANEL_ALT,
            fg=theme.TEXT_SOFT,
            font=theme.font(9),
            justify="left",
            wraplength=312,
            anchor="w",
            padx=8,
            pady=6,
        ).pack(fill="x")

        ttk.Button(root, text="＋ 以该 BFO 类为父类新建子类", style="Accent.TButton", command=self._new_child).pack(
            fill="x", pady=(14, 4)
        )
        tk.Label(
            root,
            text="BFO 2020 内置类由标准本体提供，不可修改或删除。",
            bg=theme.PANEL,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
            anchor="w",
            justify="left",
            wraplength=312,
        ).pack(fill="x", pady=(4, 0))

    def _render_custom_inspector(self, root: tk.Misc, cls: ClassSpec) -> None:
        classes = self.workspace.snapshot.classes
        name_var = tk.StringVar(value=cls.name)
        ns_var = tk.StringVar(value=cls.namespace)
        parent_var = tk.StringVar()
        kind_var = tk.StringVar()
        role_var = tk.StringVar()

        # Parent choices (exclude self and descendants to prevent cycles).
        invalid = {cls.id} | {item.id for item in onto.descendants(classes, cls.id)}
        self._parent_display_to_id = {}
        parent_displays: list[str] = []
        root_label = "（无父类 · 根类）"
        self._parent_display_to_id[root_label] = None
        parent_displays.append(root_label)
        for candidate in classes:
            if candidate.id in invalid:
                continue
            depth = max(0, len(onto.ancestry(classes, candidate.id)) - 1)
            indent = "  " * min(depth, 4)
            display = f"{indent}{short_kind(candidate)} · {candidate.name}"
            suffix = 2
            unique_display = display
            while unique_display in self._parent_display_to_id:
                unique_display = f"{display} ({suffix})"
                suffix += 1
            self._parent_display_to_id[unique_display] = candidate.id
            parent_displays.append(unique_display)
        parent_display = next(
            (display for display, cid in self._parent_display_to_id.items() if cid == cls.parent_id),
            root_label,
        )
        parent_var.set(parent_display)

        self._kind_display_to_key = {
            f"{KINDS[key].label} · {key}": key for key in ARCH_KINDS
        }
        kind_display_for = {key: display for display, key in self._kind_display_to_key.items()}
        kind_var.set(kind_display_for.get(cls.kind, kind_display_for[DOMAIN_MODEL]))

        self._role_display_to_key = {
            "执行型（worker）": "worker",
            "决策型（decision_maker）": "decision_maker",
        }
        role_display_for = {key: display for display, key in self._role_display_to_key.items()}
        role_var.set(role_display_for.get(cls.agent_role or "worker", role_display_for["worker"]))

        def section_label(text: str) -> None:
            tk.Label(root, text=text, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(
                fill="x", pady=(9, 3)
            )

        section_label("类名")
        self._name_entry = ttk.Entry(root, textvariable=name_var)
        self._name_entry.pack(fill="x")

        row = tk.Frame(root, bg=theme.PANEL)
        row.pack(fill="x", pady=(8, 0))
        row.grid_columnconfigure(0, weight=1)
        row.grid_columnconfigure(1, weight=1)
        left = tk.Frame(row, bg=theme.PANEL)
        left.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        tk.Label(left, text="命名空间", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(fill="x")
        ttk.Entry(left, textvariable=ns_var).pack(fill="x", pady=(3, 0))
        right = tk.Frame(row, bg=theme.PANEL)
        right.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        tk.Label(right, text="架构类型", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(fill="x")
        kind_combo = ttk.Combobox(right, textvariable=kind_var, values=list(self._kind_display_to_key), state="readonly")
        kind_combo.pack(fill="x", pady=(3, 0))

        section_label("父类（BFO 2020 或自定义类）")
        parent_combo = ttk.Combobox(root, textvariable=parent_var, values=parent_displays, state="readonly")
        parent_combo.pack(fill="x")
        lineage_frame = tk.Frame(root, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        lineage_frame.pack(fill="x", pady=(5, 0))
        tk.Label(
            lineage_frame,
            textvariable=self._lineage_var,
            bg=theme.PANEL_ALT,
            fg="#A5D8F5",
            font=theme.font(8),
            justify="left",
            anchor="w",
            wraplength=306,
            padx=8,
            pady=5,
        ).pack(fill="x")

        role_row = tk.Frame(root, bg=theme.PANEL)
        role_row.pack(fill="x", pady=(8, 0))
        tk.Label(role_row, text="智能体角色（仅智能体类型）", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(fill="x")
        role_combo = ttk.Combobox(role_row, textvariable=role_var, values=list(self._role_display_to_key), state="readonly")
        role_combo.pack(fill="x", pady=(3, 0))

        def update_lineage(*_args: Any) -> None:
            parent_id = self._parent_display_to_id.get(parent_var.get())
            chain = bfo_ancestry(classes, parent_id) if parent_id else []
            if chain:
                self._lineage_var.set("BFO 祖先链：" + " → ".join(f"{c.name}" for c in chain))
            else:
                self._lineage_var.set("BFO 祖先链：（未选择 BFO 父类，不会继承 BFO 2020 类）")

        def on_kind_changed(_event: Any = None) -> None:
            kind = self._kind_display_to_key.get(kind_var.get(), DOMAIN_MODEL)
            if kind == AGENT:
                role_combo.configure(state="readonly")
                if role_var.get() not in self._role_display_to_key:
                    role_var.set(role_display_for["worker"])
            else:
                role_combo.configure(state="disabled")
                role_var.set("—（非智能体）")

        parent_combo.bind("<<ComboboxSelected>>", update_lineage)
        kind_combo.bind("<<ComboboxSelected>>", on_kind_changed)
        update_lineage()
        if cls.kind == AGENT:
            role_combo.configure(state="readonly")
        else:
            role_combo.configure(state="disabled")
            role_var.set("—（非智能体）")

        section_label("定义")
        definition_text = theme.text_widget(root, height=4, width=24, wrap="word")
        definition_text.insert("1.0", cls.definition)
        definition_text.pack(fill="x")

        section_label("示例")
        examples_text = theme.text_widget(root, height=3, width=24, wrap="word")
        examples_text.insert("1.0", cls.examples)
        examples_text.pack(fill="x")

        # Attributes editor
        attr_header = tk.Frame(root, bg=theme.PANEL)
        attr_header.pack(fill="x", pady=(12, 3))
        tk.Label(attr_header, text="自身属性（EAttribute）", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(side="left")
        attr_count_label = tk.Label(attr_header, text="", bg=theme.PANEL, fg=theme.ACCENT, font=theme.font(8, "bold"))
        attr_count_label.pack(side="right")
        inherited_specs = [a for a in self.workspace.all_attributes(cls.id) if a.name not in {x.name for x in cls.attributes}]
        if inherited_specs:
            tk.Label(
                root,
                text="继承属性（只读）：" + "、".join(f"{a.name}:{a.type}" for a in inherited_specs),
                bg=theme.PANEL,
                fg=theme.MUTED,
                font=theme.font(8),
                justify="left",
                anchor="w",
                wraplength=312,
            ).pack(fill="x", pady=(0, 4))

        col_header = tk.Frame(root, bg=theme.PANEL)
        col_header.pack(fill="x", pady=(2, 2))
        col_header.grid_columnconfigure(0, weight=3)
        col_header.grid_columnconfigure(2, weight=2)
        for col, text, weight in ((0, "属性名", 3), (1, "类型", 0), (2, "默认值", 2), (3, "", 0)):
            tk.Label(col_header, text=text, bg=theme.PANEL, fg=theme.MUTED_DIM, font=theme.font(8), anchor="w").grid(
                row=0, column=col, sticky="w" if col != 3 else "e", padx=(0, 4) if col < 3 else 0
            )

        attrs_container = tk.Frame(root, bg=theme.PANEL)
        attrs_container.pack(fill="x")

        def update_attr_count() -> None:
            attr_count_label.configure(text=f"{len(self._attr_rows)} 个")

        def add_attr_row(name: str = "", type_name: str = "str", default_value: str = "") -> None:
            row_frame = tk.Frame(attrs_container, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
            row_frame.pack(fill="x", pady=(0, 4))
            row_frame.grid_columnconfigure(0, weight=3)
            row_frame.grid_columnconfigure(2, weight=2)
            name_var = tk.StringVar(value=name)
            type_var = tk.StringVar(value=type_name if type_name in ATTRIBUTE_TYPES else "str")
            default_var = tk.StringVar(value=default_value)
            name_entry = ttk.Entry(row_frame, textvariable=name_var, width=10)
            name_entry.grid(row=0, column=0, sticky="ew", padx=(6, 4), pady=5)
            type_combo = ttk.Combobox(row_frame, textvariable=type_var, values=list(ATTRIBUTE_TYPES), state="readonly", width=6)
            type_combo.grid(row=0, column=1, padx=(0, 4), pady=5)
            default_entry = ttk.Entry(row_frame, textvariable=default_var, width=8)
            default_entry.grid(row=0, column=2, sticky="ew", padx=(0, 4), pady=5)
            entry = {"name": name_var, "type": type_var, "default": default_var, "frame": row_frame}
            self._attr_rows.append(entry)

            def remove_row() -> None:
                if entry in self._attr_rows:
                    self._attr_rows.remove(entry)
                row_frame.destroy()
                update_attr_count()
                attrs_container.update_idletasks()
                self.inspector.canvas.configure(scrollregion=self.inspector.canvas.bbox("all"))

            ttk.Button(row_frame, text="✕", style="Tiny.TButton", width=2, command=remove_row).grid(
                row=0, column=3, padx=(0, 5), pady=5
            )
            update_attr_count()

        for attr in cls.attributes:
            add_attr_row(attr.name, attr.type, format_default(attr.default))

        def add_new_attr() -> None:
            existing = {entry["name"].get().strip() for entry in self._attr_rows}
            index = len(self._attr_rows) + 1
            candidate = f"attr_{index}"
            while candidate in existing:
                index += 1
                candidate = f"attr_{index}"
            add_attr_row(candidate, "str", "")
            self.inspector.inner.update_idletasks()
            self.inspector.canvas.configure(scrollregion=self.inspector.canvas.bbox("all"))
            self.inspector.canvas.yview_moveto(1.0)

        add_row_btn = tk.Frame(root, bg=theme.PANEL)
        add_row_btn.pack(fill="x", pady=(2, 0))
        ttk.Button(add_row_btn, text="＋ 添加属性", style="Tiny.TButton", command=add_new_attr).pack(side="left")

        tk.Frame(root, bg=theme.BORDER, height=1).pack(fill="x", pady=(14, 10))

        def on_save() -> None:
            parent_id = self._parent_display_to_id.get(parent_var.get())
            kind = self._kind_display_to_key.get(kind_var.get(), DOMAIN_MODEL)
            role = self._role_display_to_key.get(role_var.get()) if kind == AGENT else None
            attrs = [
                AttributeSpec(
                    name=entry["name"].get().strip(),
                    type=entry["type"].get().strip() or "str",
                    default=entry["default"].get(),
                )
                for entry in self._attr_rows
            ]
            try:
                updated = self.workspace.update_class_details(
                    cls.id,
                    name=name_var.get().strip(),
                    namespace=ns_var.get().strip(),
                    parent_id=parent_id,
                    kind=kind,
                    agent_role=role,
                    definition=definition_text.get("1.0", "end").strip(),
                    examples=examples_text.get("1.0", "end").strip(),
                    attributes=attrs,
                )
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("无法保存类", str(exc), parent=self)
                self.app.set_status(f"保存类失败：{exc}", kind="error")
                return
            self.selected_class_id = updated.id
            self.refresh_all(fit=False)
            self._select_class(updated.id, source="programmatic")
            self.app.notify_change("ontology")
            self.app.set_status(f"已保存类「{updated.name}」，PyEcore 元模型已重建。")

        def on_reset_form() -> None:
            self._render_inspector(cls.id)
            self.inspector.scroll_to_top()
            self.app.set_status(f"已还原类「{cls.name}」的表单内容。")

        actions = tk.Frame(root, bg=theme.PANEL)
        actions.pack(fill="x", pady=(0, 4))
        ttk.Button(actions, text="保存修改", style="Accent.TButton", command=on_save).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="新建子类", command=self._new_child).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="还原", style="Ghost.TButton", command=on_reset_form).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="删除类", style="Danger.TButton", command=self._delete_selected).pack(side="right")

    # ------------------------------------------------------------------
    # Toolbar commands
    # ------------------------------------------------------------------
    def _new_root(self) -> None:
        self._create_class(parent_id=None)

    def _new_child(self) -> None:
        if not self.selected_class_id:
            messagebox.showinfo("新建子类", "请先在层级树或图谱中选择一个父类。", parent=self)
            return
        self._create_class(parent_id=self.selected_class_id)

    def _create_class(self, parent_id: str | None) -> None:
        parent = self.workspace.class_by_id(parent_id) if parent_id else None
        if parent is not None:
            base_name = self.workspace.runtime.python_name_for(parent.id) + "Child"
            kind = parent.kind if parent.is_tool else DOMAIN_MODEL
            role = "worker" if kind == AGENT else None
            namespace = parent.namespace
            definition = f"继承自 {parent.name} 的企业自定义类。"
        else:
            base_name = "NewClass"
            kind = DOMAIN_MODEL
            role = None
            namespace = "Enterprise"
            definition = "新建的企业根类。"
        try:
            created = self.workspace.add_class(
                base_name,
                parent_id=parent_id,
                kind=kind,
                agent_role=role,
                namespace=namespace,
                definition=definition,
            )
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法新建类", str(exc), parent=self)
            return
        self.selected_class_id = created.id
        self.refresh_all(fit=False)
        try:
            if self.canvas.winfo_width() > 80:
                self.canvas.focus_node(created.id, target_scale=1.05, notify_select=False)
            else:
                self.canvas.select_node(created.id, notify=False)
        except Exception:
            pass
        self._select_class(created.id, source="programmatic")
        self.app.notify_change("ontology")
        self.app.set_status(f"已新建类「{created.name}」，可在右侧编辑并保存。")
        self.after_idle(self._focus_inspector_name)

    def _delete_selected(self) -> None:
        cls = self.workspace.class_by_id(self.selected_class_id)
        if cls is None:
            return
        if cls.is_builtin:
            messagebox.showinfo("删除类", "BFO 2020 内置类不能删除。", parent=self)
            return
        child_count = len(onto.descendants(self.workspace.snapshot.classes, cls.id))
        inst_count = len(self.workspace.instances_for_class(cls.id))
        flow_nodes = sum(1 for flow in self.workspace.snapshot.flows for node in flow.nodes if node.class_id == cls.id)
        detail = f"子类 {child_count} 个（将上移到被删类的父类）、实例 {inst_count} 个、流程节点 {flow_nodes} 个（会被一并移除）。"
        if not messagebox.askyesno("删除类", f"确定删除类「{cls.name}」吗？\n{detail}", parent=self):
            return
        parent_id = cls.parent_id
        name = cls.name
        try:
            self.workspace.delete_class(cls.id)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("删除失败", str(exc), parent=self)
            return
        self.selected_class_id = parent_id if parent_id and self.workspace.class_by_id(parent_id) else None
        self.refresh_all(fit=False)
        if self.selected_class_id:
            self._select_class(self.selected_class_id, source="programmatic")
        else:
            self.canvas.clear_selection(notify=False)
            self._render_empty_inspector()
        self.app.notify_change("ontology")
        self.app.set_status(f"已删除类「{name}」，受影响的实例与流程节点已同步清理。")

    def _auto_layout(self) -> None:
        self.workspace.auto_layout_ontology()
        self._refresh_canvas_data(fit=True)
        self.canvas._fit_pending = True
        self.canvas.fit_to_view()
        self.app.set_status("已按 BFO 层级重新自动布局。")

    def _reset_sample(self) -> None:
        if not messagebox.askyesno(
            "恢复示例工作区",
            "将清空当前所有自定义类、实例和流程，并恢复 9 个示例类、3 个示例实例与 2 条示例流程。\n"
            "BFO 2020 的 36 个内置类保持不变。\n\n确定继续吗？",
            parent=self,
        ):
            return
        self.selected_class_id = None
        self.workspace.reset_sample()
        self.refresh_all(fit=True)
        self.app.notify_change("ontology")
        self.app.set_status("已恢复示例工作区（9 个示例类 / 3 个实例 / 2 条流程）。")

    def _reset_bfo(self) -> None:
        if not messagebox.askyesno(
            "仅保留 BFO 2020",
            "将删除全部自定义类、实例和流程，只保留 36 个 BFO 2020 内置类。\n\n确定继续吗？",
            parent=self,
        ):
            return
        self.selected_class_id = None
        self.workspace.reset_bfo_only()
        self.refresh_all(fit=True)
        self.app.notify_change("ontology")
        self.app.set_status("已清空工作区，仅保留 BFO 2020 的 36 个内置类。")

    # ------------------------------------------------------------------
    # App integration
    # ------------------------------------------------------------------
    def on_workspace_changed(self, source: str) -> None:
        # Classes are only mutated from this tab, so no external refresh is needed.
        return None

    def on_show(self) -> None:
        if self.selected_class_id and not self.workspace.class_by_id(self.selected_class_id):
            self.selected_class_id = None
            self.refresh_all(fit=False)
            return
        if self.canvas._fit_pending:
            self.canvas.fit_to_view()

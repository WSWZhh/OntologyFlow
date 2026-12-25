"""Instances tab: dynamic forms backed by live PyEcore EObject instantiation."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from ontologyflow.core import ontology as onto
from ontologyflow.core.layout import ONTOLOGY_NODE_H
from ontologyflow.core.model import AttributeSpec, ClassSpec, InstanceSpec
from ontologyflow.core.naming import format_default
from ontologyflow.core.ontology import bfo_ancestry
from ontologyflow.core.permissions import AGENT, BFO_KIND, KINDS, kind_label
from ontologyflow.gui import theme
from ontologyflow.gui.tabs.ontology_tab import kind_color, short_kind
from ontologyflow.gui.widgets import ScrollableFrame, make_tree

_ECORE_TYPE_NAMES = {"str": "EString", "int": "EInt", "float": "EDouble", "bool": "EBoolean"}


class InstancesTab(tk.Frame):
    def __init__(self, parent: tk.Misc, app: Any):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        self.workspace = app.workspace
        self.selected_class_id: str | None = None
        self.current_instance_id: str | None = None
        self._field_vars: dict[str, tk.StringVar] = {}
        self._field_types: dict[str, str] = {}
        self._syncing_classes = False
        self._syncing_instances = False
        self._loading_form = False
        self._preview_after_id: str | None = None
        self._last_signature: Any = None
        self._stats_var = tk.StringVar(value="")
        self._header_title_var = tk.StringVar(value="实例表单")
        self._header_badge_var = tk.StringVar(value="")
        self._form_message_var = tk.StringVar(value="")
        self._lineage_var = tk.StringVar(value="")
        self._form_message_label: tk.Label | None = None

        self._build_ui()
        self.refresh(initial=True)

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
        tk.Label(title_box, text="实例", bg=theme.BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(side="left")
        tk.Label(
            title_box,
            text="根据类的 EAttribute 自动生成表单，由 PyEcore 动态元模型校验并创建 EObject 实例",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))
        tk.Label(toolbar, textvariable=self._stats_var, bg=theme.BG, fg=theme.ACCENT, font=theme.font(9, "bold")).grid(
            row=0, column=1, sticky="w", padx=(16, 0)
        )

        content = tk.Frame(self, bg=theme.BG)
        content.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=0, minsize=318)
        content.grid_columnconfigure(1, weight=1)

        self._build_left_panel(content)
        self._build_right_panel(content)

    def _build_left_panel(self, parent: tk.Misc) -> None:
        panel = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_rowconfigure(4, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        h1 = tk.Frame(panel, bg=theme.PANEL)
        h1.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        tk.Label(h1, text="可实例化类（自定义）", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        self.class_count_label = tk.Label(h1, text="", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8))
        self.class_count_label.pack(side="right", pady=(3, 0))

        class_wrap, self.class_tree = make_tree(
            panel,
            [("kind", "类型", 90, "w"), ("count", "实例", 44, "center")],
            show="tree headings",
            height=8,
            tree_column=("类", 140, "w"),
        )
        class_wrap.grid(row=1, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))
        for kind, color in theme.KIND_COLORS.items():
            if kind != BFO_KIND:
                self.class_tree.tag_configure(kind, foreground=color)
        self.class_tree.bind("<<TreeviewSelect>>", self._on_class_tree_select)

        h2 = tk.Frame(panel, bg=theme.PANEL)
        h2.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 6))
        tk.Label(h2, text="实例列表", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        self.instance_count_label = tk.Label(h2, text="", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8))
        self.instance_count_label.pack(side="right", pady=(3, 0))

        inst_wrap, self.instance_tree = make_tree(
            panel,
            [("summary", "摘要", 148, "w")],
            show="tree headings",
            height=8,
            tree_column=("实例 ID", 108, "w"),
        )
        inst_wrap.grid(row=4, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))
        self.instance_tree.tag_configure("inst", foreground=theme.TEXT)
        self.instance_tree.bind("<<TreeviewSelect>>", self._on_instance_tree_select)

        hint = tk.Label(
            panel,
            text="每个实例在保存前都会实例化为 PyEcore EObject：字段类型、默认值与继承自 BFO / 父类的属性都由动态 Ecore 元模型校验。",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
            justify="left",
            wraplength=282,
            anchor="w",
        )
        hint.grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 10))

    def _build_right_panel(self, parent: tk.Misc) -> None:
        right = tk.Frame(parent, bg=theme.BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=3)
        right.grid_rowconfigure(1, weight=2)
        right.grid_columnconfigure(0, weight=1)

        form_card = tk.Frame(right, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        form_card.grid(row=0, column=0, sticky="nsew")
        form_card.grid_rowconfigure(1, weight=1)
        form_card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(form_card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(11, 4))
        tk.Label(header, textvariable=self._header_title_var, bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold")).pack(side="left")
        self.header_badge = tk.Label(header, textvariable=self._header_badge_var, bg=theme.ACCENT_SOFT, fg="#BAE6FD", font=theme.font(8, "bold"), padx=8, pady=2)
        self.header_badge.pack(side="left", padx=(10, 0))
        ttk.Button(header, text="＋ 新建实例", style="Tiny.TButton", command=self._new_form).pack(side="right")

        self.form_scroll = ScrollableFrame(form_card, bg=theme.PANEL)
        self.form_scroll.grid(row=1, column=0, sticky="nsew", padx=(6, 2), pady=(2, 2))
        self.fields_frame = self.form_scroll.inner

        footer = tk.Frame(form_card, bg=theme.PANEL)
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 11))
        self._form_message_label = tk.Label(
            footer,
            textvariable=self._form_message_var,
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(9),
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self._form_message_label.pack(fill="x", pady=(0, 7))
        buttons = tk.Frame(footer, bg=theme.PANEL)
        buttons.pack(fill="x")
        self.primary_button = ttk.Button(buttons, text="创建实例", style="Accent.TButton", command=self._on_primary)
        self.primary_button.pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="重置表单", style="Ghost.TButton", command=self._reset_form).pack(side="left", padx=(0, 8))
        self.delete_button = ttk.Button(buttons, text="删除实例", style="Danger.TButton", command=self._on_delete)
        self.delete_button.pack(side="right")

        preview_card = tk.Frame(right, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        preview_card.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        preview_card.grid_rowconfigure(2, weight=1)
        preview_card.grid_columnconfigure(0, weight=1)

        ph = tk.Frame(preview_card, bg=theme.PANEL)
        ph.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        tk.Label(ph, text="PyEcore 动态元模型与 EObject 预览", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        ttk.Button(ph, text="刷新预览", style="Tiny.TButton", command=self._update_preview).pack(side="right")

        self.lineage_label = tk.Label(
            preview_card,
            textvariable=self._lineage_var,
            bg=theme.PANEL_ALT,
            fg="#A5D8F5",
            font=theme.mono(8),
            anchor="w",
            justify="left",
            wraplength=860,
            padx=9,
            pady=6,
        )
        self.lineage_label.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))

        preview_wrap = tk.Frame(preview_card, bg=theme.PANEL)
        preview_wrap.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))
        preview_wrap.grid_rowconfigure(0, weight=1)
        preview_wrap.grid_columnconfigure(0, weight=1)
        self.preview_text = theme.make_readonly_text(preview_wrap, height=9, width=40, mono_font=True, wrap="word")
        self.preview_text.configure(bg="#0B1526")
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        preview_scroll = ttk.Scrollbar(preview_wrap, orient="vertical", command=self.preview_text.yview)
        preview_scroll.grid(row=0, column=1, sticky="ns")
        self.preview_text.configure(yscrollcommand=preview_scroll.set)

    # ------------------------------------------------------------------
    # Signature / refresh
    # ------------------------------------------------------------------
    def _data_signature(self) -> Any:
        classes = tuple(
            (c.id, c.name, c.parent_id, c.kind, c.agent_role, c.namespace, tuple((a.name, a.type, a.default) for a in c.attributes))
            for c in self.workspace.snapshot.classes
            if not c.is_builtin
        )
        instances = tuple(
            (i.id, i.class_id, tuple(sorted((k, str(v)) for k, v in i.values.items())))
            for i in self.workspace.snapshot.instances
        )
        return classes, instances

    def refresh(self, *, initial: bool = False, preferred_class: str | None = None) -> None:
        signature = self._data_signature()
        external_changed = self._last_signature is not None and signature != self._last_signature
        self._last_signature = signature
        custom_classes = [cls for cls in self.workspace.snapshot.classes if not cls.is_builtin]
        custom_ids = {cls.id for cls in custom_classes}
        stats = self.workspace.stats()
        self._stats_var.set(
            f"{stats['instances']} 个实例 · {stats['custom_classes']} 个可实例化类 · {stats['flows']} 条流程可消费实例"
        )
        self.class_count_label.configure(text=f"{len(custom_classes)} 个")

        # Rebuild class tree.
        self._syncing_classes = True
        try:
            self.class_tree.delete(*self.class_tree.get_children())
            for cls in custom_classes:
                count = len(self.workspace.instances_for_class(cls.id))
                tag = cls.kind if cls.kind != BFO_KIND else "bfo"
                self.class_tree.insert(
                    "",
                    "end",
                    iid=cls.id,
                    text=cls.name,
                    values=(short_kind(cls), str(count)),
                    tags=(tag,),
                )
        finally:
            self._syncing_classes = False

        target_class_id: str | None = None
        if preferred_class and preferred_class in custom_ids:
            target_class_id = preferred_class
        elif self.selected_class_id in custom_ids:
            target_class_id = self.selected_class_id
        elif "cls_order" in custom_ids:
            target_class_id = "cls_order"
        elif custom_classes:
            target_class_id = custom_classes[0].id

        if target_class_id is None:
            self.selected_class_id = None
            self.current_instance_id = None
            self._show_no_class_state()
            self._last_signature = self._data_signature()
            return

        # Preserve the current instance when possible, otherwise load the first one.
        preserve_instance = self.current_instance_id if (not initial and not external_changed) else None
        self._load_class(target_class_id, preferred_instance=preserve_instance)
        self._last_signature = self._data_signature()

    def _show_no_class_state(self) -> None:
        self._syncing_classes = True
        try:
            self.class_tree.selection_remove(*self.class_tree.selection())
        finally:
            self._syncing_classes = False
        self._syncing_instances = True
        try:
            self.instance_tree.delete(*self.instance_tree.get_children())
        finally:
            self._syncing_instances = False
        self.instance_count_label.configure(text="0 个")
        self._header_title_var.set("实例表单")
        self._header_badge_var.set("暂无自定义类")
        self._header_badge_var.set("暂无自定义类")
        self.primary_button.configure(state="disabled")
        self.delete_button.configure(state="disabled")
        self._form_message_var.set("请先在「本体类」页创建至少一个自定义类，再回到这里实例化。")
        if self._form_message_label:
            self._form_message_label.configure(fg=theme.MUTED)
        inner = self.fields_frame
        for child in inner.winfo_children():
            child.destroy()
        self._field_vars = {}
        self._field_types = {}
        tk.Label(
            inner,
            text="还没有可实例化的类。\n\n前往「本体类」页新建根类或子类，例如 Customer、Order、PricingService；保存后这里会自动出现对应的动态表单。",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(10),
            justify="left",
            wraplength=560,
            padx=14,
            pady=20,
            anchor="w",
        ).pack(fill="x")
        self._lineage_var.set("EClass 继承链：（无）")
        theme.set_text(
            self.preview_text,
            "暂无选中类。\n\nPyEcore 元模型中仍保留 36 个 BFO 2020 内置 EClass；创建自定义类并继承 BFO 父类后，即可在此预览动态 EType / EAttribute 与 EObject。",
            readonly=True,
        )

    # ------------------------------------------------------------------
    # Tree callbacks
    # ------------------------------------------------------------------
    def _sync_class_tree_selection(self, class_id: str | None) -> None:
        self._syncing_classes = True
        try:
            if class_id and self.class_tree.exists(class_id):
                self.class_tree.selection_set(class_id)
                self.class_tree.see(class_id)
            else:
                self.class_tree.selection_remove(*self.class_tree.selection())
        finally:
            self._syncing_classes = False

    def _sync_instance_tree_selection(self, instance_id: str | None) -> None:
        self._syncing_instances = True
        try:
            if instance_id and self.instance_tree.exists(instance_id):
                self.instance_tree.selection_set(instance_id)
                self.instance_tree.see(instance_id)
            else:
                self.instance_tree.selection_remove(*self.instance_tree.selection())
        finally:
            self._syncing_instances = False

    def _on_class_tree_select(self, _event: Any = None) -> None:
        if self._syncing_classes:
            return
        selection = self.class_tree.selection()
        if not selection:
            return
        class_id = selection[0]
        if class_id != self.selected_class_id:
            self._load_class(class_id)

    def _on_instance_tree_select(self, _event: Any = None) -> None:
        if self._syncing_instances:
            return
        selection = self.instance_tree.selection()
        if not selection:
            return
        instance_id = selection[0]
        if instance_id != self.current_instance_id:
            self._load_instance(instance_id)

    # ------------------------------------------------------------------
    # Loading classes / instances
    # ------------------------------------------------------------------
    def _refresh_instances_tree(self, *, select_id: str | None = None) -> None:
        self._syncing_instances = True
        try:
            self.instance_tree.delete(*self.instance_tree.get_children())
            instances = self.workspace.instances_for_class(self.selected_class_id or "")
            for inst in instances:
                summary = self._instance_summary(inst)
                self.instance_tree.insert("", "end", iid=inst.id, text=inst.id, values=(summary,), tags=("inst",))
            self.instance_count_label.configure(text=f"{len(instances)} 个")
            if select_id and self.instance_tree.exists(select_id):
                self.instance_tree.selection_set(select_id)
                self.instance_tree.see(select_id)
        finally:
            self._syncing_instances = False

    def _instance_summary(self, inst: InstanceSpec) -> str:
        values = inst.values
        for key in ("name", "customer_name", "product_name", "order_id", "title", "label", "code"):
            value = values.get(key)
            if value not in (None, ""):
                text = str(value)
                return text if len(text) <= 22 else text[:21] + "…"
        return "、".join(f"{k}={v}" for k, v in list(values.items())[:2]) or "（空实例）"

    def _load_class(self, class_id: str, *, preferred_instance: str | None = None) -> None:
        cls = self.workspace.class_by_id(class_id)
        if cls is None:
            self._show_no_class_state()
            return
        self.selected_class_id = class_id
        self._sync_class_tree_selection(class_id)
        self._refresh_instances_tree()
        instances = self.workspace.instances_for_class(class_id)
        if preferred_instance and any(i.id == preferred_instance for i in instances):
            self._load_instance(preferred_instance)
        elif instances:
            self._load_instance(instances[0].id)
        else:
            self._populate_form(new_instance=True)

    def _load_instance(self, instance_id: str) -> None:
        inst = self.workspace.instance_by_id(instance_id)
        if inst is None:
            self._populate_form(new_instance=True)
            return
        cls = self.workspace.class_by_id(inst.class_id)
        if cls is None:
            return
        self._populate_form(new_instance=False, instance=inst)
        self._sync_instance_tree_selection(instance_id)
        self._refresh_instances_tree(select_id=instance_id)

    def _new_form(self) -> None:
        if not self.selected_class_id:
            messagebox.showinfo("新建实例", "请先在左侧选择一个自定义类。", parent=self)
            return
        self._populate_form(new_instance=True)
        self._sync_instance_tree_selection(None)
        self._set_form_message("正在创建新实例：填写字段后点击「创建实例」。空字段将使用属性默认值。", kind="info")

    def _reset_form(self) -> None:
        if not self.selected_class_id:
            return
        if self.current_instance_id:
            inst = self.workspace.instance_by_id(self.current_instance_id)
            if inst is not None:
                self._populate_form(new_instance=False, instance=inst)
                self._set_form_message("已还原为已保存的实例数据。", kind="info")
                return
        self._new_form()

    def _populate_form(self, *, new_instance: bool, instance: InstanceSpec | None = None) -> None:
        cls = self.workspace.class_by_id(self.selected_class_id)
        if cls is None:
            return
        attrs = self.workspace.all_attributes(cls.id)
        self._loading_form = True
        try:
            self._field_vars = {}
            self._field_types = {}
            inner = self.fields_frame
            for child in inner.winfo_children():
                child.destroy()
            inner.grid_columnconfigure(0, weight=1, uniform="field")
            inner.grid_columnconfigure(1, weight=1, uniform="field")

            if new_instance or instance is None:
                self.current_instance_id = None
                values = {attr.name: attr.default for attr in attrs}
                self._header_title_var.set("新实例")
                self._header_badge_var.set(f"{cls.name} · {kind_label(cls.kind, cls.agent_role)}")
                self.primary_button.configure(text="创建实例", state="normal")
                self.delete_button.configure(state="disabled")
                self._set_form_message("正在创建新实例：填写字段后点击「创建实例」。空字段将使用属性默认值。", kind="info")
            else:
                self.current_instance_id = instance.id
                values = {**{attr.name: attr.default for attr in attrs}, **instance.values}
                self._header_title_var.set(f"编辑实例 · {instance.id}")
                self._header_badge_var.set(f"{cls.name} · {kind_label(cls.kind, cls.agent_role)}")
                self.primary_button.configure(text="保存修改", state="normal")
                self.delete_button.configure(state="normal")
                self._set_form_message(f"正在编辑实例「{instance.id}」：修改字段后点击「保存修改」，或点击「新建实例」创建另一条记录。", kind="info")

            if not attrs:
                tk.Label(
                    inner,
                    text=f"类「{cls.name}」尚未定义任何 EAttribute。\n\n无需填写字段，直接点击下方按钮即可创建一个空实例；如需业务字段，请到「本体类」页为该类添加属性。",
                    bg=theme.PANEL,
                    fg=theme.MUTED,
                    font=theme.font(10),
                    justify="left",
                    wraplength=560,
                    padx=14,
                    pady=22,
                    anchor="w",
                ).grid(row=0, column=0, columnspan=2, sticky="ew")
            else:
                ancestry_chain = self.workspace.ancestry(cls.id)
                for index, attr in enumerate(attrs):
                    owner = None
                    for chain_cls in reversed(ancestry_chain):
                        if any(a.name == attr.name for a in chain_cls.attributes):
                            owner = chain_cls
                            break
                    origin = "本类定义" if owner is None or owner.id == cls.id else f"继承自 {owner.name}"
                    self._build_field_card(inner, index, attr, values.get(attr.name, attr.default), origin)

            self._lineage_var.set(self._compose_lineage(cls))
        finally:
            self._loading_form = False
        self.form_scroll.canvas.yview_moveto(0.0)
        self.form_scroll.canvas.configure(scrollregion=(0, 0, 0, 0))
        self._schedule_preview(immediate=True)

    def _build_field_card(self, parent: tk.Misc, index: int, attr: AttributeSpec, value: Any, origin: str) -> None:
        card = tk.Frame(parent, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        row, col = divmod(index, 2)
        card.grid(row=row, column=col, sticky="ew", padx=(0, 8) if col == 0 else (8, 0), pady=(0, 8))
        top = tk.Frame(card, bg=theme.PANEL_ALT)
        top.pack(fill="x", padx=10, pady=(8, 3))
        tk.Label(top, text=attr.name, bg=theme.PANEL_ALT, fg=theme.TEXT, font=theme.mono(10, "bold")).pack(side="left")
        type_color = {"str": "#7DD3FC", "int": "#FBBF24", "float": "#FBBF24", "bool": "#34D399"}.get(attr.type, theme.ACCENT)
        tk.Label(
            top,
            text=attr.type,
            bg=theme.blend(type_color, theme.PANEL_ALT, 0.18),
            fg=type_color,
            font=theme.mono(8, "bold"),
            padx=6,
            pady=1,
        ).pack(side="right")
        display_value = format_default(value)
        var = tk.StringVar(value=display_value)
        self._field_vars[attr.name] = var
        self._field_types[attr.name] = attr.type
        if attr.type == "bool":
            widget: tk.Misc = ttk.Combobox(card, textvariable=var, values=("True", "False"), state="readonly")
        else:
            widget = ttk.Entry(card, textvariable=var)
        widget.pack(fill="x", padx=10, pady=(0, 4))
        tk.Label(card, text=origin, bg=theme.PANEL_ALT, fg=theme.MUTED, font=theme.font(8), anchor="w").pack(
            fill="x", padx=10, pady=(0, 7)
        )
        var.trace_add("write", lambda *_: self._on_field_changed())

    def _collect_raw_values(self) -> dict[str, Any]:
        return {name: var.get() for name, var in self._field_vars.items()}

    def _set_form_message(self, text: str, *, kind: str = "info") -> None:
        self._form_message_var.set(text)
        if self._form_message_label is not None:
            color = {"error": theme.DANGER, "success": theme.SUCCESS, "info": theme.MUTED}.get(kind, theme.MUTED)
            self._form_message_label.configure(fg=color)

    # ------------------------------------------------------------------
    # Primary actions
    # ------------------------------------------------------------------
    def _on_primary(self) -> None:
        if not self.selected_class_id:
            return
        cls = self.workspace.class_by_id(self.selected_class_id)
        if cls is None:
            return
        raw = self._collect_raw_values()
        try:
            if self.current_instance_id is None:
                created = self.workspace.instantiate(cls.id, raw)
                message = f"已创建实例 {created.id}：PyEcore EObject 校验通过并写入工作区。"
                self._refresh_instances_tree(select_id=created.id)
                self._load_instance(created.id)
                self._set_form_message(message, kind="success")
                self.app.notify_change("instances")
                self.app.set_status(f"已创建 {cls.name} 实例 {created.id}，数据已自动保存。")
            else:
                instance_id = self.current_instance_id
                updated = self.workspace.update_instance(instance_id, raw)
                self._refresh_instances_tree(select_id=instance_id)
                self._load_instance(instance_id)
                self._set_form_message(f"已保存实例 {updated.id} 的修改。", kind="success")
                self.app.notify_change("instances")
                self.app.set_status(f"已更新实例 {updated.id}，数据已自动保存。")
        except Exception as exc:  # noqa: BLE001
            self._set_form_message(f"校验未通过：{exc}", kind="error")
            messagebox.showerror("实例校验失败", str(exc), parent=self)
            self.app.set_status(f"实例操作失败：{exc}", kind="error")

    def _on_delete(self) -> None:
        if not self.current_instance_id:
            return
        inst = self.workspace.instance_by_id(self.current_instance_id)
        if inst is None:
            return
        cls = self.workspace.class_by_id(inst.class_id)
        cls_name = cls.name if cls else inst.class_id
        if not messagebox.askyesno(
            "删除实例",
            f"确定删除 {cls_name} 的实例「{inst.id}」吗？\n引用该实例的流程（如仓库读取、智能体上下文）在运行时可能失败。",
            parent=self,
        ):
            return
        class_id = inst.class_id
        instance_id = inst.id
        try:
            self.workspace.delete_instance(instance_id)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("删除失败", str(exc), parent=self)
            return
        self.selected_class_id = class_id
        self.current_instance_id = None
        self._load_class(class_id)
        self._set_form_message(f"已删除实例 {instance_id}。", kind="success")
        self.app.notify_change("instances")
        self.app.set_status(f"已删除实例 {instance_id}。")

    # ------------------------------------------------------------------
    # Live PyEcore preview
    # ------------------------------------------------------------------
    def _on_field_changed(self) -> None:
        if self._loading_form:
            return
        self._schedule_preview()

    def destroy(self) -> None:
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except Exception:
                pass
            self._preview_after_id = None
        super().destroy()

    def _schedule_preview(self, *, immediate: bool = False) -> None:
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except Exception:
                pass
            self._preview_after_id = None
        if immediate:
            self._update_preview()
        else:
            self._preview_after_id = self.after(220, self._update_preview)

    def _compose_lineage(self, cls: ClassSpec) -> str:
        mro = self.workspace.runtime.mro_python_names(cls.id)
        bfo_chain = bfo_ancestry(self.workspace.snapshot.classes, cls.id)
        py_chain = " → ".join(mro)
        bfo_text = " → ".join(f"{c.bfo_id} {c.name}" for c in bfo_chain) if bfo_chain else "（未继承 BFO 类）"
        return f"EClass 继承链：{py_chain}\nBFO 2020 祖先：{bfo_text}"

    def _update_preview(self) -> None:
        self._preview_after_id = None
        cls = self.workspace.class_by_id(self.selected_class_id)
        if cls is None:
            return
        attrs = self.workspace.all_attributes(cls.id)
        py_name = self.workspace.runtime.python_name_for(cls.id)
        raw = self._collect_raw_values()
        lines: list[str] = []
        lines.append(f"EClass        : {py_name}  (eSuperTypes → {self.workspace.runtime.python_name_for(cls.parent_id) if cls.parent_id else '—'})")
        lines.append(f"元模型        : EPackage 'ontologyflow' · {len(self.workspace.snapshot.classes)} 个 EClass · {self.workspace.runtime.describe()['eattributes']} 个自身 EAttribute")
        lines.append(f"实例状态      : {self.current_instance_id or '（新实例，尚未写入工作区）'}")
        lines.append(f"EAttribute 数 : {len(attrs)}（含继承）")
        try:
            eobject = self.workspace.runtime.instantiate(cls.id, raw)
        except Exception as exc:  # noqa: BLE001
            lines.append("")
            lines.append("✗ PyEcore 校验未通过：")
            lines.append(f"  {exc}")
            lines.append("")
            lines.append("请修正红色提示中的字段；例如 int / float 字段必须是数字，bool 字段必须是 True 或 False。")
            theme.set_text(self.preview_text, "\n".join(lines), readonly=True)
            return

        coerced = {attr.name: getattr(eobject, attr.name) for attr in attrs}
        lines.append("")
        lines.append("EObject 字段预览（PyEcore 动态 EClass 实例）：")
        if not attrs:
            lines.append("  （该类没有 EAttribute）")
        for attr in attrs:
            value = coerced[attr.name]
            ecore_type = _ECORE_TYPE_NAMES.get(attr.type, "EString")
            lines.append(f"  {attr.name:<18} {ecore_type:<8} = {value!r}")
        lines.append("")
        lines.append("EObject（由 eclass() 创建并通过 setattr 写入 EAttribute）：")
        lines.append("  " + self._eobject_repr(py_name, attrs, coerced))
        lines.append("")
        lines.append("✓ 校验通过：该 EObject 可安全写入工作区，并可被仓储 / 服务 / 智能体 / 流程消费。")
        theme.set_text(self.preview_text, "\n".join(lines), readonly=True)

    def _eobject_repr(self, py_name: str, attrs: list[AttributeSpec], values: dict[str, Any]) -> str:
        if not attrs:
            return f"{py_name}()"
        parts = [f"{a.name}={values[a.name]!r}" for a in attrs]
        return f"{py_name}(" + ", ".join(parts) + ")"

    # ------------------------------------------------------------------
    # App integration
    # ------------------------------------------------------------------
    def on_workspace_changed(self, source: str) -> None:
        if source == "instances":
            return
        if self._data_signature() != self._last_signature:
            self.refresh()

    def on_show(self) -> None:
        if self._data_signature() != self._last_signature:
            self.refresh()

"""Agents tab: inspect Pydantic AI tools and run ontology agents asynchronously."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from ontologyflow.core.permissions import (
    AGENT,
    BFO_KIND,
    CALLER_LABELS,
    KINDS,
    allowed_targets,
    class_permission_key,
    denied_targets,
    kind_label,
)
from ontologyflow.gui import theme
from ontologyflow.gui.ai_settings import AISettingsDialog
from ontologyflow.gui.widgets import make_tree

DEFAULT_TASK = "评估订单 ORD-2026-001 的信用风险，并给出是否批准的建议。"
DEFAULT_CONTEXT = {
    "instance_id": "order_001",
    "order_id": "ORD-2026-001",
    "customer_name": "华星科技",
    "customer_level": "VIP",
    "product_name": "工业传感器",
    "price": 680.0,
    "quantity": 12,
    "credit_limit": 50000.0,
    "total": 6936.0,
}

_KIND_SHORT = {
    "domain_model": "领域模型",
    "repository": "仓储",
    "service": "服务",
    "boss_view": "老板视图",
    "employee_view": "员工视图",
    "agent:worker": "执行智能体",
    "agent:decision_maker": "决策智能体",
}


def _clear_children(widget: tk.Misc) -> None:
    for child in widget.winfo_children():
        child.destroy()


class AgentsTab(tk.Frame):
    def __init__(self, parent: tk.Misc, app: Any):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        self.workspace = app.workspace
        self.agent_runtime = app.agent_runtime
        self.selected_agent_id: str | None = None
        self._syncing_agents = False
        self._syncing_instances = False
        self._running = False
        self._run_token = 0
        self._event_queue: queue.Queue[tuple[Any, ...]] = queue.Queue()
        self._descriptors: list[Any] = []
        self._instance_display_to_id: dict[str, str] = {}
        self._id_to_instance_display: dict[str, str] = {}

        self._model_var = tk.StringVar(value="")
        self._agent_count_var = tk.StringVar(value="")
        self._preview_title_var = tk.StringVar(value="权限与工具预览")
        self._preview_badge_var = tk.StringVar(value="未选择智能体")
        self._caller_var = tk.StringVar(value="")
        self._allowed_var = tk.StringVar(value="")
        self._denied_var = tk.StringVar(value="")
        self._tool_count_var = tk.StringVar(value="0 个工具")
        self._instance_var = tk.StringVar(value="")
        self._run_status_var = tk.StringVar(value="就绪")
        self._decision_var = tk.StringVar(value="—")
        self._confidence_var = tk.StringVar(value="")
        self._reason_var = tk.StringVar(value="运行后可在此查看结构化决策结果。")
        self._result_meta_var = tk.StringVar(value="")
        self._model_badge: tk.Label | None = None
        self._decision_badge: tk.Label | None = None
        self._run_status_label: tk.Label | None = None
        self._reason_label: tk.Label | None = None

        self._build_ui()
        self.refresh_agents(initial=True)
        self._refresh_instances()
        self._refresh_model_badge()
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
        toolbar.grid_columnconfigure(1, weight=1)
        title_box = tk.Frame(toolbar, bg=theme.BG)
        title_box.grid(row=0, column=0, sticky="w")
        tk.Label(title_box, text="智能体", bg=theme.BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(side="left")
        tk.Label(
            title_box,
            text="实时生成 Pydantic AI Agent 与权限内工具，支持离线 FunctionModel 与真实 LLM",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))
        self._model_badge = tk.Label(
            toolbar,
            textvariable=self._model_var,
            bg=theme.SUCCESS_BG,
            fg=theme.SUCCESS,
            font=theme.font(9, "bold"),
            padx=10,
            pady=3,
        )
        self._model_badge.grid(row=0, column=1, sticky="e")
        self.ai_settings_button = ttk.Button(
            toolbar, text="AI 设置", style="Ghost.TButton", command=self._open_ai_settings
        )
        self.ai_settings_button.grid(row=0, column=2, sticky="e", padx=(8, 0))

        content = tk.Frame(self, bg=theme.BG)
        content.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=0, minsize=440)
        content.grid_columnconfigure(1, weight=1)

        left = tk.Frame(content, bg=theme.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_rowconfigure(0, weight=0, minsize=190)
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)
        self._build_agent_list(left)
        self._build_preview_panel(left)
        self._build_right(content)

    def _build_agent_list(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)
        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        tk.Label(header, text="智能体类（agent）", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(header, textvariable=self._agent_count_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8)).pack(
            side="right", pady=(3, 0)
        )
        wrap, self.agent_tree = make_tree(
            card,
            [("role", "角色", 76, "w"), ("tools", "工具数", 52, "center"), ("status", "权限键", 118, "w")],
            show="tree headings",
            height=5,
            tree_column=("智能体名称", 150, "w"),
        )
        wrap.grid(row=1, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))
        self.agent_tree.tag_configure("worker", foreground="#FDA4AF")
        self.agent_tree.tag_configure("decision", foreground="#FBBF24")
        self.agent_tree.bind("<<TreeviewSelect>>", self._on_agent_select)

    def _build_preview_panel(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=1, column=0, sticky="nsew")
        card.grid_rowconfigure(2, weight=1)
        card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        tk.Label(header, textvariable=self._preview_title_var, bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(
            side="left"
        )
        self._preview_badge_label = tk.Label(
            header,
            textvariable=self._preview_badge_var,
            bg=theme.ACCENT_SOFT,
            fg="#BAE6FD",
            font=theme.font(8, "bold"),
            padx=8,
            pady=2,
        )
        self._preview_badge_label.pack(side="right")

        info = tk.Frame(card, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        info.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        info.grid_columnconfigure(1, weight=1)
        rows = (
            ("权限键", self._caller_var, "#BAE6FD"),
            ("可调用类型", self._allowed_var, theme.SUCCESS),
            ("禁止调用", self._denied_var, theme.DANGER),
        )
        for index, (label, var, color) in enumerate(rows):
            tk.Label(info, text=label, bg=theme.PANEL_ALT, fg=theme.MUTED, font=theme.font(8), anchor="nw").grid(
                row=index, column=0, sticky="nw", padx=(9, 8), pady=(6 if index == 0 else 2, 0)
            )
            tk.Label(
                info,
                textvariable=var,
                bg=theme.PANEL_ALT,
                fg=color,
                font=theme.font(8),
                anchor="w",
                justify="left",
                wraplength=300,
            ).grid(row=index, column=1, sticky="ew", padx=(0, 9), pady=(6 if index == 0 else 2, 0))
        tk.Frame(info, bg=theme.PANEL_ALT, height=6).grid(row=3, column=0)

        tools_header = tk.Frame(card, bg=theme.PANEL)
        tools_header.grid(row=2, column=0, sticky="new", padx=12)
        tk.Label(tools_header, text="暴露给该智能体的 Pydantic AI 工具", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9)).pack(
            side="left"
        )
        tk.Label(tools_header, textvariable=self._tool_count_var, bg=theme.PANEL, fg=theme.ACCENT, font=theme.font(8, "bold")).pack(
            side="right"
        )
        self._tools_header = tools_header

        tools_wrap, self.tools_tree = make_tree(
            card,
            [("target", "目标类", 105, "w"), ("kind", "类型", 68, "w"), ("op", "操作", 44, "w")],
            show="tree headings",
            height=9,
            tree_column=("Pydantic AI 工具名", 170, "w"),
        )
        tools_wrap.grid(row=3, column=0, sticky="nsew", padx=(8, 6), pady=(2, 8))
        self._tools_wrap = tools_wrap
        self.tools_tree.tag_configure("worker", foreground="#FDA4AF")
        self.tools_tree.tag_configure("decision", foreground="#FBBF24")

        # row 2 used by a header and row 3 by tree; adjust weights via grid config.
        card.grid_rowconfigure(2, weight=0)
        card.grid_rowconfigure(3, weight=1)

    def _build_right(self, parent: tk.Misc) -> None:
        right = tk.Frame(parent, bg=theme.BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=5, minsize=320)
        right.grid_rowconfigure(1, weight=4, minsize=250)
        right.grid_columnconfigure(0, weight=1)

        self._build_run_card(right)
        self._build_result_card(right)

    def _build_run_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_rowconfigure(2, weight=1)
        card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(9, 4))
        tk.Label(header, text="运行智能体（Pydantic AI）", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(
            side="left"
        )
        tk.Label(
            header,
            text="真实 Agent + 权限校验工具调用循环",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
        ).pack(side="left", padx=(8, 0))
        self._run_status_label = tk.Label(
            header, textvariable=self._run_status_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9, "bold")
        )
        self._run_status_label.pack(side="right")

        loader_row = tk.Frame(card, bg=theme.PANEL)
        loader_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 5))
        loader_row.grid_columnconfigure(1, weight=1)
        tk.Label(loader_row, text="从实例载入上下文", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9)).grid(
            row=0, column=0, sticky="w"
        )
        self.instance_combo = ttk.Combobox(loader_row, textvariable=self._instance_var, state="readonly", width=34)
        self.instance_combo.grid(row=0, column=1, sticky="ew", padx=(8, 6))
        ttk.Button(loader_row, text="载入", style="Tiny.TButton", command=self._load_selected_instance).grid(
            row=0, column=2
        )
        ttk.Button(loader_row, text="清空上下文", style="Tiny.TButton", command=lambda: self._set_context({})).grid(
            row=0, column=3, padx=(6, 0)
        )

        editor_row = tk.Frame(card, bg=theme.PANEL)
        editor_row.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 4))
        editor_row.grid_rowconfigure(0, weight=1)
        editor_row.grid_columnconfigure(0, weight=1, uniform="edit")
        editor_row.grid_columnconfigure(1, weight=1, uniform="edit")

        task_box = tk.Frame(editor_row, bg=theme.PANEL)
        task_box.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        task_box.grid_rowconfigure(1, weight=1)
        task_box.grid_columnconfigure(0, weight=1)
        tk.Label(task_box, text="任务描述（传给 Agent 的 prompt）", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8), anchor="w").grid(
            row=0, column=0, sticky="ew", pady=(0, 3)
        )
        self.task_text = theme.text_widget(task_box, height=5, width=28, wrap="word")
        self.task_text.insert("1.0", DEFAULT_TASK)
        self.task_text.grid(row=1, column=0, sticky="nsew")

        context_box = tk.Frame(editor_row, bg=theme.PANEL)
        context_box.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        context_box.grid_rowconfigure(1, weight=1)
        context_box.grid_columnconfigure(0, weight=1)
        tk.Label(context_box, text="上下文 JSON（payload，传给模型与工具）", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8), anchor="w").grid(
            row=0, column=0, sticky="ew", pady=(0, 3)
        )
        self.context_text = theme.text_widget(context_box, height=5, width=28, mono_font=True, wrap="word")
        self._set_context(DEFAULT_CONTEXT)
        self.context_text.grid(row=1, column=0, sticky="nsew")

        actions = tk.Frame(card, bg=theme.PANEL)
        actions.grid(row=3, column=0, sticky="ew", padx=12, pady=(2, 10))
        self.run_button = ttk.Button(actions, text="▶ 运行智能体", style="Accent.TButton", command=self._on_run)
        self.run_button.pack(side="left")
        ttk.Button(actions, text="恢复默认任务与上下文", style="Ghost.TButton", command=self._reset_inputs).pack(
            side="left", padx=(8, 0)
        )
        tk.Label(
            actions,
            text="点击右上角「AI 设置」可接入真实大模型；离线模式使用 Pydantic AI FunctionModel，无需 API Key。",
            bg=theme.PANEL,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
        ).pack(side="right", pady=(3, 0))

    def _build_result_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        card.grid_rowconfigure(2, weight=1)
        card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(9, 4))
        tk.Label(header, text="AgentDecision 结果与工具调用追踪", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(
            side="left"
        )
        self._decision_badge = tk.Label(
            header,
            textvariable=self._decision_var,
            bg=theme.PANEL_ALT,
            fg=theme.MUTED,
            font=theme.font(10, "bold"),
            padx=10,
            pady=2,
        )
        self._decision_badge.pack(side="right")
        self._confidence_label = tk.Label(
            header, textvariable=self._confidence_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8)
        )
        self._confidence_label.pack(side="right", padx=(0, 8), pady=(3, 0))

        summary = tk.Frame(card, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        summary.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 7))
        self._reason_label = tk.Label(
            summary,
            textvariable=self._reason_var,
            bg=theme.PANEL_ALT,
            fg=theme.TEXT_SOFT,
            font=theme.font(9),
            anchor="w",
            justify="left",
            wraplength=800,
        )
        self._reason_label.pack(fill="x", padx=10, pady=(6, 2))
        tk.Label(
            summary,
            textvariable=self._result_meta_var,
            bg=theme.PANEL_ALT,
            fg=theme.MUTED,
            font=theme.font(8),
            anchor="w",
            justify="left",
            wraplength=800,
        ).pack(fill="x", padx=10, pady=(0, 6))

        body = tk.Frame(card, bg=theme.PANEL)
        body.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=5)
        body.grid_columnconfigure(1, weight=4)

        trace_wrap, self.trace_tree = make_tree(
            body,
            [
                ("step", "#", 30, "center"),
                ("tools", "Pydantic AI 工具名", 168, "w"),
                ("target", "目标", 116, "w"),
                ("status", "状态", 48, "center"),
                ("ms", "ms", 54, "e"),
            ],
            show="headings",
            height=5,
        )
        trace_wrap.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.trace_tree.tag_configure("ok", foreground=theme.SUCCESS)
        self.trace_tree.tag_configure("fail", foreground=theme.DANGER)

        raw_wrap = tk.Frame(body, bg=theme.PANEL)
        raw_wrap.grid(row=0, column=1, sticky="nsew")
        raw_wrap.grid_rowconfigure(0, weight=1)
        raw_wrap.grid_columnconfigure(0, weight=1)
        self.raw_text = theme.make_readonly_text(raw_wrap, height=6, width=32, mono_font=True, wrap="word")
        self.raw_text.configure(bg="#0B1526")
        self.raw_text.grid(row=0, column=0, sticky="nsew")
        raw_scroll = ttk.Scrollbar(raw_wrap, orient="vertical", command=self.raw_text.yview)
        raw_scroll.grid(row=0, column=1, sticky="ns")
        self.raw_text.configure(yscrollcommand=raw_scroll.set)
        theme.set_text(self.raw_text, "尚未运行智能体。", readonly=True)

    # ------------------------------------------------------------------
    # Model / preview refresh
    # ------------------------------------------------------------------
    def _refresh_model_badge(self) -> None:
        status = self.agent_runtime.ai_status()
        text = str(status.get("description") or self.agent_runtime.model_description())
        if not status.get("offline") and not status.get("ready", True):
            text += " · 缺少有效 API Key，请点 AI 设置"
        self._model_var.set(text)
        if self._model_badge is not None:
            if status.get("offline"):
                bg, fg = theme.SUCCESS_BG, theme.SUCCESS
            elif not status.get("ready", True):
                bg, fg = theme.DANGER_BG, theme.DANGER
            else:
                bg, fg = theme.WARNING_BG, theme.WARNING
            self._model_badge.configure(bg=bg, fg=fg)

    def _open_ai_settings(self) -> None:
        AISettingsDialog(self, self.app, on_saved=self._on_ai_settings_saved)

    def _on_ai_settings_saved(self, status: dict[str, Any]) -> None:
        self._refresh_model_badge()
        self.refresh_agents(preferred=self.selected_agent_id)
        if status.get("offline"):
            self.app.set_status("已切换为离线 FunctionModel，模型配置已保存到数据库。")
        else:
            self.app.set_status(
                f"已启用真实 AI 模型：{status.get('spec')}（{status.get('provider_label', '')}），"
                "点击「运行智能体」即可通过 Pydantic AI 调用。"
            )

    def _agent_classes(self) -> list[Any]:
        return [cls for cls in self.workspace.snapshot.classes if not cls.is_bfo and cls.kind == AGENT]

    def refresh_agents(self, *, initial: bool = False, preferred: str | None = None) -> None:
        agents = self._agent_classes()
        self._agent_count_var.set(f"{len(agents)} 个")
        self._syncing_agents = True
        try:
            self.agent_tree.delete(*self.agent_tree.get_children())
            for cls in agents:
                preview = self.agent_runtime.preview(cls)
                role_text = "决策型" if cls.agent_role == "decision_maker" else "执行型"
                key = class_permission_key(cls)
                tag = "decision" if cls.agent_role == "decision_maker" else "worker"
                self.agent_tree.insert(
                    "",
                    "end",
                    iid=cls.id,
                    text=cls.name,
                    values=(role_text, str(preview["tool_count"]), key),
                    tags=(tag,),
                )
        finally:
            self._syncing_agents = False

        ids = {cls.id for cls in agents}
        target: str | None = None
        if preferred and preferred in ids:
            target = preferred
        elif self.selected_agent_id in ids:
            target = self.selected_agent_id
        elif "cls_risk_agent" in ids:
            target = "cls_risk_agent"
        elif agents:
            target = agents[0].id

        if target is None:
            self.selected_agent_id = None
            self._select_agent(None)
            return
        self._select_agent(target, sync_tree=True, refresh_preview=False)
        self._render_preview()

    def _sync_agent_selection(self, agent_id: str | None) -> None:
        self._syncing_agents = True
        try:
            if agent_id and self.agent_tree.exists(agent_id):
                self.agent_tree.selection_set(agent_id)
                self.agent_tree.see(agent_id)
            else:
                self.agent_tree.selection_remove(*self.agent_tree.selection())
        finally:
            self._syncing_agents = False

    def _select_agent(self, agent_id: str | None, *, sync_tree: bool = False, refresh_preview: bool = True) -> None:
        if agent_id is not None and self.workspace.class_by_id(agent_id) is None:
            agent_id = None
        self.selected_agent_id = agent_id
        if sync_tree:
            self._sync_agent_selection(agent_id)
        if not refresh_preview:
            return
        self._render_preview()

    def _render_preview(self) -> None:
        self.tools_tree.delete(*self.tools_tree.get_children())
        self._descriptors = []
        cls = self.workspace.class_by_id(self.selected_agent_id)
        if cls is None or cls.is_bfo or cls.kind != AGENT:
            self._preview_title_var.set("权限与工具预览")
            self._preview_badge_var.set("未选择智能体")
            self._caller_var.set("—")
            self._allowed_var.set("—")
            self._denied_var.set("—")
            self._tool_count_var.set("0 个工具")
            self.run_button.configure(state="disabled")
            if not self._agent_classes():
                self._set_result_empty_hint("还没有智能体类：请到「本体类」页新建自定义类，把架构类型设为智能体，并选择执行型或决策型。")
            else:
                self._set_result_empty_hint("请在左上角选择一个智能体类。")
            return
        self.run_button.configure(state="disabled" if self._running else "normal")
        preview = self.agent_runtime.preview(cls)
        descriptors = preview["tools"]
        self._descriptors = descriptors
        role_text = "决策型 · 通过老板视图对话" if cls.agent_role == "decision_maker" else "执行型 · 可被服务 / 领域模型 / 智能体调用"
        self._preview_title_var.set(f"{cls.name} 的权限与工具")
        self._preview_badge_var.set(role_text)
        caller_key = preview["caller_key"]
        self._preview_badge_label.configure(
            bg=theme.blend(theme.WARNING if cls.agent_role == "decision_maker" else theme.ACCENT, theme.PANEL, 0.2),
            fg=theme.WARNING if cls.agent_role == "decision_maker" else theme.ACCENT,
        )
        self._caller_var.set(f"{caller_key}（{CALLER_LABELS.get(caller_key, caller_key)}）")
        allowed = "、".join(preview["allowed_target_keys"]) or "（无）"
        denied_keys = [CALLER_LABELS.get(key, key) for key in denied_targets(caller_key)]
        denied = "、".join(denied_keys) if denied_keys else "（无）"
        self._allowed_var.set(allowed)
        self._denied_var.set(denied)
        self._tool_count_var.set(f"{preview['tool_count']} 个工具")

        for index, desc in enumerate(descriptors, start=1):
            tag = ""
            if desc.kind == AGENT:
                tag = "decision" if desc.callee_role == "decision_maker" else "worker"
            self.tools_tree.insert(
                "",
                "end",
                iid=f"tool_{index}",
                text=desc.name,
                values=(desc.class_name, _KIND_SHORT.get(desc.callee_key, kind_label(desc.kind, desc.callee_role)), desc.operation),
                tags=(tag,) if tag else (),
            )

    def _set_result_empty_hint(self, text: str) -> None:
        self._decision_var.set("—")
        self._confidence_var.set("")
        if self._decision_badge is not None:
            self._decision_badge.configure(bg=theme.PANEL_ALT, fg=theme.MUTED)
        self._reason_var.set(text)
        self._result_meta_var.set("")
        self.trace_tree.delete(*self.trace_tree.get_children())
        theme.set_text(self.raw_text, "尚未运行智能体。", readonly=True)

    # ------------------------------------------------------------------
    # Instance context loader
    # ------------------------------------------------------------------
    def _refresh_instances(self) -> None:
        self._instance_display_to_id = {}
        self._id_to_instance_display = {}
        displays: list[str] = []
        for inst in self.workspace.snapshot.instances:
            label = self.workspace.label_for_instance(inst)
            display = f"{inst.id} · {label}"
            suffix = 2
            unique = display
            while unique in self._instance_display_to_id:
                unique = f"{display} ({suffix})"
                suffix += 1
            self._instance_display_to_id[unique] = inst.id
            self._id_to_instance_display[inst.id] = unique
            displays.append(unique)
        self._syncing_instances = True
        try:
            self.instance_combo.configure(values=displays)
            current = self._instance_display_to_id.get(self._instance_var.get())
            if current is None:
                default_id = "order_001" if "order_001" in self._id_to_instance_display else (self.workspace.snapshot.instances[0].id if self.workspace.snapshot.instances else None)
                self._instance_var.set(self._id_to_instance_display.get(default_id or "", ""))
            else:
                self._instance_var.set(self._id_to_instance_display.get(current, ""))
        finally:
            self._syncing_instances = False

    def _load_selected_instance(self) -> None:
        instance_id = self._instance_display_to_id.get(self._instance_var.get())
        if instance_id is None:
            if not self.workspace.snapshot.instances:
                messagebox.showinfo("载入实例", "当前工作区还没有实例，请先到「实例」页创建。", parent=self)
                return
            messagebox.showinfo("载入实例", "请先在下拉框中选择一个实例。", parent=self)
            return
        inst = self.workspace.instance_by_id(instance_id)
        if inst is None:
            return
        payload: dict[str, Any] = dict(inst.values)
        payload["instance_id"] = inst.id
        cls = self.workspace.class_by_id(inst.class_id)
        if cls is not None:
            payload.setdefault("class_name", cls.name)
        self._set_context(payload)
        self.app.set_status(f"已将实例 {inst.id} 的数据载入智能体上下文。")

    def _set_context(self, payload: dict[str, Any]) -> None:
        theme.set_text(self.context_text, json.dumps(payload, ensure_ascii=False, indent=2))

    def _reset_inputs(self) -> None:
        theme.set_text(self.task_text, DEFAULT_TASK)
        self._set_context(DEFAULT_CONTEXT)

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------
    def _set_run_status(self, text: str, kind: str = "muted") -> None:
        self._run_status_var.set(text)
        if self._run_status_label is not None:
            color = {
                "success": theme.SUCCESS,
                "error": theme.DANGER,
                "warning": theme.WARNING,
                "info": theme.ACCENT,
            }.get(kind, theme.MUTED)
            self._run_status_label.configure(fg=color)

    def _parse_context(self) -> dict[str, Any]:
        text = self.context_text.get("1.0", "end").strip()
        if not text:
            return {}
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"上下文 JSON 不合法：第 {exc.lineno} 行第 {exc.colno} 列，{exc.msg}") from exc
        if not isinstance(value, dict):
            raise ValueError("上下文必须是 JSON 对象（形如 {...}）。")
        return value

    def _on_agent_select(self, _event: Any = None) -> None:
        if self._syncing_agents:
            return
        selection = self.agent_tree.selection()
        if not selection:
            return
        agent_id = selection[0]
        if agent_id != self.selected_agent_id:
            self._select_agent(agent_id)

    def _on_run(self) -> None:
        if self._running:
            return
        cls = self.workspace.class_by_id(self.selected_agent_id)
        if cls is None or cls.is_bfo or cls.kind != AGENT:
            messagebox.showinfo("运行智能体", "请先在左上角选择一个智能体类。", parent=self)
            return
        task = self.task_text.get("1.0", "end").strip()
        if not task:
            messagebox.showerror("运行智能体", "任务描述不能为空。", parent=self)
            return
        try:
            payload = self._parse_context()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("上下文 JSON 无效", str(exc), parent=self)
            self.app.set_status(f"上下文 JSON 无效：{exc}", kind="error")
            return
        self._run_token += 1
        token = self._run_token
        self._running = True
        self.run_button.configure(state="disabled", text="运行中…")
        self._set_run_status("运行中…", "warning")
        self._decision_var.set("运行中")
        self._confidence_var.set("")
        if self._decision_badge is not None:
            self._decision_badge.configure(bg=theme.WARNING_BG, fg=theme.WARNING)
        self._reason_var.set(f"正在通过 Pydantic AI 运行 {cls.name}，并执行权限内工具调用循环…")
        self._result_meta_var.set("")
        self.trace_tree.delete(*self.trace_tree.get_children())
        theme.set_text(self.raw_text, "运行中…", readonly=True)
        self.app.set_status(f"正在运行智能体「{cls.name}」（{self.agent_runtime.model_description()}）…")
        agent_class = cls

        def worker() -> None:
            try:
                result = asyncio.run(self.agent_runtime.run(agent_class, task, payload))
            except Exception as exc:  # noqa: BLE001
                self._event_queue.put(("error", token, f"{type(exc).__name__}: {exc}"))
                return
            self._event_queue.put(("done", token, result))

        threading.Thread(target=worker, name=f"agent-{cls.id}", daemon=True).start()

    def _drain_worker_events(self) -> None:
        try:
            while True:
                message = self._event_queue.get_nowait()
                kind = message[0]
                if kind == "done":
                    _, token, result = message
                    self._on_run_complete(token, result)
                elif kind == "error":
                    _, token, error = message
                    self._on_run_failed(token, error)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self._drain_after_id = self.after(40, self._drain_worker_events)

    def _finish_run(self) -> None:
        self._running = False
        if self.workspace.class_by_id(self.selected_agent_id) is not None:
            self.run_button.configure(state="normal", text="▶ 运行智能体")
        else:
            self.run_button.configure(state="disabled", text="▶ 运行智能体")

    def _on_run_failed(self, token: int, error: str) -> None:
        if token != self._run_token:
            return
        self._finish_run()
        self._set_run_status("✗ 失败", "error")
        self._decision_var.set("失败")
        if self._decision_badge is not None:
            self._decision_badge.configure(bg=theme.DANGER_BG, fg=theme.DANGER)
        self._reason_var.set(error)
        self._result_meta_var.set("")
        theme.set_text(self.raw_text, error, readonly=True)
        self.app.set_status(f"智能体运行失败：{error}", kind="error")
        messagebox.showerror("智能体运行失败", error, parent=self)

    def _on_run_complete(self, token: int, result: dict[str, Any]) -> None:
        if token != self._run_token:
            return
        self._finish_run()
        decision = str(result.get("decision", ""))
        confidence = float(result.get("confidence", 0.0) or 0.0)
        reason = str(result.get("reason", ""))
        self._decision_var.set(decision or "（空）")
        self._confidence_var.set(f"置信度 {confidence:.0%}")
        decision_lower = decision.lower()
        if decision_lower in {"approved", "acknowledged", "approve", "ok", "pass"}:
            bg, fg = theme.SUCCESS_BG, theme.SUCCESS
        elif decision_lower in {"rejected", "reject", "denied", "blocked"}:
            bg, fg = theme.DANGER_BG, theme.DANGER
        else:
            bg, fg = theme.WARNING_BG, theme.WARNING
        if self._decision_badge is not None:
            self._decision_badge.configure(bg=bg, fg=fg)
        self._reason_var.set(reason or "（模型未返回原因）")
        called = result.get("called_tools") or []
        role_label = "决策型（通过老板视图，可调用全部工具）" if result.get("role") == "decision_maker" else "执行型"
        self._result_meta_var.set(
            f"智能体：{result.get('agent', '')} · {role_label} · 模式：{result.get('model', '')} · "
            f"已调用 {len(called)} 个工具：{', '.join(called) if called else '（无）'}"
        )
        self.trace_tree.delete(*self.trace_tree.get_children())
        for index, trace in enumerate(result.get("tool_trace", []), start=1):
            self.trace_tree.insert(
                "",
                "end",
                iid=f"trace_{index}",
                values=(
                    index,
                    trace.get("tool_name", ""),
                    f"{trace.get('class_name', '')}.{trace.get('operation', '')}",
                    "✓" if trace.get("ok") else "✗",
                    f"{float(trace.get('duration_ms', 0.0)):.1f}",
                ),
                tags=("ok" if trace.get("ok") else "fail",),
            )
        theme.set_text(self.raw_text, json.dumps(result, ensure_ascii=False, indent=2, default=str), readonly=True)
        self._set_run_status(f"✓ 完成 · 调用 {len(called)} 个工具", "success")
        self.app.set_status(
            f"智能体「{result.get('agent', '')}」运行完成：decision={decision}，已调用 {len(called)} 个 Pydantic AI 工具。"
        )

    # ------------------------------------------------------------------
    # App integration
    # ------------------------------------------------------------------
    def on_workspace_changed(self, source: str) -> None:
        if source == "ontology":
            self.refresh_agents()
            self._refresh_instances()
        elif source == "instances":
            self._refresh_instances()

    def on_show(self) -> None:
        self._refresh_model_badge()
        self._refresh_instances()
        # Recompute preview lazily in case kind/roles changed.
        self.refresh_agents(preferred=self.selected_agent_id)

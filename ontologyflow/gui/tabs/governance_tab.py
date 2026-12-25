"""Governance tab: clean-architecture kinds and the enforced tool-call matrix."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from ontologyflow.core.permissions import (
    AGENT,
    ARCH_KINDS,
    CALLER_KEYS,
    CALLER_LABELS,
    KINDS,
    can_call,
    explain_call,
)
from ontologyflow.gui import theme
from ontologyflow.gui.widgets import ScrollableFrame


def _clear_children(widget: tk.Misc) -> None:
    for child in widget.winfo_children():
        child.destroy()


class GovernanceTab(tk.Frame):
    def __init__(self, parent: tk.Misc, app: Any):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        self.workspace = app.workspace
        self._selected_cell: tuple[str, str] = ("service", "repository")
        self._cell_widgets: dict[tuple[str, str], tk.Label] = {}
        self._explanation_title_var = tk.StringVar(value="")
        self._explanation_body_var = tk.StringVar(value="")
        self._storage_var = tk.StringVar(value="")

        self._build_ui()
        self.refresh()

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
        tk.Label(title_box, text="治理与权限", bg=theme.BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(side="left")
        tk.Label(
            title_box,
            text="整洁架构六类工具 + 老板 / 员工视图 + 智能体调用治理，权限在 ToolRuntime 统一强制执行",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))
        tk.Label(toolbar, textvariable=self._storage_var, bg=theme.BG, fg=theme.MUTED, font=theme.font(9)).grid(
            row=0, column=1, sticky="e"
        )

        self.scroll = ScrollableFrame(self, bg=theme.BG)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=(12, 6), pady=(0, 12))
        self.content = self.scroll.inner
        self.content.grid_columnconfigure(0, weight=1)

        self._kinds_frame = tk.Frame(self.content, bg=theme.BG)
        self._kinds_frame.grid(row=0, column=0, sticky="ew", padx=6, pady=(0, 12))

        self._build_matrix_section()
        self._build_footer_section()

    def _build_matrix_section(self) -> None:
        card = tk.Frame(self.content, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(13, 2))
        tk.Label(header, text="工具调用权限矩阵（7 × 7）", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(12, "bold")).pack(
            side="left"
        )
        tk.Label(
            header,
            text="行 = 调用方  ·  列 = 被调用方  ·  点击任意单元格查看规则说明",
            bg=theme.PANEL,
            fg=theme.MUTED,
            font=theme.font(8),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))

        legend = tk.Frame(header, bg=theme.PANEL)
        legend.pack(side="right")
        for text, fg, bg in (
            ("✓ 允许", theme.SUCCESS, theme.SUCCESS_BG),
            ("✗ 禁止", theme.DANGER, theme.DANGER_BG),
        ):
            tk.Label(legend, text=text, bg=bg, fg=fg, font=theme.font(8, "bold"), padx=8, pady=2).pack(
                side="left", padx=(6, 0)
            )

        matrix_wrap = tk.Frame(card, bg=theme.PANEL)
        matrix_wrap.grid(row=1, column=0, sticky="w", padx=16, pady=(10, 8))
        self._matrix_wrap = matrix_wrap

        explanation = tk.Frame(card, bg=theme.PANEL_ALT, highlightbackground=theme.BORDER, highlightthickness=1)
        explanation.grid(row=2, column=0, sticky="ew", padx=16, pady=(4, 14))
        tk.Label(
            explanation,
            textvariable=self._explanation_title_var,
            bg=theme.PANEL_ALT,
            fg=theme.ACCENT,
            font=theme.font(10, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(9, 2))
        tk.Label(
            explanation,
            textvariable=self._explanation_body_var,
            bg=theme.PANEL_ALT,
            fg=theme.TEXT_SOFT,
            font=theme.font(9),
            justify="left",
            anchor="w",
            wraplength=1080,
        ).pack(fill="x", padx=12, pady=(0, 10))

    def _build_footer_section(self) -> None:
        row = tk.Frame(self.content, bg=theme.BG)
        row.grid(row=2, column=0, sticky="ew", padx=6, pady=(0, 10))
        row.grid_columnconfigure(0, weight=1, uniform="foot")
        row.grid_columnconfigure(1, weight=1, uniform="foot")

        enforce = tk.Frame(row, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        enforce.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(enforce, text="统一执行点与强制校验", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold"), anchor="w").pack(
            fill="x", padx=14, pady=(11, 4)
        )
        for line in (
            "• ToolRuntime.execute 是所有流程与智能体工具调用的唯一入口；caller_key 决定权限矩阵检查。",
            "• 智能体暴露给 Pydantic AI 的工具由 allowed_targets 动态生成，越权调用直接返回 permission_denied。",
            "• 老板视图仅可调用决策智能体；决策智能体通过老板视图对话，可调用全部工具。",
            "• 员工视图像服务一样处理信息（process），但自身不发起任何工具调用。",
        ):
            tk.Label(
                enforce,
                text=line,
                bg=theme.PANEL,
                fg=theme.TEXT_SOFT,
                font=theme.font(9),
                justify="left",
                anchor="w",
                wraplength=590,
            ).pack(fill="x", padx=14, pady=(0, 5))

        storage = tk.Frame(row, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        storage.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(storage, text="存储与流程编排治理", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold"), anchor="w").pack(
            fill="x", padx=14, pady=(11, 4)
        )
        self._storage_detail = tk.Label(
            storage,
            text="",
            bg=theme.PANEL,
            fg=theme.TEXT_SOFT,
            font=theme.font(9),
            justify="left",
            anchor="w",
            wraplength=590,
        )
        self._storage_detail.pack(fill="x", padx=14, pady=(0, 10))
        tk.Label(
            row,
            text="",
            bg=theme.BG,
        ).grid(row=1, column=0)

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self._render_kind_cards()
        self._render_matrix()
        self._select_cell(*self._selected_cell, update_only=True)
        self._refresh_storage_info()

    def _render_kind_cards(self) -> None:
        _clear_children(self._kinds_frame)
        classes = [cls for cls in self.workspace.snapshot.classes if not cls.is_bfo]
        for col in range(3):
            self._kinds_frame.grid_columnconfigure(col, weight=1, uniform="kindcard")
        for index, kind in enumerate(ARCH_KINDS):
            meta = KINDS[kind]
            row, col = divmod(index, 3)
            card = tk.Frame(
                self._kinds_frame,
                bg=theme.PANEL,
                highlightbackground=theme.blend(meta.color, theme.PANEL, 0.45),
                highlightthickness=1,
            )
            card.grid(
                row=row,
                column=col,
                sticky="nsew",
                padx=(0, 6) if col < 2 else (0, 0),
                pady=(0, 10) if row == 0 else 0,
            )
            card.grid_columnconfigure(0, weight=1)

            strip = tk.Frame(card, bg=meta.color, height=3)
            strip.grid(row=0, column=0, sticky="ew")

            head = tk.Frame(card, bg=theme.PANEL)
            head.grid(row=1, column=0, sticky="ew", padx=13, pady=(10, 2))
            tk.Label(head, text=meta.label, bg=theme.PANEL, fg=meta.color, font=theme.font(12, "bold")).pack(side="left")
            if kind == AGENT:
                worker_count = sum(1 for c in classes if c.kind == kind and c.agent_role != "decision_maker")
                decision_count = sum(1 for c in classes if c.kind == kind and c.agent_role == "decision_maker")
                count_text = f"{worker_count + decision_count} 个（执行 {worker_count} · 决策 {decision_count}）"
            else:
                count = sum(1 for c in classes if c.kind == kind)
                count_text = f"{count} 个类"
            tk.Label(
                head,
                text=count_text,
                bg=theme.blend(meta.color, theme.PANEL, 0.18),
                fg=meta.color,
                font=theme.font(8, "bold"),
                padx=8,
                pady=2,
            ).pack(side="right")

            tk.Label(
                card,
                text=meta.summary,
                bg=theme.PANEL,
                fg=theme.TEXT_SOFT,
                font=theme.font(9),
                justify="left",
                anchor="w",
                wraplength=400,
            ).grid(row=2, column=0, sticky="ew", padx=13, pady=(2, 4))

            rules_text = "\n".join(f"• {rule}" for rule in meta.rules)
            tk.Label(
                card,
                text=rules_text,
                bg=theme.PANEL,
                fg=theme.MUTED,
                font=theme.font(8),
                justify="left",
                anchor="w",
                wraplength=400,
            ).grid(row=3, column=0, sticky="ew", padx=13, pady=(0, 5))

            members = [cls.name for cls in classes if cls.kind == kind]
            if kind == AGENT:
                label_text = "示例 / 当前类：" + ("、".join(members[:5]) + ("…" if len(members) > 5 else "") if members else "尚无智能体类")
            else:
                label_text = "当前类：" + ("、".join(members[:5]) + ("…" if len(members) > 5 else "") if members else "尚无自定义类")
            tk.Label(
                card,
                text=label_text,
                bg=theme.PANEL,
                fg=theme.MUTED_DIM,
                font=theme.font(8),
                justify="left",
                anchor="w",
                wraplength=400,
            ).grid(row=4, column=0, sticky="ew", padx=13, pady=(0, 11))

    def _matrix_color(self, caller: str, callee: str) -> tuple[str, str, str]:
        if can_call(caller, callee):
            return theme.SUCCESS_BG, theme.SUCCESS, "#0B241D"
        return theme.DANGER_BG, theme.DANGER, "#2A1319"

    def _render_matrix(self) -> None:
        wrap = self._matrix_wrap
        _clear_children(wrap)
        self._cell_widgets = {}

        corner = tk.Label(wrap, text="调用方 ＼ 被调用方", bg=theme.PANEL, fg=theme.MUTED_DIM, font=theme.font(8, "bold"), padx=8, pady=6)
        corner.grid(row=0, column=0, sticky="w")

        for col, callee in enumerate(CALLER_KEYS):
            label = CALLER_LABELS[callee]
            color = theme.ACCENT if callee not in {"agent:worker", "agent:decision_maker"} else theme.KIND_COLORS[AGENT]
            if callee == "agent:decision_maker":
                color = "#FDA4AF"
            tk.Label(
                wrap,
                text=label,
                bg=theme.PANEL,
                fg=color,
                font=theme.font(9, "bold"),
                padx=10,
                pady=6,
                width=9,
            ).grid(row=0, column=col + 1, sticky="ew", padx=2, pady=(0, 4))

        for row_index, caller in enumerate(CALLER_KEYS, start=1):
            caller_label = CALLER_LABELS[caller]
            color = theme.TEXT if caller not in {"agent:worker", "agent:decision_maker"} else theme.KIND_COLORS[AGENT]
            if caller == "agent:decision_maker":
                color = "#FDA4AF"
            tk.Label(
                wrap,
                text=caller_label,
                bg=theme.PANEL_ALT,
                fg=color,
                font=theme.font(9, "bold"),
                padx=10,
                pady=7,
                anchor="w",
                width=11,
            ).grid(row=row_index, column=0, sticky="ew", padx=(0, 3), pady=2)
            for col, callee in enumerate(CALLER_KEYS):
                bg, fg, selected_bg = self._matrix_color(caller, callee)
                allowed = can_call(caller, callee)
                cell = tk.Label(
                    wrap,
                    text="✓" if allowed else "✗",
                    bg=bg,
                    fg=fg,
                    font=theme.font(11, "bold"),
                    width=9,
                    pady=6,
                    cursor="hand2",
                    highlightthickness=1,
                    highlightbackground=bg,
                )
                cell.grid(row=row_index, column=col + 1, sticky="ew", padx=2, pady=2)
                cell.bind("<Button-1>", lambda _e, c=caller, t=callee: self._select_cell(c, t))
                cell.bind("<Enter>", lambda _e, c=caller, t=callee: self._hover_cell(c, t, True))
                cell.bind("<Leave>", lambda _e, c=caller, t=callee: self._hover_cell(c, t, False))
                self._cell_widgets[(caller, callee)] = cell

    def _hover_cell(self, caller: str, callee: str, entering: bool) -> None:
        cell = self._cell_widgets.get((caller, callee))
        if cell is None:
            return
        if entering:
            cell.configure(highlightbackground=theme.TEXT_SOFT, highlightthickness=2)
        else:
            self._apply_cell_highlight(caller, callee)

    def _apply_cell_highlight(self, caller: str, callee: str) -> None:
        is_selected = (caller, callee) == self._selected_cell
        for (c, t), cell in self._cell_widgets.items():
            if (c, t) == (caller, callee):
                cell.configure(
                    highlightbackground="#FFFFFF" if is_selected else theme.BORDER_LIGHT,
                    highlightthickness=2 if is_selected else 1,
                )
            elif (c, t) == self._selected_cell:
                cell.configure(highlightbackground="#FFFFFF", highlightthickness=2)
            else:
                bg, _, _ = self._matrix_color(c, t)
                cell.configure(highlightbackground=bg, highlightthickness=1)

    def _select_cell(self, caller: str, callee: str, *, update_only: bool = False) -> None:
        self._selected_cell = (caller, callee)
        allowed, reason = explain_call(caller, callee)
        caller_label = CALLER_LABELS.get(caller, caller)
        callee_label = CALLER_LABELS.get(callee, callee)
        verdict = "允许调用" if allowed else "禁止调用"
        self._explanation_title_var.set(f"{'✓' if allowed else '✗'} {verdict}：{caller_label}  →  {callee_label}")
        self._explanation_body_var.set(reason)
        if self._cell_widgets:
            self._apply_cell_highlight(caller, callee)

    def _refresh_storage_info(self) -> None:
        desc = self.workspace.repository.describe()
        backend = desc.get("backend", "unknown")
        engine = desc.get("engine", backend)
        location = desc.get("location", "")
        try:
            size_bytes = int(desc.get("size_bytes", 0) or 0)
        except (TypeError, ValueError):
            size_bytes = 0
        size_text = f"{size_bytes / 1024:.1f} KB" if size_bytes >= 1024 else f"{size_bytes} B"
        counts = desc.get("counts") or {}
        if desc.get("normalized") and counts:
            persistence_line = (
                f"• 每个概念与实例都按实体存表：classes {counts.get('classes', 0)} 行"
                f"（属性 class_attributes {counts.get('class_attributes', 0)} 行）· "
                f"instances {counts.get('instances', 0)} 行"
                f"（字段实例值 instance_values {counts.get('instance_values', 0)} 行）· "
                f"flows {counts.get('flows', 0)} 行（节点 {counts.get('flow_nodes', 0)} / 连线 {counts.get('flow_edges', 0)}）；"
                "每次创建或修改都会在同一事务中自动写入 SQLite。\n"
            )
        elif counts:
            persistence_line = (
                f"• 当前为 {backend} 临时后端（不落盘）：快照中 classes {counts.get('classes', 0)}、"
                f"instances {counts.get('instances', 0)}、flows {counts.get('flows', 0)}；切换 sqlite 后端后按实体表持久化。\n"
            )
        else:
            persistence_line = ""
        self._storage_var.set(f"仓储后端：{backend} · {engine}")
        self._storage_detail.configure(
            text=(
                f"• 当前仓储适配器：{backend}（{engine}），位置：{location}，数据大小 {size_text}。\n"
                + persistence_line
                + "• 工作区只依赖 StudioRepository 抽象：SQLite / 内存适配器可切换，未来可替换为 PostgreSQL 或远程服务。\n"
                "• 业务流程由 pydantic-graph 动态编译单链步骤；步骤执行经过 ToolRuntime，智能体步骤委托 Pydantic AI。\n"
                "• 导出包生成独立的 models.py / business_logic.py / flows.py / main.py，可在无桌面环境直接运行。"
            )
        )

    # ------------------------------------------------------------------
    # App integration
    # ------------------------------------------------------------------
    def on_workspace_changed(self, source: str) -> None:
        if source in {"ontology", "instances", "flows"}:
            self._render_kind_cards()
            self._refresh_storage_info()
            self._select_cell(*self._selected_cell, update_only=True)

    def on_show(self) -> None:
        self.refresh()

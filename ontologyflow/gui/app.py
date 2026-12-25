"""Application shell for OntologyFlow Studio (native Tkinter)."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Any

from ontologyflow import __app_name__, __version__
from ontologyflow.agents.runtime import AgentRuntime
from ontologyflow.flow.runner import FlowRunner
from ontologyflow.flow.tools import ToolRuntime
from ontologyflow.gui import theme
from ontologyflow.gui.tabs import (
    AgentsTab,
    CodeTab,
    FlowsTab,
    GovernanceTab,
    InstancesTab,
    OntologyTab,
)
from ontologyflow.services.workspace import StudioWorkspace

TAB_TITLES: tuple[tuple[str, str], ...] = (
    ("ontology", "本体类"),
    ("instances", "实例"),
    ("flows", "业务流程"),
    ("governance", "治理与权限"),
    ("agents", "智能体"),
    ("code", "Python 代码"),
)


class OntologyFlowApp(tk.Tk):
    """Main window: header, six-tab notebook, status bar and shared runtimes."""

    def __init__(
        self,
        workspace: StudioWorkspace,
        *,
        initial_tab: str = "ontology",
        ai_overrides: dict[str, Any] | None = None,
    ):
        super().__init__()
        self.workspace = workspace
        self.tool_runtime = ToolRuntime(workspace)
        self.flow_runner = FlowRunner(workspace, self.tool_runtime)
        self.agent_runtime: AgentRuntime = self.tool_runtime.agent_runtime
        if ai_overrides:
            self.agent_runtime.configure_ai(
                ai_overrides.get("model"),
                api_key=ai_overrides.get("api_key"),
                base_url=ai_overrides.get("base_url"),
                persist=False,
            )

        self.title(f"{__app_name__} · BFO 2020 企业本体与流程工作台")
        self.geometry("1460x900")
        self.minsize(1180, 760)
        self.configure(bg=theme.BG)
        theme.init_theme(self)

        self._status_var = tk.StringVar(value="就绪")
        self._status_dot_var = tk.StringVar(value="●")
        self._status_label: tk.Label | None = None
        self._status_dot: tk.Label | None = None
        self._stats_classes_var = tk.StringVar(value="")
        self._stats_instances_var = tk.StringVar(value="")
        self._stats_flows_var = tk.StringVar(value="")
        self._storage_var = tk.StringVar(value="")
        self._path_var = tk.StringVar(value="")
        self._storage_tooltip: theme.Tooltip | None = None
        self._tabs_ready = False

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build_header()
        self._build_notebook()
        self._build_status_bar()
        self._bind_shortcuts()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh_header()
        self._tabs_ready = True
        if initial_tab:
            self.select_tab(initial_tab)
        self.set_status(
            "就绪：在「本体类」构建 BFO 2020 扩展类，在「实例」创建对象，在「业务流程」拖拽连线并运行 pydantic-graph。",
            kind="info",
        )

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = tk.Frame(self, bg=theme.HEADER_BG)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        brand = tk.Frame(header, bg=theme.HEADER_BG)
        brand.grid(row=0, column=0, sticky="w", padx=(18, 12), pady=13)
        mark = tk.Label(
            brand,
            text="OF",
            bg=theme.ACCENT,
            fg="#04121F",
            font=theme.font(14, "bold"),
            width=3,
            pady=6,
        )
        mark.pack(side="left", padx=(0, 12))
        text_box = tk.Frame(brand, bg=theme.HEADER_BG)
        text_box.pack(side="left")
        tk.Label(text_box, text=__app_name__, bg=theme.HEADER_BG, fg=theme.TEXT, font=theme.font(16, "bold")).pack(
            anchor="w"
        )
        tk.Label(
            text_box,
            text="BFO 2020 · 整洁架构治理 · PyEcore 动态元模型 · pydantic-graph · Pydantic AI · 原生 Tkinter",
            bg=theme.HEADER_BG,
            fg=theme.MUTED,
            font=theme.font(8),
        ).pack(anchor="w", pady=(1, 0))

        chips = tk.Frame(header, bg=theme.HEADER_BG)
        chips.grid(row=0, column=2, sticky="e", padx=(10, 16), pady=10)
        self._chip(chips, self._stats_classes_var, theme.ACCENT)
        self._chip(chips, self._stats_instances_var, theme.SUCCESS)
        self._chip(chips, self._stats_flows_var, theme.WARNING)
        storage_chip = tk.Frame(chips, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        storage_chip.pack(side="left", padx=(0, 0))
        self._storage_label = tk.Label(
            storage_chip,
            textvariable=self._storage_var,
            bg=theme.PANEL,
            fg=theme.INDIGO,
            font=theme.font(9, "bold"),
            padx=12,
            pady=7,
        )
        self._storage_label.pack()
        self._storage_tooltip = theme.Tooltip(storage_chip, "")

        tk.Frame(self, bg=theme.BORDER, height=1).grid(row=0, column=0, sticky="sew")

    def _chip(self, parent: tk.Misc, variable: tk.StringVar, color: str) -> None:
        chip = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        chip.pack(side="left", padx=(0, 8))
        tk.Label(chip, textvariable=variable, bg=theme.PANEL, fg=color, font=theme.font(9, "bold"), padx=12, pady=7).pack()

    # ------------------------------------------------------------------
    # Notebook
    # ------------------------------------------------------------------
    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=1, column=0, sticky="nsew")
        self.tabs: list[tk.Frame] = []
        self._tab_keys: list[str] = []
        self._tab_by_key: dict[str, tk.Frame] = {}
        factories = (
            ("ontology", OntologyTab),
            ("instances", InstancesTab),
            ("flows", FlowsTab),
            ("governance", GovernanceTab),
            ("agents", AgentsTab),
            ("code", CodeTab),
        )
        for key, title in TAB_TITLES:
            factory = dict(factories)[key]
            tab = factory(self.notebook, self)
            self.notebook.add(tab, text=f"  {title}  ")
            self.tabs.append(tab)
            self._tab_keys.append(key)
            self._tab_by_key[key] = tab
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _build_status_bar(self) -> None:
        bar = tk.Frame(self, bg=theme.HEADER_BG)
        bar.grid(row=2, column=0, sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        tk.Frame(bar, bg=theme.BORDER, height=1).pack(fill="x", side="top")
        inner = tk.Frame(bar, bg=theme.HEADER_BG)
        inner.pack(fill="x", padx=16, pady=6)
        inner.grid_columnconfigure(1, weight=1)
        self._status_dot = tk.Label(
            inner,
            textvariable=self._status_dot_var,
            bg=theme.HEADER_BG,
            fg=theme.ACCENT,
            font=theme.font(10, "bold"),
        )
        self._status_dot.grid(row=0, column=0, sticky="w", padx=(0, 6))
        self._status_label = tk.Label(
            inner,
            textvariable=self._status_var,
            bg=theme.HEADER_BG,
            fg=theme.TEXT_SOFT,
            font=theme.font(9),
            anchor="w",
            justify="left",
        )
        self._status_label.grid(row=0, column=1, sticky="ew")
        tk.Label(
            inner,
            textvariable=self._path_var,
            bg=theme.HEADER_BG,
            fg=theme.MUTED,
            font=theme.font(8),
            anchor="e",
        ).grid(row=0, column=2, sticky="e", padx=(12, 0))
        tk.Label(
            inner,
            text=f"v{__version__}",
            bg=theme.HEADER_BG,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
        ).grid(row=0, column=3, sticky="e", padx=(12, 0))

    def _bind_shortcuts(self) -> None:
        for index, key in enumerate(self._tab_keys, start=1):
            self.bind_all(f"<Control-Key-{index}>", lambda _e, k=key: self._shortcut_tab(k))

    def _shortcut_tab(self, key: str) -> str:
        self.select_tab(key)
        return "break"

    # ------------------------------------------------------------------
    # Tab lifecycle
    # ------------------------------------------------------------------
    def select_tab(self, key_or_index: str | int) -> None:
        if isinstance(key_or_index, int):
            index = key_or_index
        else:
            if key_or_index not in self._tab_by_key:
                return
            index = self._tab_keys.index(key_or_index)
        if 0 <= index < len(self.tabs):
            self.notebook.select(self.tabs[index])
            self._notify_tab_shown(self.tabs[index])

    def _on_tab_changed(self, _event: Any = None) -> None:
        if not self._tabs_ready:
            return
        try:
            selected = self.notebook.select()
        except Exception:
            return
        if not selected:
            return
        widget = self.nametowidget(selected)
        self._notify_tab_shown(widget)

    def _notify_tab_shown(self, tab: tk.Frame) -> None:
        callback = getattr(tab, "on_show", None)
        if callable(callback):
            try:
                callback()
            except Exception as exc:  # noqa: BLE001
                self.set_status(f"刷新标签页失败：{exc}", kind="error")

    def notify_change(self, source: str) -> None:
        """Broadcast a workspace mutation to every tab and refresh the header."""
        for tab in self.tabs:
            callback = getattr(tab, "on_workspace_changed", None)
            if callable(callback):
                try:
                    callback(source)
                except Exception as exc:  # noqa: BLE001
                    self.set_status(f"同步界面状态失败（{type(tab).__name__}）：{exc}", kind="error")
        self.refresh_header()

    def refresh_header(self) -> None:
        stats = self.workspace.stats()
        self._stats_classes_var.set(
            f"类 {stats['classes']}  ·  BFO {stats['bfo_classes']} + 自定义 {stats['custom_classes']}"
        )
        self._stats_instances_var.set(f"实例 {stats['instances']}")
        self._stats_flows_var.set(f"流程 {stats['flows']}")
        desc = self.workspace.repository.describe()
        backend = str(desc.get("backend", "unknown"))
        engine = str(desc.get("engine", backend))
        location = str(desc.get("location", ""))
        if backend == "sqlite":
            short_location = Path(location).name
        else:
            short_location = "进程内存"
        self._storage_var.set(f"{backend.upper()} 仓储 · {short_location}")
        if self._storage_tooltip is not None:
            counts = desc.get("counts") or {}
            layout = "规范化实体表 + 快照备份" if desc.get("normalized") else "进程内快照"
            count_line = ""
            if counts:
                count_line = (
                    f"\n表行数：classes={counts.get('classes', 0)}（属性 {counts.get('class_attributes', 0)}）"
                    f" · instances={counts.get('instances', 0)}（值 {counts.get('instance_values', 0)}）"
                    f" · flows={counts.get('flows', 0)}（节点 {counts.get('flow_nodes', 0)} / 连线 {counts.get('flow_edges', 0)}）"
                )
            self._storage_tooltip.set_text(f"{engine} · {layout}\n{location}{count_line}")
        try:
            size_bytes = int(desc.get("size_bytes", 0) or 0)
        except (TypeError, ValueError):
            size_bytes = 0
        size_text = f"{size_bytes / 1024:.1f} KB" if size_bytes >= 1024 else f"{size_bytes} B"
        self._path_var.set(f"存储：{location}（{size_text}）  ·  导出：{self.workspace.export_dir}")

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def set_status(self, text: str, kind: str = "info") -> None:
        self._status_var.set(text)
        colors = {
            "info": theme.ACCENT,
            "success": theme.SUCCESS,
            "warning": theme.WARNING,
            "error": theme.DANGER,
            "muted": theme.MUTED,
        }
        color = colors.get(kind, theme.ACCENT)
        if self._status_dot is not None:
            self._status_dot.configure(fg=color)
        if self._status_label is not None:
            self._status_label.configure(fg=theme.TEXT_SOFT if kind in {"info", "muted"} else color)

    @property
    def status_text(self) -> str:
        return self._status_var.get()

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------
    def _on_close(self) -> None:
        try:
            self.workspace.repository.close()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

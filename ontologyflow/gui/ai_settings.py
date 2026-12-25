"""Modal dialog for configuring a real Pydantic AI model provider."""

from __future__ import annotations

import asyncio
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from ontologyflow.agents.model_config import (
    AIConfigError,
    PRESETS_BY_KEY,
    PROVIDER_PRESETS,
    compose_model_spec,
    describe_provider_env,
)
from ontologyflow.gui import theme


class AISettingsDialog(tk.Toplevel):
    """Configure provider/model/base URL/API key and test the live connection.

    Non-secret fields are persisted by ``AgentRuntime.configure_ai(persist=True)``.
    The API key lives in process memory only and is never saved to SQLite.
    """

    def __init__(self, parent: tk.Misc, app: Any, *, on_saved: Any = None):
        super().__init__(parent)
        self.app = app
        self.runtime = app.agent_runtime
        self.on_saved = on_saved
        self._test_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._poll_id: str | None = None
        self._testing = False

        self.title("AI 设置 · 接入真实大模型")
        self.configure(bg=theme.BG)
        self.geometry("720x600")
        self.minsize(680, 580)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._close)
        try:
            self.grab_set()
        except Exception:
            pass

        self._provider_options: list[tuple[str, str]] = [("offline", "离线 FunctionModel（无需 API Key）")]
        self._provider_options.extend((preset.key, f"{preset.label}  [{preset.spec_prefix}:…]") for preset in PROVIDER_PRESETS)
        self._display_to_key = {label: key for key, label in self._provider_options}
        self._key_to_display = {key: label for key, label in self._provider_options}
        self._current_spec = str(self.runtime.ai_status().get("spec") or "offline")

        self.provider_var = tk.StringVar(value=self._key_to_display["offline"])
        self.model_var = tk.StringVar(value="")
        self.base_url_var = tk.StringVar(value="")
        self.key_var = tk.StringVar(value="")
        self.show_key_var = tk.BooleanVar(value=False)
        self.hint_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="")

        self._build_ui()
        self._load_current()
        self._on_provider_changed(initial=True)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = tk.Frame(self, bg=theme.HEADER_BG)
        header.grid(row=0, column=0, sticky="ew")
        tk.Label(header, text="接入真实 AI", bg=theme.HEADER_BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(
            anchor="w", padx=18, pady=(14, 2)
        )
        tk.Label(
            header,
            text="Pydantic AI 使用真实模型驱动 Agent 与权限内工具调用；无凭证时仍可使用离线 FunctionModel。",
            bg=theme.HEADER_BG,
            fg=theme.MUTED,
            font=theme.font(9),
            justify="left",
            anchor="w",
            wraplength=680,
        ).pack(anchor="w", padx=18, pady=(0, 12))
        tk.Frame(self, bg=theme.BORDER, height=1).grid(row=0, column=0, sticky="sew")

        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=1, column=0, sticky="nsew", padx=18, pady=14)
        body.grid_columnconfigure(1, weight=1)

        def label(row: int, text: str) -> None:
            tk.Label(body, text=text, bg=theme.BG, fg=theme.TEXT_SOFT, font=theme.font(9), anchor="w").grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=7
            )

        label(0, "模型模式 / 提供商")
        self.provider_combo = ttk.Combobox(
            body, textvariable=self.provider_var, values=[label for _, label in self._provider_options], state="readonly"
        )
        self.provider_combo.grid(row=0, column=1, sticky="ew", pady=7)
        self.provider_combo.bind("<<ComboboxSelected>>", self._on_provider_changed)

        label(1, "模型名称")
        self.model_entry = ttk.Entry(body, textvariable=self.model_var)
        self.model_entry.grid(row=1, column=1, sticky="ew", pady=7)

        label(2, "API Base URL（可选）")
        self.base_entry = ttk.Entry(body, textvariable=self.base_url_var)
        self.base_entry.grid(row=2, column=1, sticky="ew", pady=7)

        tk.Label(
            body,
            textvariable=self.hint_var,
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(8),
            justify="left",
            anchor="w",
            wraplength=545,
        ).grid(row=3, column=1, sticky="ew", pady=(0, 6))

        label(4, "API Key")
        key_row = tk.Frame(body, bg=theme.BG)
        key_row.grid(row=4, column=1, sticky="ew", pady=7)
        key_row.grid_columnconfigure(0, weight=1)
        self.key_entry = ttk.Entry(key_row, textvariable=self.key_var, show="•")
        self.key_entry.grid(row=0, column=0, sticky="ew")
        self.show_key_check = ttk.Checkbutton(
            key_row, text="显示", variable=self.show_key_var, command=self._toggle_key_visibility
        )
        self.show_key_check.grid(row=0, column=1, padx=(8, 0))

        tk.Label(
            body,
            text=(
                "• API Key 只保存在当前进程内存，不写入 SQLite、日志或导出代码。\n"
                "• 留空时会读取 ONTOLOGYFLOW_API_KEY 或对应提供商的环境变量（上方会显示检测结果）。\n"
                "• 重启后如需继续使用真实 AI，可再次输入 Key，或提前配置好环境变量。"
            ),
            bg=theme.PANEL_ALT,
            fg=theme.MUTED,
            font=theme.font(8),
            justify="left",
            anchor="w",
            wraplength=660,
            padx=12,
            pady=10,
        ).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 8))

        self.status_label = tk.Label(
            body,
            textvariable=self.status_var,
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
            justify="left",
            anchor="w",
            wraplength=660,
        )
        self.status_label.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(2, 8))

        actions = tk.Frame(self, bg=theme.HEADER_BG)
        actions.grid(row=2, column=0, sticky="ew")
        tk.Frame(actions, bg=theme.BORDER, height=1).pack(fill="x", side="top")
        inner = tk.Frame(actions, bg=theme.HEADER_BG)
        inner.pack(fill="x", padx=18, pady=12)
        self.test_button = ttk.Button(inner, text="测试连接", style="Ghost.TButton", command=self._on_test)
        self.test_button.pack(side="left")
        self.save_button = ttk.Button(inner, text="保存并启用", style="Accent.TButton", command=self._on_save)
        self.save_button.pack(side="right")
        ttk.Button(inner, text="取消", style="Ghost.TButton", command=self._close).pack(side="right", padx=(0, 8))

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    def _selected_key(self) -> str:
        return self._display_to_key.get(self.provider_var.get(), "offline")

    def _preset(self) -> Any:
        key = self._selected_key()
        return PRESETS_BY_KEY.get(key)

    def _load_current(self) -> None:
        status = self.runtime.ai_status()
        if status.get("offline"):
            self.provider_var.set(self._key_to_display["offline"])
            self.model_var.set("")
            self.base_url_var.set("")
            return
        key = str(status.get("provider_key") or "")
        if key in self._key_to_display:
            self.provider_var.set(self._key_to_display[key])
        else:
            # Environment configured an unknown/native provider prefix: keep it intact.
            label = f"当前自定义配置（{status.get('spec', '')}）"
            self._provider_options.append(("__current__", label))
            self._display_to_key[label] = "__current__"
            self._key_to_display["__current__"] = label
            self.provider_combo.configure(values=[item[1] for item in self._provider_options])
            self.provider_var.set(label)
        self.model_var.set(str(status.get("model_name") or ""))
        self.base_url_var.set(str(status.get("base_url") or ""))

    def _refresh_enabled_state(self) -> None:
        offline = self._selected_key() == "offline"
        state = "disabled" if offline else "normal"
        self.model_entry.configure(state=state)
        self.base_entry.configure(state=state)
        self.key_entry.configure(state=state)
        self.show_key_check.configure(state=state)
        self.test_button.configure(state="disabled" if offline or self._testing else "normal")
        self.save_button.configure(state="disabled" if self._testing else "normal")

    def _on_provider_changed(self, _event: Any = None, *, initial: bool = False) -> None:
        key = self._selected_key()
        preset = self._preset()
        if key == "offline":
            self.hint_var.set("离线 FunctionModel 在本地确定性执行 Pydantic AI 工具调用循环，不需要网络和 API Key。")
            self._refresh_enabled_state()
            if not initial:
                self.status_var.set("")
            return
        if key == "__current__":
            self.hint_var.set(f"保留当前环境变量中的自定义模型标识：{self._current_spec}")
            self._refresh_enabled_state()
            return
        assert preset is not None
        if not initial or not self.model_var.get().strip():
            self.model_var.set(preset.default_model)
        if not initial or not self.base_url_var.get().strip():
            self.base_url_var.set(preset.default_base_url or "")
        hint = describe_provider_env(preset)
        if preset.note:
            hint += f"\n{preset.note}"
        self.hint_var.set(hint)
        if not initial:
            self.status_var.set("")
        self._refresh_enabled_state()

    def _toggle_key_visibility(self) -> None:
        self.key_entry.configure(show="" if self.show_key_var.get() else "•")

    def _candidate(self) -> tuple[str, str | None, str | None]:
        key = self._selected_key()
        if key == "offline":
            return "offline", None, None
        if key == "__current__":
            spec = self._current_spec
        else:
            spec = compose_model_spec(key, self.model_var.get())
        api_key = self.key_var.get().strip() or None
        base_url = self.base_url_var.get().strip() or None
        return spec, api_key, base_url

    def _set_status(self, text: str, *, error: bool = False, ok: bool = False) -> None:
        self.status_var.set(text)
        self.status_label.configure(
            fg=theme.DANGER if error else (theme.SUCCESS if ok else theme.MUTED)
        )

    # ------------------------------------------------------------------
    # Test / save / close
    # ------------------------------------------------------------------
    def _on_test(self) -> None:
        if self._testing:
            return
        try:
            spec, api_key, base_url = self._candidate()
        except AIConfigError as exc:
            self._set_status(str(exc), error=True)
            return
        if spec == "offline":
            self._set_status("离线 FunctionModel 可用（不访问网络）。", ok=True)
            return
        self._testing = True
        self._refresh_enabled_state()
        self.test_button.configure(text="测试中…")
        self._set_status(f"正在连接 {spec} …")
        runtime = self.runtime

        def worker() -> None:
            try:
                result = asyncio.run(
                    runtime.check_connection(spec, api_key=api_key, base_url=base_url, timeout=30.0)
                )
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "error": f"测试异常：{exc}"}
            self._test_queue.put(result)

        threading.Thread(target=worker, name="ai-connection-test", daemon=True).start()
        self._poll_test()

    def _poll_test(self) -> None:
        if not self.winfo_exists():
            return
        try:
            result = self._test_queue.get_nowait()
        except queue.Empty:
            self._poll_id = self.after(100, self._poll_test)
            return
        self._testing = False
        self.test_button.configure(text="测试连接")
        self._refresh_enabled_state()
        if result.get("ok"):
            self._set_status(str(result.get("message") or "连接成功"), ok=True)
        else:
            self._set_status(str(result.get("error") or "连接失败"), error=True)

    def _on_save(self) -> None:
        if self._testing:
            return
        try:
            spec, api_key, base_url = self._candidate()
            status = self.runtime.configure_ai(
                spec,
                api_key=api_key,
                base_url=base_url,
                persist=True,
            )
        except AIConfigError as exc:
            self._set_status(str(exc), error=True)
            return
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"保存失败：{exc}", error=True)
            return
        if status.get("offline"):
            self._set_status("已切换为离线 FunctionModel，并保存到数据库设置。", ok=True)
        else:
            key_note = "已配置 API Key（仅内存）" if status.get("api_key_configured") else "未配置 Key"
            self._set_status(f"已启用真实模型 {status.get('spec')}（{key_note}），模型配置已保存。", ok=True)
        if callable(self.on_saved):
            self.on_saved(status)
        self._close()

    def _close(self) -> None:
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except Exception:
                pass
            self._poll_id = None
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

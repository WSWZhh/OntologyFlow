"""Python code tab: preview generated package, export it and run main.py."""

from __future__ import annotations

import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from ontologyflow.core.validation import ValidationError
from ontologyflow.gui import theme
from ontologyflow.gui.widgets import make_tree


def _snapshot_signature(snapshot: Any) -> str:
    payload = json.dumps(snapshot.to_dict(), ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


class CodeTab(tk.Frame):
    def __init__(self, parent: tk.Misc, app: Any):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        self.workspace = app.workspace
        self._files: dict[str, str] = {}
        self._validation_errors: list[str] = []
        self._selected_file: str | None = None
        self._last_signature: str | None = None
        self._last_export_signature: str | None = None
        self._last_export_dir: Path | None = None
        self._running = False
        self._event_queue: queue.Queue[tuple[Any, ...]] = queue.Queue()

        self._state_var = tk.StringVar(value="尚未生成")
        self._file_count_var = tk.StringVar(value="")
        self._preview_title_var = tk.StringVar(value="代码预览")
        self._preview_meta_var = tk.StringVar(value="")
        self._export_dir_var = tk.StringVar(value=str(self.workspace.export_dir))
        self._run_status_var = tk.StringVar(value="就绪")
        self._state_label: tk.Label | None = None
        self._run_status_label: tk.Label | None = None
        self._syncing_files = False

        self._build_ui()
        self.regenerate(silent=True)
        self._drain_after_id: str | None = self.after(50, self._drain_worker_events)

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
        tk.Label(title_box, text="Python 代码", bg=theme.BG, fg=theme.TEXT, font=theme.font(15, "bold")).pack(side="left")
        tk.Label(
            title_box,
            text="将当前本体类、实例与流程导出为可直接运行的 Python 包",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.font(9),
        ).pack(side="left", padx=(10, 0), pady=(4, 0))

        right = tk.Frame(toolbar, bg=theme.BG)
        right.grid(row=0, column=1, sticky="e")
        ttk.Button(right, text="重新生成预览", style="Ghost.TButton", command=lambda: self.regenerate(user_initiated=True)).pack(
            side="left", padx=(0, 8)
        )
        self._state_label = tk.Label(
            right,
            textvariable=self._state_var,
            bg=theme.PANEL_ALT,
            fg=theme.MUTED,
            font=theme.font(9, "bold"),
            padx=10,
            pady=3,
        )
        self._state_label.pack(side="left")

        content = tk.Frame(self, bg=theme.BG)
        content.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=0, minsize=322)
        content.grid_columnconfigure(1, weight=1)

        left = tk.Frame(content, bg=theme.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)

        self._build_export_card(left)
        self._build_files_card(left)
        self._build_right(content)

    def _build_export_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        card.grid_columnconfigure(0, weight=1)
        tk.Label(card, text="导出与运行", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=12, pady=(10, 4)
        )
        tk.Label(card, text="导出目录", bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=12
        )
        self.export_dir_entry = ttk.Entry(card, textvariable=self._export_dir_var)
        self.export_dir_entry.grid(row=2, column=0, sticky="ew", padx=12, pady=(3, 7))

        row1 = tk.Frame(card, bg=theme.PANEL)
        row1.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 6))
        row1.grid_columnconfigure(0, weight=1, uniform="btns")
        row1.grid_columnconfigure(1, weight=1, uniform="btns")
        self.export_button = ttk.Button(row1, text="导出 Python 包", style="Accent.TButton", command=self._on_export)
        self.export_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.run_button = ttk.Button(row1, text="▶ 运行 main.py", command=self._on_run_main)
        self.run_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        row2 = tk.Frame(card, bg=theme.PANEL)
        row2.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 9))
        row2.grid_columnconfigure(0, weight=1, uniform="btns2")
        row2.grid_columnconfigure(1, weight=1, uniform="btns2")
        ttk.Button(row2, text="复制导出路径", style="Tiny.TButton", command=self._copy_export_path).grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        ttk.Button(row2, text="打开导出目录", style="Tiny.TButton", command=self._open_export_dir).grid(
            row=0, column=1, sticky="ew", padx=(4, 0)
        )
        tk.Label(
            card,
            text="导出生成 models.py / business_logic.py / flows.py / main.py / README.md / __init__.py；\n"
            "main.py 用标准 Python 直接运行，无需启动桌面界面。",
            bg=theme.PANEL,
            fg=theme.MUTED_DIM,
            font=theme.font(8),
            justify="left",
            anchor="w",
            wraplength=288,
        ).grid(row=5, column=0, sticky="ew", padx=12, pady=(0, 10))

    def _build_files_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        card.grid(row=1, column=0, sticky="nsew")
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)
        header = tk.Frame(card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 5))
        tk.Label(header, text="将生成的文件", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(side="left")
        tk.Label(header, textvariable=self._file_count_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8)).pack(
            side="right", pady=(3, 0)
        )
        wrap, self.file_tree = make_tree(
            card,
            [("lines", "行数", 52, "e"), ("size", "大小", 66, "e")],
            show="tree headings",
            height=12,
            tree_column=("文件名", 160, "w"),
        )
        wrap.grid(row=1, column=0, sticky="nsew", padx=(8, 6), pady=(0, 8))
        self.file_tree.tag_configure("py", foreground="#7DD3FC")
        self.file_tree.tag_configure("md", foreground="#FBBF24")
        self.file_tree.bind("<<TreeviewSelect>>", self._on_file_select)

    def _build_right(self, parent: tk.Misc) -> None:
        right = tk.Frame(parent, bg=theme.BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=5)
        right.grid_rowconfigure(1, weight=3)
        right.grid_columnconfigure(0, weight=1)

        preview_card = tk.Frame(right, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        preview_card.grid(row=0, column=0, sticky="nsew")
        preview_card.grid_rowconfigure(1, weight=1)
        preview_card.grid_columnconfigure(0, weight=1)
        header = tk.Frame(preview_card, bg=theme.PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(9, 5))
        tk.Label(header, textvariable=self._preview_title_var, bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(
            side="left"
        )
        tk.Label(header, textvariable=self._preview_meta_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(8)).pack(
            side="right", pady=(3, 0)
        )
        wrap = tk.Frame(preview_card, bg=theme.PANEL)
        wrap.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        self.preview_text = theme.make_readonly_text(wrap, height=16, width=60, mono_font=True, wrap="none")
        self.preview_text.configure(bg="#0A1424")
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        y_scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.preview_text.yview)
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll = ttk.Scrollbar(wrap, orient="horizontal", command=self.preview_text.xview)
        x_scroll.grid(row=1, column=0, sticky="ew")
        self.preview_text.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        console_card = tk.Frame(right, bg=theme.PANEL, highlightbackground=theme.BORDER, highlightthickness=1)
        console_card.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        console_card.grid_rowconfigure(1, weight=1)
        console_card.grid_columnconfigure(0, weight=1)
        cheader = tk.Frame(console_card, bg=theme.PANEL)
        cheader.grid(row=0, column=0, sticky="ew", padx=12, pady=(9, 4))
        tk.Label(cheader, text="导出日志与 main.py 运行输出", bg=theme.PANEL, fg=theme.TEXT, font=theme.font(11, "bold")).pack(
            side="left"
        )
        self._run_status_label = tk.Label(
            cheader, textvariable=self._run_status_var, bg=theme.PANEL, fg=theme.MUTED, font=theme.font(9, "bold")
        )
        self._run_status_label.pack(side="right")
        cwrap = tk.Frame(console_card, bg=theme.PANEL)
        cwrap.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))
        cwrap.grid_rowconfigure(0, weight=1)
        cwrap.grid_columnconfigure(0, weight=1)
        self.console_text = theme.make_readonly_text(cwrap, height=8, width=50, mono_font=True, wrap="word")
        self.console_text.configure(bg="#080F1C")
        self.console_text.grid(row=0, column=0, sticky="nsew")
        c_scroll = ttk.Scrollbar(cwrap, orient="vertical", command=self.console_text.yview)
        c_scroll.grid(row=0, column=1, sticky="ns")
        self.console_text.configure(yscrollcommand=c_scroll.set)
        theme.set_text(
            self.console_text,
            "点击「导出 Python 包」将生成文件写入导出目录；点击「运行 main.py」会在导出后以子进程执行导出的演示程序，并在下方实时显示 stdout / stderr。",
            readonly=True,
        )

    # ------------------------------------------------------------------
    # State / preview
    # ------------------------------------------------------------------
    def _set_state(self, text: str, kind: str) -> None:
        self._state_var.set(text)
        if self._state_label is not None:
            colors = {
                "success": (theme.SUCCESS_BG, theme.SUCCESS),
                "warning": (theme.WARNING_BG, theme.WARNING),
                "error": (theme.DANGER_BG, theme.DANGER),
                "info": (theme.ACCENT_SOFT, "#BAE6FD"),
                "muted": (theme.PANEL_ALT, theme.MUTED),
            }
            bg, fg = colors.get(kind, colors["muted"])
            self._state_label.configure(bg=bg, fg=fg)

    def _append_console(self, text: str) -> None:
        widget = self.console_text
        widget.configure(state="normal")
        if widget.get("1.0", "end").strip() == "":
            widget.delete("1.0", "end")
        else:
            widget.insert("end", "\n")
        widget.insert("end", text.rstrip("\n"))
        widget.configure(state="disabled")
        widget.see("end")

    def _clear_console(self) -> None:
        theme.set_text(self.console_text, "", readonly=True)

    def regenerate(self, *, silent: bool = False, user_initiated: bool = False) -> bool:
        """Regenerate in-memory preview from the current workspace snapshot."""
        try:
            files = self.workspace.generate_python_preview()
        except ValidationError as exc:
            self._files = {}
            self._validation_errors = list(exc.errors)
            self._last_signature = _snapshot_signature(self.workspace.snapshot)
            self._render_validation_errors(self._validation_errors)
            self._set_state("✗ 校验失败 · 无法导出", "error")
            self._update_action_buttons(can_export=False)
            if user_initiated:
                self.app.set_status("代码生成校验失败，请查看错误列表。", kind="error")
            return False
        except Exception as exc:  # noqa: BLE001
            self._files = {}
            self._validation_errors = [f"代码生成异常：{exc}"]
            self._last_signature = _snapshot_signature(self.workspace.snapshot)
            self._render_validation_errors(self._validation_errors)
            self._set_state("✗ 代码生成异常", "error")
            self._update_action_buttons(can_export=False)
            return False

        self._validation_errors = []
        self._files = files
        self._last_signature = _snapshot_signature(self.workspace.snapshot)
        self._populate_file_tree()
        self._update_action_buttons(can_export=True)
        if self._last_export_signature == self._last_signature and self._last_export_dir is not None:
            self._set_state(f"✓ 已导出 · {self._last_export_dir.name}", "success")
        else:
            self._set_state("✓ 校验通过 · 预览已更新", "success")
        if user_initiated:
            self.app.set_status(f"已重新生成 {len(self._files)} 个 Python 代码文件预览。")
        return True

    def _update_action_buttons(self, *, can_export: bool) -> None:
        if self._running:
            self.export_button.configure(state="disabled")
            self.run_button.configure(state="disabled")
            return
        state = "normal" if can_export else "disabled"
        self.export_button.configure(state=state)
        self.run_button.configure(state=state)

    def _populate_file_tree(self) -> None:
        self._syncing_files = True
        try:
            self.file_tree.delete(*self.file_tree.get_children())
            preferred = self._selected_file if self._selected_file in self._files else None
            if preferred is None:
                preferred = "main.py" if "main.py" in self._files else (next(iter(self._files), None))
            for name, content in self._files.items():
                lines = content.count("\n") + (0 if content.endswith("\n") or not content else 1)
                size = len(content.encode("utf-8"))
                size_text = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"
                tag = "py" if name.endswith(".py") else ("md" if name.endswith(".md") else "")
                self.file_tree.insert(
                    "",
                    "end",
                    iid=name,
                    text=name,
                    values=(lines, size_text),
                    tags=(tag,) if tag else (),
                )
            self._file_count_var.set(f"{len(self._files)} 个文件")
            if preferred and self.file_tree.exists(preferred):
                self._selected_file = preferred
                self.file_tree.selection_set(preferred)
                self.file_tree.see(preferred)
            else:
                self._selected_file = None
        finally:
            self._syncing_files = False
        self._show_selected_file()

    def _render_validation_errors(self, errors: list[str]) -> None:
        self._syncing_files = True
        try:
            self.file_tree.delete(*self.file_tree.get_children())
            self._file_count_var.set("0 个文件")
            self._selected_file = None
        finally:
            self._syncing_files = False
        self._preview_title_var.set("校验失败 · 无法生成代码")
        self._preview_meta_var.set(f"{len(errors)} 项错误")
        text = "代码生成前需要修复以下工作区校验问题：\n\n" + "\n".join(f"  {i}. {err}" for i, err in enumerate(errors, start=1))
        text += "\n\n常见原因：流程不是单链、流程引用了已删除的类、类名/属性名不合法、实例引用了不存在的类等。\n请回到对应标签页修复后，再点击「重新生成预览」。"
        theme.set_text(self.preview_text, text, readonly=True)

    def _show_selected_file(self) -> None:
        name = self._selected_file
        if name is None or name not in self._files:
            self._preview_title_var.set("代码预览")
            self._preview_meta_var.set("")
            theme.set_text(self.preview_text, "暂无预览内容。", readonly=True)
            return
        content = self._files[name]
        line_count = content.count("\n") + (0 if content.endswith("\n") or not content else 1)
        self._preview_title_var.set(f"预览 · {name}")
        self._preview_meta_var.set(f"{line_count} 行 · {len(content.encode('utf-8'))} 字节 · UTF-8")
        theme.set_text(self.preview_text, content, readonly=True)
        self.preview_text.yview_moveto(0.0)
        self.preview_text.xview_moveto(0.0)

    def _on_file_select(self, _event: Any = None) -> None:
        if self._syncing_files:
            return
        selection = self.file_tree.selection()
        if not selection:
            return
        name = selection[0]
        if name != self._selected_file:
            self._selected_file = name
            self._show_selected_file()

    # ------------------------------------------------------------------
    # Export / run
    # ------------------------------------------------------------------
    def _target_dir(self) -> Path:
        raw = self._export_dir_var.get().strip()
        if not raw:
            raise ValueError("导出目录不能为空。")
        return Path(raw).expanduser().resolve()

    def _do_export(self) -> Any:
        target = self._target_dir()
        result = self.workspace.export_python(target)
        self._export_dir_var.set(str(result.output_dir))
        self._files = dict(result.files)
        self._validation_errors = []
        self._selected_file = self._selected_file if self._selected_file in self._files else ("main.py" if "main.py" in self._files else next(iter(self._files), None))
        self._last_signature = _snapshot_signature(self.workspace.snapshot)
        self._last_export_signature = self._last_signature
        self._last_export_dir = result.output_dir
        self._populate_file_tree()
        self._update_action_buttons(can_export=True)
        self._set_state(f"✓ 已导出 · {len(result.files)} 个文件", "success")
        return result

    def _on_export(self) -> None:
        if self._running:
            return
        try:
            result = self._do_export()
        except ValidationError as exc:
            self._validation_errors = list(exc.errors)
            self._set_state("✗ 校验失败 · 无法导出", "error")
            self._render_validation_errors(self._validation_errors)
            self._update_action_buttons(can_export=False)
            self._run_status_var.set("导出失败")
            if self._run_status_label is not None:
                self._run_status_label.configure(fg=theme.DANGER)
            self._append_console("✗ 导出失败（校验错误）：\n" + "\n".join(f"  - {e}" for e in self._validation_errors))
            messagebox.showerror("无法导出 Python 包", "\n".join(self._validation_errors), parent=self)
            self.app.set_status("导出失败：工作区校验未通过。", kind="error")
            return
        except Exception as exc:  # noqa: BLE001
            self._set_state("✗ 导出失败", "error")
            self._append_console(f"✗ 导出失败：{exc}")
            messagebox.showerror("导出失败", str(exc), parent=self)
            self.app.set_status(f"导出失败：{exc}", kind="error")
            return
        self._run_status_var.set("已导出")
        if self._run_status_label is not None:
            self._run_status_label.configure(fg=theme.SUCCESS)
        self._append_console(
            f"✓ 已导出 {len(result.files)} 个文件到：\n{result.output_dir}\n"
            + "\n".join(f"  - {name}（{len(content.encode('utf-8'))} 字节）" for name, content in result.files.items())
        )
        self.app.set_status(f"已导出 Python 包到 {result.output_dir}（{len(result.files)} 个文件）。")
        self.app.notify_change("code_export")

    def _on_run_main(self) -> None:
        if self._running:
            return
        try:
            result = self._do_export()
        except ValidationError as exc:
            self._validation_errors = list(exc.errors)
            self._set_state("✗ 校验失败 · 无法运行", "error")
            self._render_validation_errors(self._validation_errors)
            self._update_action_buttons(can_export=False)
            messagebox.showerror("无法运行 main.py", "\n".join(self._validation_errors), parent=self)
            return
        except Exception as exc:  # noqa: BLE001
            self._set_state("✗ 导出失败", "error")
            self._append_console(f"✗ 导出失败：{exc}")
            self.app.set_status(f"导出失败：{exc}", kind="error")
            return
        self._running = True
        self._update_action_buttons(can_export=True)
        self.run_button.configure(text="运行中…")
        self._run_status_var.set("运行中…")
        if self._run_status_label is not None:
            self._run_status_label.configure(fg=theme.WARNING)
        self._clear_console()
        self._append_console(f"$ {Path(sys.executable).name} {result.main_path}\n工作目录：{result.output_dir}\n")
        self.app.set_status("正在运行导出的 main.py …")
        started = time.perf_counter()

        def worker() -> None:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUTF8"] = "1"
            env.setdefault("PYDANTIC_AI_NO_BANNER", "1")
            env.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
            try:
                proc = subprocess.run(
                    [sys.executable, str(result.main_path)],
                    cwd=str(result.output_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                    timeout=120,
                )
                elapsed = round(time.perf_counter() - started, 3)
                self._event_queue.put(("done", proc.returncode, proc.stdout, proc.stderr, elapsed))
            except Exception as exc:  # noqa: BLE001
                elapsed = round(time.perf_counter() - started, 3)
                self._event_queue.put(("error", str(exc), elapsed))

        threading.Thread(target=worker, name="run-generated-main", daemon=True).start()

    def _drain_worker_events(self) -> None:
        try:
            while True:
                message = self._event_queue.get_nowait()
                kind = message[0]
                if kind == "done":
                    _, returncode, stdout, stderr, elapsed = message
                    self._on_run_finished(returncode, stdout, stderr, elapsed)
                elif kind == "error":
                    _, error, elapsed = message
                    self._on_run_error(error, elapsed)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self._drain_after_id = self.after(50, self._drain_worker_events)

    def _finish_run_controls(self) -> None:
        self._running = False
        self.run_button.configure(text="▶ 运行 main.py")
        self._update_action_buttons(can_export=True)

    def _on_run_finished(self, returncode: int, stdout: str, stderr: str, elapsed: float) -> None:
        self._finish_run_controls()
        if stdout.strip():
            self._append_console("── stdout ──\n" + stdout.rstrip("\n"))
        if stderr.strip():
            self._append_console("── stderr ──\n" + stderr.rstrip("\n"))
        if returncode == 0:
            self._append_console(f"\n✓ main.py 退出码 0 · 耗时 {elapsed:.2f} 秒")
            self._run_status_var.set(f"✓ 运行成功 · {elapsed:.2f}s")
            if self._run_status_label is not None:
                self._run_status_label.configure(fg=theme.SUCCESS)
            self.app.set_status(f"导出的 main.py 运行成功（退出码 0，耗时 {elapsed:.2f} 秒）。")
        else:
            self._append_console(f"\n✗ main.py 退出码 {returncode} · 耗时 {elapsed:.2f} 秒")
            self._run_status_var.set(f"✗ 运行失败 · 退出码 {returncode}")
            if self._run_status_label is not None:
                self._run_status_label.configure(fg=theme.DANGER)
            self.app.set_status(f"导出的 main.py 运行失败（退出码 {returncode}）。", kind="error")

    def _on_run_error(self, error: str, elapsed: float) -> None:
        self._finish_run_controls()
        self._append_console(f"✗ 无法运行 main.py：{error}\n耗时 {elapsed:.2f} 秒")
        self._run_status_var.set("✗ 运行异常")
        if self._run_status_label is not None:
            self._run_status_label.configure(fg=theme.DANGER)
        self.app.set_status(f"运行 main.py 异常：{error}", kind="error")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _copy_export_path(self) -> None:
        raw = self._export_dir_var.get().strip()
        try:
            self.clipboard_clear()
            self.clipboard_append(raw)
            self.app.set_status(f"已复制导出路径：{raw}")
        except Exception as exc:  # noqa: BLE001
            self.app.set_status(f"复制失败：{exc}", kind="error")

    def _open_export_dir(self) -> None:
        try:
            target = self._target_dir()
        except Exception as exc:  # noqa: BLE001
            self.app.set_status(f"导出路径无效：{exc}", kind="error")
            return
        if not target.exists():
            messagebox.showinfo("打开导出目录", f"导出目录尚不存在：\n{target}\n\n请先点击「导出 Python 包」。", parent=self)
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            self.app.set_status(f"已在文件管理器中打开：{target}")
        except Exception as exc:  # noqa: BLE001
            self.app.set_status(f"无法打开导出目录：{exc}", kind="error")

    def _maybe_mark_dirty(self) -> None:
        signature = _snapshot_signature(self.workspace.snapshot)
        if self._running:
            return
        if not self._files and self._validation_errors:
            # Already in validation-error state; keep showing errors unless changed.
            if signature != self._last_signature:
                self._set_state("● 工作区已变化 · 点击重新生成", "warning")
            return
        if signature != self._last_signature:
            self._set_state("● 工作区已变化 · 切回本页自动刷新", "warning")
        elif self._last_export_signature == signature and self._last_export_dir is not None:
            self._set_state(f"✓ 已导出 · {self._last_export_dir.name}", "success")
        else:
            self._set_state("✓ 校验通过 · 预览已更新", "success")

    # ------------------------------------------------------------------
    # App integration
    # ------------------------------------------------------------------
    def on_workspace_changed(self, source: str) -> None:
        if source == "code_export":
            return
        self._maybe_mark_dirty()

    def on_show(self) -> None:
        signature = _snapshot_signature(self.workspace.snapshot)
        if signature != self._last_signature or (not self._files and not self._validation_errors):
            self.regenerate(silent=True)
        else:
            self._maybe_mark_dirty()

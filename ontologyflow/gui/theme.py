"""Dark ttk theme and reusable visual tokens for the native Tkinter UI."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Any

from ontologyflow.core.permissions import (
    AGENT,
    BFO_KIND,
    BOSS_VIEW,
    DOMAIN_MODEL,
    EMPLOYEE_VIEW,
    KINDS,
    REPOSITORY,
    SERVICE,
)

# ---------------------------------------------------------------------------
# Color tokens
# ---------------------------------------------------------------------------
BG = "#08111F"
BG_DEEP = "#060D18"
HEADER_BG = "#0B1628"
PANEL = "#0F1B2E"
PANEL_ALT = "#15243B"
PANEL_HOVER = "#1B2F4A"
INPUT_BG = "#0B1526"
BORDER = "#243752"
BORDER_LIGHT = "#31486A"
TEXT = "#E8F0FB"
TEXT_SOFT = "#C3D2E6"
MUTED = "#88A0BE"
MUTED_DIM = "#607893"
ACCENT = "#38BDF8"
ACCENT_STRONG = "#0EA5E9"
ACCENT_SOFT = "#12344C"
INDIGO = "#818CF8"
SUCCESS = "#34D399"
SUCCESS_BG = "#0F3229"
WARNING = "#FBBF24"
WARNING_BG = "#3A2C0E"
DANGER = "#F87171"
DANGER_BG = "#3B1820"
PURPLE = "#C084FC"

KIND_COLORS: dict[str, str] = {
    BFO_KIND: KINDS[BFO_KIND].color,
    DOMAIN_MODEL: KINDS[DOMAIN_MODEL].color,
    REPOSITORY: KINDS[REPOSITORY].color,
    SERVICE: KINDS[SERVICE].color,
    BOSS_VIEW: KINDS[BOSS_VIEW].color,
    EMPLOYEE_VIEW: KINDS[EMPLOYEE_VIEW].color,
    AGENT: KINDS[AGENT].color,
}

BFO_BRANCH_COLORS = {
    "BFO:0000002": "#34D399",  # continuant
    "BFO:0000003": "#FBBF24",  # occurrent
    "BFO:0000001": "#94A3B8",  # entity
}

_FONT_FAMILY = "Microsoft YaHei UI"
_MONO_FAMILY = "Cascadia Mono"
_FONTS_READY = False


def blend(color: str, base: str = PANEL, alpha: float = 0.18) -> str:
    """Blend ``color`` over ``base`` (hex strings) by ``alpha``."""
    try:
        cr, cg, cb = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
        br, bg_, bb = int(base[1:3], 16), int(base[3:5], 16), int(base[5:7], 16)
        r = round(cr * alpha + br * (1 - alpha))
        g = round(cg * alpha + bg_ * (1 - alpha))
        b = round(cb * alpha + bb * (1 - alpha))
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return base


def font(size: int = 10, weight: str = "normal", *, family: str | None = None) -> tuple[Any, ...]:
    return (family or _FONT_FAMILY, size, weight)


def mono(size: int = 10, weight: str = "normal") -> tuple[Any, ...]:
    return (_MONO_FAMILY, size, weight)


def init_theme(root: tk.Tk) -> ttk.Style:
    """Configure fonts and the ttk ``clam`` theme on ``root``."""
    global _FONT_FAMILY, _MONO_FAMILY, _FONTS_READY
    if not _FONTS_READY:
        families = set(tkfont.families(root))
        for candidate in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "PingFang SC", "Noto Sans CJK SC"):
            if candidate in families:
                _FONT_FAMILY = candidate
                break
        for candidate in ("Cascadia Mono", "Cascadia Code", "Consolas", "Courier New"):
            if candidate in families:
                _MONO_FAMILY = candidate
                break
        _FONTS_READY = True

    root.configure(bg=BG)
    root.option_add("*Font", font(10))
    root.option_add("*TCombobox*Listbox.background", PANEL_ALT)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_SOFT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    root.option_add("*TCombobox*Listbox.font", font(10))
    root.option_add("*Menu.background", PANEL_ALT)
    root.option_add("*Menu.foreground", TEXT)
    root.option_add("*Menu.activeBackground", ACCENT_SOFT)
    root.option_add("*Menu.activeForeground", TEXT)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=BG, foreground=TEXT, font=font(10), bordercolor=BORDER, focuscolor=ACCENT)
    style.configure("TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("PanelAlt.TFrame", background=PANEL_ALT)
    style.configure("Header.TFrame", background=HEADER_BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Panel.TLabel", background=PANEL, foreground=TEXT)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED)
    style.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED, font=font(9))
    style.configure("Hint.TLabel", background=PANEL, foreground=MUTED, font=font(9))
    style.configure("Title.TLabel", background=BG, foreground=TEXT, font=font(13, "bold"))
    style.configure("Subtitle.TLabel", background=BG, foreground=MUTED, font=font(9))
    style.configure("PanelTitle.TLabel", background=PANEL, foreground=TEXT, font=font(11, "bold"))
    style.configure("Section.TLabel", background=PANEL, foreground=ACCENT, font=font(10, "bold"))
    style.configure("TButton", background=PANEL_ALT, foreground=TEXT, bordercolor=BORDER, lightcolor=PANEL_ALT,
                    darkcolor=PANEL_ALT, padding=(12, 7), relief="flat", font=font(10), focusthickness=0)
    style.map(
        "TButton",
        background=[("disabled", "#101B2C"), ("pressed", "#22395A"), ("active", "#22395A")],
        foreground=[("disabled", MUTED_DIM), ("active", TEXT)],
        bordercolor=[("active", BORDER_LIGHT)],
    )
    style.configure("Accent.TButton", background=ACCENT, foreground="#04121F", bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT, padding=(14, 7), font=font(10, "bold"), relief="flat")
    style.map(
        "Accent.TButton",
        background=[("disabled", "#1B3B50"), ("pressed", "#7DD3FC"), ("active", "#7DD3FC")],
        foreground=[("disabled", MUTED_DIM), ("active", "#04121F")],
    )
    style.configure("Danger.TButton", background="#3A1B25", foreground="#FCA5A5", bordercolor="#5B2A37",
                    lightcolor="#3A1B25", darkcolor="#3A1B25", padding=(12, 7), font=font(10), relief="flat")
    style.map(
        "Danger.TButton",
        background=[("disabled", "#21141B"), ("pressed", "#5A2230"), ("active", "#5A2230")],
        foreground=[("disabled", MUTED_DIM), ("active", "#FECACA")],
    )
    style.configure("Ghost.TButton", background=PANEL, foreground=MUTED, bordercolor=BORDER,
                    lightcolor=PANEL, darkcolor=PANEL, padding=(8, 4), font=font(9), relief="flat")
    style.map("Ghost.TButton", background=[("active", PANEL_HOVER)], foreground=[("active", TEXT)])
    style.configure("Tiny.TButton", background=PANEL_ALT, foreground=TEXT, padding=(7, 3), font=font(9), relief="flat")
    style.map("Tiny.TButton", background=[("active", PANEL_HOVER)])

    style.configure("TEntry", fieldbackground=INPUT_BG, foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=(8, 6), relief="flat")
    style.map(
        "TEntry",
        bordercolor=[("focus", ACCENT)],
        lightcolor=[("focus", ACCENT)],
        fieldbackground=[("disabled", "#0C1626"), ("readonly", "#0C1626")],
        foreground=[("disabled", MUTED)],
    )
    style.configure("TCombobox", fieldbackground=INPUT_BG, background=PANEL_ALT, foreground=TEXT, arrowcolor=MUTED,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, padding=(8, 6), relief="flat")
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", INPUT_BG), ("disabled", "#0C1626")],
        foreground=[("readonly", TEXT), ("disabled", MUTED)],
        selectbackground=[("readonly", INPUT_BG)],
        selectforeground=[("readonly", TEXT)],
        bordercolor=[("focus", ACCENT)],
        arrowcolor=[("active", ACCENT)],
    )
    style.configure("TSpinbox", fieldbackground=INPUT_BG, foreground=TEXT, arrowcolor=MUTED, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=(6, 5))
    style.configure("TCheckbutton", background=PANEL, foreground=TEXT, indicatorcolor=PANEL_ALT,
                    indicatorbackground=PANEL_ALT, focuscolor=PANEL)
    style.map("TCheckbutton", background=[("active", PANEL)], indicatorcolor=[("selected", ACCENT)])

    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(18, 8, 0, 0))
    style.configure("TNotebook.Tab", background=HEADER_BG, foreground=MUTED, borderwidth=0, padding=(20, 10),
                    font=font(10, "bold"), focuscolor=HEADER_BG)
    style.map(
        "TNotebook.Tab",
        background=[("selected", PANEL), ("active", PANEL_ALT), ("disabled", HEADER_BG)],
        foreground=[("selected", ACCENT), ("active", TEXT), ("disabled", MUTED_DIM)],
        padding=[("selected", (20, 10))],
    )

    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=PANEL, darkcolor=PANEL, rowheight=29, font=font(10), relief="flat")
    style.map("Treeview", background=[("selected", "#1D3B5C")], foreground=[("selected", "#FFFFFF")])
    style.configure("Treeview.Heading", background="#0C1729", foreground=MUTED, relief="flat", borderwidth=0,
                    font=font(9, "bold"), padding=(8, 7))
    style.map("Treeview.Heading", background=[("active", PANEL_ALT)], foreground=[("active", TEXT)])

    style.configure("Vertical.TScrollbar", background=PANEL_ALT, troughcolor=PANEL, bordercolor=PANEL,
                    arrowcolor=MUTED, lightcolor=PANEL_ALT, darkcolor=PANEL_ALT, gripcount=0, relief="flat", width=12)
    style.map("Vertical.TScrollbar", background=[("active", BORDER_LIGHT), ("pressed", ACCENT_SOFT)])
    style.configure("Horizontal.TScrollbar", background=PANEL_ALT, troughcolor=PANEL, bordercolor=PANEL,
                    arrowcolor=MUTED, lightcolor=PANEL_ALT, darkcolor=PANEL_ALT, gripcount=0, relief="flat", width=12)
    style.map("Horizontal.TScrollbar", background=[("active", BORDER_LIGHT), ("pressed", ACCENT_SOFT)])
    style.configure("TPanedwindow", background=BG)
    style.configure("Sash", sashthickness=8, gripcount=0, background=BG)
    style.configure("TSeparator", background=BORDER)
    style.configure("TLabelframe", background=PANEL, foreground=ACCENT, bordercolor=BORDER, relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=PANEL, foreground=ACCENT, font=font(10, "bold"))
    return style


# ---------------------------------------------------------------------------
# Widget helpers
# ---------------------------------------------------------------------------

def card(parent: tk.Misc, *, bg: str = PANEL, padx: int = 0, pady: int = 0, **kwargs: Any) -> tk.Frame:
    frame = tk.Frame(
        parent,
        bg=bg,
        highlightbackground=BORDER,
        highlightcolor=BORDER,
        highlightthickness=1,
        bd=0,
        padx=padx,
        pady=pady,
        **kwargs,
    )
    return frame


def text_widget(parent: tk.Misc, *, height: int = 5, width: int = 20, mono_font: bool = False,
                wrap: str = "word", **kwargs: Any) -> tk.Text:
    widget = tk.Text(
        parent,
        height=height,
        width=width,
        bg=INPUT_BG,
        fg=TEXT,
        insertbackground=TEXT,
        selectbackground="#24507A",
        selectforeground="#FFFFFF",
        relief="flat",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=ACCENT,
        padx=10,
        pady=8,
        wrap=wrap,
        undo=True,
        font=mono(10) if mono_font else font(10),
        **kwargs,
    )
    return widget


def make_readonly_text(parent: tk.Misc, *, height: int = 6, width: int = 20, mono_font: bool = True,
                       wrap: str = "word", **kwargs: Any) -> tk.Text:
    widget = text_widget(parent, height=height, width=width, mono_font=mono_font, wrap=wrap, **kwargs)
    widget.configure(state="disabled", cursor="arrow")
    return widget


def set_text(widget: tk.Text, content: str, *, readonly: bool = False) -> None:
    if readonly:
        widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", content)
    if readonly:
        widget.configure(state="disabled")


def badge(parent: tk.Misc, text: str, color: str, *, bg: str | None = None, size: int = 9) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=bg or blend(color, PANEL, 0.2),
        fg=color,
        font=font(size, "bold"),
        padx=8,
        pady=2,
        bd=0,
    )


class Tooltip:
    """Lightweight hover tooltip for Tk widgets."""

    def __init__(self, widget: tk.Misc, text: str = "", delay: int = 450):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._after_id: str | None = None
        self._window: tk.Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def set_text(self, text: str) -> None:
        self.text = text

    def _schedule(self, _event: Any = None) -> None:
        self._cancel()
        if self.text:
            self._after_id = self.widget.after(self.delay, self._show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self) -> None:
        if self._window is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 16
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        except Exception:
            return
        win = tk.Toplevel(self.widget)
        win.wm_overrideredirect(True)
        win.configure(bg=BORDER_LIGHT)
        label = tk.Label(
            win,
            text=self.text,
            bg=PANEL_ALT,
            fg=TEXT,
            font=font(9),
            justify="left",
            wraplength=360,
            padx=10,
            pady=6,
        )
        label.pack(padx=1, pady=1)
        win.wm_geometry(f"+{x}+{y}")
        self._window = win

    def _hide(self, _event: Any = None) -> None:
        self._cancel()
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass
            self._window = None

"""Reusable Tk widgets shared by the tab views."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from ontologyflow.gui import theme


class ScrollableFrame(tk.Frame):
    """A vertically scrollable container whose inner frame has the canvas width.

    Put child widgets into ``self.inner``.  The inner frame uses ``theme.PANEL`` as
    background so it blends into cards and side panels.
    """

    def __init__(self, parent: tk.Misc, *, bg: str = theme.PANEL, height: int | None = None, **kwargs: Any):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self._bg = bg
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, height=height or 100)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.inner = tk.Frame(self.canvas, bg=bg)
        self._window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        # A single application-level binding per scroll frame; the handler checks
        # whether the pointer is inside this widget, so nested / sibling frames and
        # Text widgets keep their own wheel behaviour.
        top = self.winfo_toplevel()
        top.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _on_inner_configure(self, _event: Any = None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: Any) -> None:
        self.canvas.itemconfigure(self._window_id, width=event.width)

    def _pointer_inside(self) -> bool:
        try:
            x, y = self.winfo_pointerxy()
            widget = self.winfo_containing(x, y)
        except Exception:
            return False
        current = widget
        while current is not None:
            if current is self:
                return True
            current = getattr(current, "master", None)
        return False

    def _on_mousewheel(self, event: Any) -> None:
        if not self.winfo_exists() or not self._pointer_inside():
            return
        # If the pointer is over an inner Text widget, let the Text scroll itself.
        try:
            x, y = self.winfo_pointerxy()
            hovered = self.winfo_containing(x, y)
        except Exception:
            hovered = None
        if isinstance(hovered, tk.Text):
            return
        # Let canvas widgets (flowchart / ontology canvas) use the wheel for zoom.
        current = hovered
        while current is not None and current is not self:
            if isinstance(current, tk.Canvas):
                return
            current = getattr(current, "master", None)
        delta = int(-event.delta / 120) if event.delta else 0
        if delta == 0:
            return
        bbox = self.canvas.bbox("all")
        if bbox is None or (bbox[3] - bbox[1]) <= self.canvas.winfo_height():
            return
        self.canvas.yview_scroll(delta * 2, "units")

    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0.0)


def labeled_entry(
    parent: tk.Misc,
    label: str,
    variable: tk.StringVar,
    *,
    bg: str = theme.PANEL,
    width: int = 20,
    hint: str | None = None,
) -> ttk.Entry:
    wrapper = tk.Frame(parent, bg=bg)
    wrapper.pack(fill="x", pady=(0, 8))
    tk.Label(wrapper, text=label, bg=bg, fg=theme.MUTED, font=theme.font(9), anchor="w").pack(fill="x")
    entry = ttk.Entry(wrapper, textvariable=variable, width=width)
    entry.pack(fill="x", pady=(3, 0))
    if hint:
        tk.Label(wrapper, text=hint, bg=bg, fg=theme.MUTED_DIM, font=theme.font(8), anchor="w", justify="left").pack(
            fill="x", pady=(2, 0)
        )
    return entry


def make_tree(
    parent: tk.Misc,
    columns: tuple[tuple[str, str, int, str], ...],
    *,
    show: str = "headings",
    height: int = 8,
    selectmode: str = "browse",
    tree_column: tuple[str, int, str] | None = None,
) -> tuple[tk.Frame, ttk.Treeview]:
    """Create a styled Treeview inside a frame with a vertical scrollbar.

    ``columns`` entries are ``(id, heading, width, anchor)``.  ``tree_column`` is an
    optional ``(heading, width, anchor)`` for the ``#0`` tree column.
    """
    wrapper = tk.Frame(parent, bg=theme.PANEL, highlightthickness=0, bd=0)
    wrapper.grid_rowconfigure(0, weight=1)
    wrapper.grid_columnconfigure(0, weight=1)
    column_ids = [col[0] for col in columns]
    tree = ttk.Treeview(wrapper, columns=column_ids, show=show, height=height, selectmode=selectmode)
    if tree_column is not None:
        tree.heading("#0", text=tree_column[0], anchor="w")
        tree.column("#0", width=tree_column[1], minwidth=80, anchor=tree_column[2], stretch=True)
    for col_id, heading, width, anchor in columns:
        tree.heading(col_id, text=heading, anchor=anchor)
        tree.column(col_id, width=width, minwidth=40, anchor=anchor, stretch=True)
    scroll = ttk.Scrollbar(wrapper, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    return wrapper, tree


def bind_mousewheel(widget: tk.Misc, callback: Callable[[Any], None]) -> None:
    widget.bind("<MouseWheel>", callback, add="+")

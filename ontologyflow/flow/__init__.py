"""Flow engine package.

Imports that depend on the application service layer are lazy so the core code
generator can import ``ontologyflow.flow.chain`` without creating a cycle.
"""

from __future__ import annotations

from typing import Any

from ontologyflow.flow.chain import FlowChainError, ordered_flow_nodes
from ontologyflow.flow.definitions import FlowDeps, FlowRunResult, FlowState

__all__ = [
    "FlowChainError",
    "ordered_flow_nodes",
    "FlowDeps",
    "FlowState",
    "FlowRunResult",
    "FlowRunner",
    "run_flow_snapshot",
    "append_class_chain",
    "append_default_chain",
    "chain_hint",
    "ToolResult",
    "ToolRuntime",
]

_LAZY = {
    "FlowRunner": ("ontologyflow.flow.runner", "FlowRunner"),
    "run_flow_snapshot": ("ontologyflow.flow.runner", "run_flow_snapshot"),
    "append_class_chain": ("ontologyflow.flow.templates", "append_class_chain"),
    "append_default_chain": ("ontologyflow.flow.templates", "append_default_chain"),
    "chain_hint": ("ontologyflow.flow.templates", "chain_hint"),
    "ToolResult": ("ontologyflow.flow.tools", "ToolResult"),
    "ToolRuntime": ("ontologyflow.flow.tools", "ToolRuntime"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY.get(name)
    if target is None:
        raise AttributeError(name)
    module_name, attr = target
    import importlib

    module = importlib.import_module(module_name)
    return getattr(module, attr)

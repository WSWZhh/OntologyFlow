"""Runtime data structures for pydantic-graph flow execution."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from ontologyflow.flow.tools import ToolRuntime


@dataclass
class FlowState:
    """Mutable state threaded through every pydantic-graph step."""

    data: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    failed_node_id: str | None = None


@dataclass
class FlowDeps:
    """Dependencies injected into every generated step function."""

    tool_runtime: "ToolRuntime"


@dataclass
class FlowRunResult:
    """Serializable outcome of one flow execution."""

    flow_id: str
    flow_name: str
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    duration_ms: float = 0.0
    initial_data: dict[str, Any] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "flow_id": self.flow_id,
            "flow": self.flow_name,
            "flow_name": self.flow_name,
            "ok": self.ok,
            "data": self.data,
            "output": self.output,
            "trace": self.trace,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "initial_data": self.initial_data,
            "steps": self.steps,
        }

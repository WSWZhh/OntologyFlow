"""Compile a visual single-chain flow into a pydantic-graph pipeline and run it.

Each node in the editor becomes one async step dynamically registered with
``pydantic_graph.GraphBuilder``.  Steps call the shared ``ToolRuntime`` which in turn
may invoke Pydantic AI agents with permission-checked tools, so the visual flow and
the agent runtime share one execution choke point.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic_graph import GraphBuilder, StepContext

from ontologyflow.core.model import FlowSpec, StudioSnapshot
from ontologyflow.core.ontology import get_class
from ontologyflow.flow.chain import FlowChainError, ordered_flow_nodes
from ontologyflow.flow.definitions import FlowDeps, FlowRunResult, FlowState
from ontologyflow.flow.tools import ToolRuntime
from ontologyflow.services.workspace import StudioWorkspace

ProgressCallback = Callable[[dict[str, Any]], None]


class FlowStepError(RuntimeError):
    """Raised inside a graph step; captured into ``FlowRunResult.error``."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FlowRunner:
    """Executes ``FlowSpec`` objects using the current workspace snapshot."""

    def __init__(self, workspace: StudioWorkspace, tool_runtime: ToolRuntime | None = None):
        self.workspace = workspace
        self.tool_runtime = tool_runtime or ToolRuntime(workspace)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    def build_steps(self, flow: FlowSpec) -> list[dict[str, Any]]:
        """Return the ordered, validated execution steps of a flow."""
        ordered = ordered_flow_nodes(flow, self.workspace.snapshot.classes)
        steps: list[dict[str, Any]] = []
        for index, node in enumerate(ordered, start=1):
            cls = get_class(self.workspace.snapshot.classes, node.class_id)
            assert cls is not None
            steps.append(
                {
                    "index": index,
                    "id": node.id,
                    "label": node.label,
                    "description": node.description,
                    "class_id": cls.id,
                    "class_name": cls.name,
                    "python_name": self.workspace.runtime.python_name_for(cls.id),
                    "kind": cls.kind,
                    "role": cls.agent_role,
                    "operation": node.operation,
                    "params": dict(node.params),
                }
            )
        return steps

    def validate_flow(self, flow: FlowSpec) -> tuple[bool, str | None]:
        try:
            self.build_steps(flow)
            return True, None
        except FlowChainError as exc:
            return False, str(exc)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def _make_step(
        self,
        step: dict[str, Any],
        progress: ProgressCallback | None = None,
        invoke: Callable[[dict[str, Any], FlowState], Any] | None = None,
    ):
        async def run_step(ctx: StepContext[FlowState, FlowDeps, dict]) -> dict[str, Any]:
            state = ctx.state
            payload = dict(state.data)
            params = step.get("params") or {}
            if params:
                payload = {**payload, **params}
            if progress is not None:
                try:
                    progress({"event": "step_start", "step": step})
                except Exception:
                    pass
            started = time.perf_counter()
            try:
                if invoke is not None:
                    result = await invoke(payload, state)
                else:
                    result = await ctx.deps.tool_runtime.execute(
                        step["class_id"],
                        step["operation"],
                        payload,
                        caller_key=None,
                        depth=0,
                    )
                if invoke is not None:
                    ok = True
                    error = None
                    error_code = None
                    output = result if isinstance(result, dict) else {"result": result}
                else:
                    ok = bool(result.ok)
                    error = result.error
                    error_code = result.error_code
                    output = dict(result.output or {})
            except Exception as exc:  # noqa: BLE001 - surfaced as a failed step
                ok = False
                error = str(exc)
                error_code = "exception"
                output = {"error": str(exc)}
            elapsed = round((time.perf_counter() - started) * 1000, 3)
            event = {
                "index": step["index"],
                "node_id": step["id"],
                "label": step["label"],
                "class_id": step["class_id"],
                "class_name": step["class_name"],
                "kind": step["kind"],
                "role": step.get("role"),
                "operation": step["operation"],
                "ok": ok,
                "error": error,
                "error_code": error_code,
                "output": output,
                "duration_ms": elapsed,
                "params": dict(params),
            }
            state.trace.append(event)
            if progress is not None:
                try:
                    progress({"event": "step_end", "step": event})
                except Exception:
                    pass
            if not ok:
                state.error = f"步骤「{step['label']}」失败：{error}"
                state.failed_node_id = step["id"]
                raise FlowStepError(state.error)
            merged = {**state.data, **output}
            state.data = merged
            return merged

        run_step.__name__ = f"step_{step['id']}"
        run_step.__qualname__ = run_step.__name__
        return run_step

    async def run(
        self,
        flow_id: str,
        initial_data: dict[str, Any] | None = None,
        *,
        progress: ProgressCallback | None = None,
    ) -> FlowRunResult:
        flow = self.workspace.flow_by_id(flow_id)
        if flow is None:
            return FlowRunResult(
                flow_id=flow_id,
                flow_name="",
                ok=False,
                error=f"找不到流程：{flow_id}",
            )
        base_data = dict(flow.sample_input) if initial_data is None else dict(initial_data)
        started = time.perf_counter()
        try:
            steps = self.build_steps(flow)
        except FlowChainError as exc:
            return FlowRunResult(
                flow_id=flow.id,
                flow_name=flow.name,
                ok=False,
                data=base_data,
                output=base_data,
                error=str(exc),
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
                initial_data=base_data,
            )

        state = FlowState(data=dict(base_data), trace=[])
        deps = FlowDeps(tool_runtime=self.tool_runtime)
        builder = GraphBuilder(
            name=flow.id,
            state_type=FlowState,
            deps_type=FlowDeps,
            input_type=dict,
            output_type=dict,
            auto_instrument=False,
        )
        step_nodes = []
        for step in steps:
            step_nodes.append(
                builder.step(
                    call=self._make_step(step, progress=progress),
                    node_id=step["id"],
                    label=step["label"],
                )
            )
        builder.add_edge(builder.start_node, step_nodes[0])
        for left, right in zip(step_nodes, step_nodes[1:]):
            builder.add_edge(left, right)
        builder.add_edge(step_nodes[-1], builder.end_node)
        graph = builder.build()

        error: str | None = None
        output: dict[str, Any] = dict(state.data)
        try:
            output = await graph.run(
                state=state,
                deps=deps,
                inputs=dict(base_data),
                infer_name=False,
            )
            output = dict(output or state.data)
        except FlowStepError as exc:
            error = str(exc)
            output = dict(state.data)
        except Exception as exc:  # noqa: BLE001
            error = f"流程执行异常：{exc}"
            output = dict(state.data)

        ok = error is None and state.error is None
        elapsed = round((time.perf_counter() - started) * 1000, 3)
        return FlowRunResult(
            flow_id=flow.id,
            flow_name=flow.name,
            ok=ok,
            data=dict(state.data),
            output=output if ok else dict(state.data),
            trace=list(state.trace),
            error=error or state.error,
            duration_ms=elapsed,
            initial_data=base_data,
            steps=steps,
        )

    def run_sync(
        self,
        flow_id: str,
        initial_data: dict[str, Any] | None = None,
        *,
        progress: ProgressCallback | None = None,
    ) -> FlowRunResult:
        """Synchronous convenience wrapper (must not run inside an active loop)."""
        return asyncio.run(self.run(flow_id, initial_data, progress=progress))


def run_flow_snapshot(
    snapshot: StudioSnapshot,
    flow_id: str,
    initial_data: dict[str, Any] | None = None,
) -> FlowRunResult:
    """Convenience helper for tests: run a flow against an isolated memory workspace."""
    from ontologyflow.repository.memory_repository import MemoryRepository

    workspace = StudioWorkspace(MemoryRepository(), seed_if_empty=False)
    workspace.snapshot = snapshot
    workspace._rebuild_runtime()
    return FlowRunner(workspace).run_sync(flow_id, initial_data)

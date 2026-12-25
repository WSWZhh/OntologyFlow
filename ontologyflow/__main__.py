"""CLI entry point for OntologyFlow Studio.

Examples
--------
Launch the desktop GUI:
    python -m ontologyflow

Use a real LLM for flow execution or check connectivity:
    python -m ontologyflow --model deepseek:deepseek-chat --check-ai
    python -m ontologyflow --model openai:gpt-4o-mini --run-flow flow_order_approval

Inspect normalized SQLite persistence:
    python -m ontologyflow --db-stats

Headless export and flow execution:
    python -m ontologyflow --export-only
    python -m ontologyflow --run-flow flow_order_approval
    python -m ontologyflow --backend memory --reset bfo --export-only --export-dir out
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any, Sequence

from ontologyflow import __app_name__, __version__
from ontologyflow.agents.model_config import AIConfigError
from ontologyflow.flow.runner import FlowRunner
from ontologyflow.flow.tools import ToolRuntime
from ontologyflow.repository.factory import SUPPORTED_BACKENDS, create_repository
from ontologyflow.services.workspace import StudioWorkspace


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ontologyflow",
        description=(
            f"{__app_name__} — BFO 2020 企业本体建模、整洁架构治理、"
            "Tkinter 流程图编辑、pydantic-graph 流程执行与 Pydantic AI 智能体工作台。"
        ),
    )
    parser.add_argument("--version", action="version", version=f"{__app_name__} {__version__}")
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite 数据库路径（默认：workspace/ontologyflow.db）。仅 --backend sqlite 时生效。",
    )
    parser.add_argument(
        "--export-dir",
        default=None,
        help="导出 Python 包的目录（默认：workspace/exports/generated）。",
    )
    parser.add_argument(
        "--backend",
        choices=SUPPORTED_BACKENDS,
        default="sqlite",
        help="仓储后端：sqlite（默认，持久化）或 memory（进程内临时工作区）。",
    )
    parser.add_argument(
        "--reset",
        choices=("none", "sample", "bfo"),
        default="none",
        help="启动时重置工作区：none（默认）/ sample（恢复示例）/ bfo（仅保留 36 个 BFO 2020 内置类）。",
    )
    parser.add_argument(
        "--export-only",
        action="store_true",
        help="不启动界面：生成并导出 Python 包后退出。",
    )
    parser.add_argument(
        "--run-flow",
        metavar="FLOW_ID_OR_NAME",
        default=None,
        help="不启动界面：运行指定流程（按流程 ID 或显示名称匹配），打印追踪与输出 JSON 后退出。",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "真实 LLM 模型标识，格式「提供商:模型名」，如 deepseek:deepseek-chat、"
            "openai:gpt-4o-mini、qwen:qwen-plus、ollama:qwen2.5:7b；offline 表示离线模式。"
        ),
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="API Key（仅本次进程使用，不写入数据库；推荐改用 ONTOLOGYFLOW_API_KEY 环境变量）。",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="OpenAI 兼容接口的 Base URL（仅真实模型模式使用）。",
    )
    parser.add_argument(
        "--check-ai",
        action="store_true",
        help="不启动界面：检查当前/指定 AI 模型配置并发起一次最小真实请求，成功后退出。",
    )
    parser.add_argument(
        "--db-stats",
        action="store_true",
        help="不启动界面：输出 SQLite 规范化实体表行数，并核对概念/实例/流程与工作区一致。",
    )
    return parser


def create_workspace(args: argparse.Namespace) -> StudioWorkspace:
    repository = create_repository(args.backend, args.db)
    workspace = StudioWorkspace(repository, export_dir=args.export_dir, seed_if_empty=True)
    if args.reset == "sample":
        workspace.reset_sample()
    elif args.reset == "bfo":
        workspace.reset_bfo_only()
    return workspace


def _has_ai_overrides(args: argparse.Namespace) -> bool:
    return any(
        getattr(args, name, None) is not None
        for name in ("model", "api_key", "base_url")
    )


def _apply_ai_args(runtime: Any, args: argparse.Namespace) -> None:
    if not _has_ai_overrides(args):
        return
    runtime.configure_ai(
        getattr(args, "model", None),
        api_key=getattr(args, "api_key", None),
        base_url=getattr(args, "base_url", None),
        persist=False,
    )


def export_workspace(workspace: StudioWorkspace) -> int:
    try:
        result = workspace.export_python()
    except Exception as exc:  # noqa: BLE001
        print(f"导出失败：{exc}", file=sys.stderr)
        return 1
    print(f"已导出 {len(result.files)} 个文件到：{result.output_dir}")
    for name in result.files:
        print(f"  - {name}")
    print(f"运行演示：python {result.main_path}")
    return 0


def run_flow_cli(workspace: StudioWorkspace, flow_key: str, args: argparse.Namespace | None = None) -> int:
    flow = workspace.flow_by_id(flow_key)
    if flow is None:
        flow = next((item for item in workspace.snapshot.flows if item.name == flow_key), None)
    if flow is None:
        available = ", ".join(f"{item.id}（{item.name}）" for item in workspace.snapshot.flows) or "（无流程）"
        print(f"找不到流程：{flow_key}\n可用流程：{available}", file=sys.stderr)
        return 2
    runner = FlowRunner(workspace)
    if args is not None:
        _apply_ai_args(runner.tool_runtime.agent_runtime, args)
    result = runner.run_sync(flow.id)
    print(f"流程：{result.flow_name}（{result.flow_id}）")
    for event in result.trace:
        mark = "✓" if event.get("ok") else "✗"
        print(
            f"  {event.get('index')}. {event.get('label')} "
            f"[{event.get('class_name')}.{event.get('operation')}] {mark} "
            f"{float(event.get('duration_ms', 0.0)):.2f} ms"
        )
        if not event.get("ok"):
            print(f"     错误：{event.get('error')}")
    if result.ok:
        print(f"✓ 执行成功（{result.duration_ms:.2f} ms）")
    else:
        print(f"✗ 执行失败：{result.error}")
    print("-- 输出 JSON --")
    print(json.dumps(result.output, ensure_ascii=False, indent=2, default=str))
    return 0 if result.ok else 1


def check_ai_cli(workspace: StudioWorkspace, args: argparse.Namespace) -> int:
    runtime = ToolRuntime(workspace).agent_runtime
    _apply_ai_args(runtime, args)
    status = runtime.ai_status()
    print(f"AI 模式：{status.get('description')}")
    if not status.get("offline") and not status.get("ready", True):
        print(f"✗ {status.get('error')}", file=sys.stderr)
        return 1
    if not status.get("offline"):
        print(
            f"提供商：{status.get('provider_label')} · 模型：{status.get('model_name')} · "
            f"Base URL：{status.get('base_url') or '官方默认'} · Key 来源：{status.get('api_key_source')}"
        )
    result = asyncio.run(runtime.check_connection(timeout=30.0))
    if result.get("ok"):
        print(f"✓ {result.get('message')}")
        return 0
    print(f"✗ {result.get('error')}", file=sys.stderr)
    return 1


def db_stats_cli(workspace: StudioWorkspace) -> int:
    desc = workspace.repository.describe()
    counts = dict(desc.get("counts") or {})
    snapshot = workspace.snapshot
    expected = {
        "classes": len(snapshot.classes),
        "class_attributes": sum(len(cls.attributes) for cls in snapshot.classes),
        "instances": len(snapshot.instances),
        "instance_values": sum(len(inst.values) for inst in snapshot.instances),
        "flows": len(snapshot.flows),
        "flow_nodes": sum(len(flow.nodes) for flow in snapshot.flows),
        "flow_edges": sum(len(flow.edges) for flow in snapshot.flows),
    }
    matches = all(counts.get(key, 0) == value for key, value in expected.items())
    payload = {
        "backend": desc.get("backend"),
        "location": desc.get("location"),
        "engine": desc.get("engine"),
        "storage_layout": desc.get("storage_layout", "in-memory snapshot"),
        "normalized": bool(desc.get("normalized")),
        "tables": desc.get("tables", []),
        "row_counts": counts,
        "workspace_expected": expected,
        "consistent": matches,
        "last_saved_at": desc.get("last_saved_at"),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if not matches:
        print("✗ 数据库实体表行数与工作区数据不一致。", file=sys.stderr)
        return 1
    if desc.get("normalized"):
        print(
            f"✓ SQLite 实体表已持久化：classes {counts.get('classes', 0)} 行"
            f"（属性 {counts.get('class_attributes', 0)} 行）、instances {counts.get('instances', 0)} 行"
            f"（值 {counts.get('instance_values', 0)} 行）、flows {counts.get('flows', 0)} 行。"
        )
    return 0


def enable_dpi_awareness() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main(argv: Sequence[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    headless = bool(args.export_only or args.run_flow or args.check_ai or args.db_stats)
    workspace = create_workspace(args)

    if headless:
        exit_code = 0
        try:
            if args.db_stats:
                exit_code = db_stats_cli(workspace)
            if exit_code == 0 and args.check_ai:
                exit_code = check_ai_cli(workspace, args)
            if exit_code == 0 and args.export_only:
                exit_code = export_workspace(workspace)
            if exit_code == 0 and args.run_flow:
                exit_code = run_flow_cli(workspace, args.run_flow, args)
        except AIConfigError as exc:
            print(f"AI 配置错误：{exc}", file=sys.stderr)
            exit_code = 1
        finally:
            try:
                workspace.repository.close()
            except Exception:
                pass
        return exit_code

    enable_dpi_awareness()
    from ontologyflow.gui.app import OntologyFlowApp

    ai_overrides = (
        {
            "model": args.model,
            "api_key": args.api_key,
            "base_url": args.base_url,
        }
        if _has_ai_overrides(args)
        else None
    )
    try:
        app = OntologyFlowApp(workspace, ai_overrides=ai_overrides)
    except AIConfigError as exc:
        print(f"AI 配置错误：{exc}", file=sys.stderr)
        try:
            workspace.repository.close()
        except Exception:
            pass
        return 1
    except Exception:
        try:
            workspace.repository.close()
        except Exception:
            pass
        raise
    app.mainloop()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

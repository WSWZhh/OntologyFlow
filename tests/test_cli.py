"""CLI entry point: headless export, flow execution, reset and errors."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from ontologyflow import __app_name__, __version__
from ontologyflow.__main__ import build_parser, create_workspace, main
from ontologyflow.repository.sqlite_repository import SqliteRepository
from ontologyflow.services.workspace import StudioWorkspace


def test_parser_defaults_and_version(capsys) -> None:
    parser = build_parser()
    args = parser.parse_args([])
    assert args.backend == "sqlite"
    assert args.reset == "none"
    assert args.db is None
    assert args.export_dir is None
    assert args.export_only is False
    assert args.run_flow is None
    assert args.model is None
    assert args.api_key is None
    assert args.base_url is None
    assert args.check_ai is False
    assert args.db_stats is False

    args = parser.parse_args(
        ["--backend", "memory", "--reset", "bfo", "--export-only", "--run-flow", "flow_order_approval", "--export-dir", "out"]
    )
    assert args.backend == "memory"
    assert args.reset == "bfo"
    assert args.export_dir == "out"
    assert args.export_only is True
    assert args.run_flow == "flow_order_approval"

    with pytest.raises(SystemExit) as excinfo:
        parser.parse_args(["--version"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert __app_name__ in captured.out
    assert __version__ in captured.out

    with pytest.raises(SystemExit):
        parser.parse_args(["--backend", "postgres"])


def test_create_workspace_reset_options(tmp_path) -> None:
    parser = build_parser()
    args = parser.parse_args(["--backend", "memory", "--reset", "bfo"])
    ws = create_workspace(args)
    assert len(ws.snapshot.classes) == 36
    assert ws.snapshot.flows == []

    args = parser.parse_args(["--backend", "memory", "--reset", "sample"])
    ws = create_workspace(args)
    assert len(ws.snapshot.classes) == 45
    assert len(ws.snapshot.flows) == 2

    db_path = tmp_path / "cli.db"
    args = parser.parse_args(["--db", str(db_path), "--reset", "sample"])
    ws = create_workspace(args)
    assert db_path.exists()
    assert len(ws.snapshot.classes) == 45
    assert ws.repository.describe()["backend"] == "sqlite"
    ws.repository.close()


def test_db_stats_reports_normalized_entities(tmp_path, capsys) -> None:
    import json

    db = tmp_path / "stats.db"
    code = main(["--db", str(db), "--db-stats"])
    assert code == 0
    captured = capsys.readouterr()
    json_text = captured.out[: captured.out.rfind("}") + 1]
    payload = json.loads(json_text)
    assert payload["normalized"] is True
    assert payload["consistent"] is True
    assert payload["row_counts"]["classes"] == 45
    assert payload["row_counts"]["instances"] == 3
    assert payload["row_counts"]["flows"] == 2
    assert payload["row_counts"]["flow_nodes"] == 9
    assert payload["row_counts"]["flow_edges"] == 7
    assert set(payload["tables"]) == {
        "classes",
        "class_attributes",
        "instances",
        "instance_values",
        "flows",
        "flow_nodes",
        "flow_edges",
    }
    assert "SQLite 实体表已持久化" in captured.out
    assert "classes 45 行" in captured.out
    assert "instances 3 行" in captured.out


def test_export_only_memory(tmp_path, capsys) -> None:
    out = tmp_path / "out"
    code = main(["--backend", "memory", "--export-only", "--export-dir", str(out)])
    assert code == 0
    assert (out / "main.py").exists()
    assert (out / "flows.py").exists()
    assert {p.name for p in out.iterdir()} == {
        "models.py",
        "business_logic.py",
        "flows.py",
        "main.py",
        "README.md",
        "__init__.py",
    }
    captured = capsys.readouterr()
    assert "已导出 6 个文件" in captured.out
    assert "main.py" in captured.out
    assert "运行演示" in captured.out
    assert captured.err == ""


def test_run_flow_by_id_and_by_name(tmp_path, capsys) -> None:
    db = tmp_path / "run.db"
    code = main(["--db", str(db), "--run-flow", "flow_order_approval"])
    assert code == 0
    out = capsys.readouterr().out
    assert "流程：订单定价与审批流程（flow_order_approval）" in out
    assert "读取订单 [OrderRepository.get] ✓" in out
    assert "风控决策 [RiskAgent.decide] ✓" in out
    assert "执行成功" in out
    assert "-- 输出 JSON --" in out
    assert '"decision": "approved"' in out
    assert '"total": 6936.0' in out

    code = main(["--backend", "memory", "--run-flow", "订单定价与审批流程"])
    assert code == 0
    out = capsys.readouterr().out
    assert "流程：订单定价与审批流程（flow_order_approval）" in out
    assert "执行成功" in out

    code = main(["--backend", "memory", "--run-flow", "flow_decision_agent"])
    assert code == 0
    out = capsys.readouterr().out
    assert "老板决策智能体 [DecisionAgent.decide] ✓" in out
    assert '"role": "decision_maker"' in out
    assert '"decision": "approved"' in out


def test_export_and_run_combined(tmp_path, capsys) -> None:
    out = tmp_path / "combined_out"
    code = main(
        [
            "--backend",
            "memory",
            "--export-only",
            "--export-dir",
            str(out),
            "--run-flow",
            "flow_order_approval",
        ]
    )
    assert code == 0
    captured = capsys.readouterr()
    assert "已导出 6 个文件" in captured.out
    assert "流程：订单定价与审批流程" in captured.out
    assert "执行成功" in captured.out
    assert "类数量：45" in (out / "README.md").read_text(encoding="utf-8")


def test_bfo_reset_export_and_missing_flow(tmp_path, capsys) -> None:
    out = tmp_path / "bfo_out"
    code = main(["--backend", "memory", "--reset", "bfo", "--export-only", "--export-dir", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "已导出 6 个文件" in captured.out
    assert "类数量：36" in (out / "README.md").read_text(encoding="utf-8")

    # bfo reset has no flows, so run-flow reports available flows and returns 2
    code = main(["--backend", "memory", "--reset", "bfo", "--run-flow", "flow_order_approval"])
    assert code == 2
    captured = capsys.readouterr()
    assert "找不到流程：flow_order_approval" in captured.err
    assert "可用流程" in captured.err


def test_run_flow_missing_and_failing(tmp_path, capsys) -> None:
    code = main(["--backend", "memory", "--run-flow", "nope"])
    assert code == 2
    captured = capsys.readouterr()
    assert "找不到流程：nope" in captured.err
    assert "flow_order_approval（订单定价与审批流程）" in captured.err

    # Prepare a persisted workspace with a flow that fails at runtime.
    db_path = tmp_path / "failing.db"
    ws = StudioWorkspace(SqliteRepository(db_path), seed_if_empty=True)
    try:
        flow = ws.add_flow("必定失败")
        ws.add_flow_node(flow.id, "cls_order_repository", 0, 0, operation="get")
    finally:
        ws.repository.close()

    code = main(["--db", str(db_path), "--run-flow", "必定失败"])
    assert code == 1
    captured = capsys.readouterr()
    assert "✗ 执行失败" in captured.out
    assert "步骤「OrderRepository」失败" in captured.out
    assert "仓储读取（get）需要上下文中的 instance_id" in captured.out
    assert "-- 输出 JSON --" in captured.out  # JSON output printed even on failure


def test_export_failure_returns_one(tmp_path, capsys) -> None:
    # An invalid persisted snapshot causes export to fail with a clear error.
    db_path = tmp_path / "corrupt.db"
    ws = StudioWorkspace(SqliteRepository(db_path), seed_if_empty=True)
    try:
        from ontologyflow.core.model import FlowEdgeSpec, FlowSpec

        ws.snapshot.flows.append(FlowSpec(id="bad", name="坏流程", nodes=[], edges=[FlowEdgeSpec("e", "a", "b")]))
        ws._persist()
    finally:
        ws.repository.close()
    code = main(["--db", str(db_path), "--export-only", "--export-dir", str(tmp_path / "out")])
    assert code == 1
    captured = capsys.readouterr()
    assert "导出失败" in captured.err
    assert not (tmp_path / "out").exists()


def test_python_module_invocation(tmp_path) -> None:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    out = tmp_path / "module_out"
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "ontologyflow",
            "--backend",
            "memory",
            "--export-only",
            "--export-dir",
            str(out),
        ],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "已导出 6 个文件" in proc.stdout
    assert (out / "main.py").exists()

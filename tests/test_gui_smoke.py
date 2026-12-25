"""Headless-ish Tkinter smoke tests: tabs, edits, flow run, agents, code export."""

from __future__ import annotations

import json
import time
import tkinter as tk
from pathlib import Path

import pytest

from ontologyflow.repository.memory_repository import MemoryRepository
from ontologyflow.services.workspace import StudioWorkspace


def _pump(app: tk.Tk, predicate, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.update()
        if predicate():
            return
        time.sleep(0.02)
    app.update()
    raise AssertionError("等待 GUI 后台任务超时。")


@pytest.fixture()
def gui_app(tmp_path, monkeypatch):
    from ontologyflow.gui.app import OntologyFlowApp

    calls: dict[str, list] = {"info": [], "error": [], "warning": [], "ask": []}

    def fake_info(title, message, **kwargs):
        calls["info"].append((title, message))
        return "ok"

    def fake_error(title, message, **kwargs):
        calls["error"].append((title, message))
        return "ok"

    def fake_warning(title, message, **kwargs):
        calls["warning"].append((title, message))
        return "ok"

    def fake_ask(title, message, **kwargs):
        calls["ask"].append((title, message))
        return True

    monkeypatch.setattr("tkinter.messagebox.showinfo", fake_info)
    monkeypatch.setattr("tkinter.messagebox.showerror", fake_error)
    monkeypatch.setattr("tkinter.messagebox.showwarning", fake_warning)
    monkeypatch.setattr("tkinter.messagebox.askyesno", fake_ask)

    workspace = StudioWorkspace(
        MemoryRepository(),
        export_dir=tmp_path / "exported",
        seed_if_empty=True,
    )
    # Repeated Tk() creation in a single Python process can transiently race with
    # Tcl's notifier teardown on Windows; retry briefly before giving up.
    app = None
    last_error: Exception | None = None
    for attempt in range(8):
        try:
            app = OntologyFlowApp(workspace)
            break
        except tk.TclError as exc:
            last_error = exc
            time.sleep(0.1 * (attempt + 1))
    if app is None:
        workspace.repository.close()
        pytest.skip(f"Tk 不可用：{last_error}")
    app.withdraw()
    app.update()
    try:
        yield app, workspace, calls, tmp_path
    finally:
        try:
            workspace.repository.close()
        except Exception:
            pass
        try:
            app.destroy()
        except Exception:
            pass


def test_all_tabs_build_and_header_stats(gui_app) -> None:
    app, workspace, calls, _ = gui_app
    from ontologyflow.gui.app import TAB_TITLES

    assert [title for _key, title in TAB_TITLES] == ["本体类", "实例", "业务流程", "治理与权限", "智能体", "Python 代码"]
    assert len(app.tabs) == 6
    assert len(app.notebook.tabs()) == 6
    assert app._stats_classes_var.get() == "类 45  ·  BFO 36 + 自定义 9"
    assert app._stats_instances_var.get() == "实例 3"
    assert app._stats_flows_var.get() == "流程 2"
    assert "MEMORY" in app._storage_var.get()

    for key in ("ontology", "instances", "flows", "governance", "agents", "code"):
        app.select_tab(key)
        app.update()
        assert app.notebook.index("current") == app._tab_keys.index(key)
    assert calls["error"] == []
    assert calls["info"] == []


def test_ontology_and_instance_gui_flow(gui_app) -> None:
    app, workspace, calls, _ = gui_app
    app.select_tab("ontology")

    ontology_tab = app.tabs[0]
    ontology_tab._new_root()
    app.update()
    created = workspace.class_by_id(ontology_tab.selected_class_id)
    assert created is not None
    assert created.name == "NewClass"
    assert workspace.stats()["classes"] == 46
    assert app._stats_classes_var.get().startswith("类 46")
    assert ontology_tab.tree.exists(created.id)
    assert ontology_tab.selected_class_id == created.id
    assert calls["error"] == []

    # Instance tab sees the new class through notify_change and can instantiate an existing class.
    app.select_tab("instances")
    app.update()
    instances_tab = app.tabs[1]
    assert instances_tab.class_tree.exists(created.id)
    instances_tab._load_class("cls_customer")
    app.update()
    instances_tab._new_form()
    instances_tab._field_vars["name"].set("界面客户")
    instances_tab._field_vars["level"].set("VIP")
    instances_tab._on_primary()
    app.update()
    created_instances = [inst for inst in workspace.snapshot.instances if inst.values.get("name") == "界面客户"]
    assert len(created_instances) == 1
    inst = created_instances[0]
    assert inst.id.startswith("customer_")
    assert inst.values["level"] == "VIP"
    assert instances_tab.instance_tree.exists(inst.id)
    assert instances_tab.current_instance_id == inst.id
    assert app._stats_instances_var.get() == "实例 4"
    assert calls["error"] == []

    # Invalid input shows a validation error but does not crash or mutate data.
    instances_tab._field_vars["credit_limit"].set("not-a-number")
    instances_tab._on_primary()
    app.update()
    assert len(calls["error"]) == 1
    assert workspace.require_instance(inst.id).values["credit_limit"] == 10000.0
    assert "校验未通过" in instances_tab._form_message_var.get()


def test_flows_tab_runs_sample_and_custom_flow(gui_app) -> None:
    app, workspace, calls, _ = gui_app
    app.select_tab("flows")
    app.update()
    flows_tab = app.tabs[2]

    flows_tab.refresh_all(select_flow_id="flow_order_approval")
    app.update()
    assert flows_tab.selected_flow_id == "flow_order_approval"
    assert len(flows_tab.flow_combo.cget("values")) == 2
    assert json.loads(flows_tab._run_input_var.get()) == {"instance_id": "order_001"}

    flows_tab._on_run()
    assert flows_tab._running is True
    _pump(app, lambda: not flows_tab._running)
    assert len(flows_tab.trace_tree.get_children()) == 5
    assert "完成" in flows_tab._run_status_var.get()
    output = flows_tab.run_output_text.get("1.0", "end")
    assert "6936" in output
    assert "已批准" in output
    assert calls["error"] == []

    flows_tab.refresh_all(select_flow_id="flow_decision_agent")
    app.update()
    assert json.loads(flows_tab._run_input_var.get())["instance_id"] == "order_001"
    flows_tab._on_run()
    _pump(app, lambda: not flows_tab._running)
    assert len(flows_tab.trace_tree.get_children()) == 4
    output = flows_tab.run_output_text.get("1.0", "end")
    assert "decision_maker" in output
    assert "已批准" in output
    assert calls["error"] == []

    # create a new flow, append default chain, verify canvas + chain hint, then delete it
    flows_tab._new_flow()
    app.update()
    new_flow_id = flows_tab.selected_flow_id
    assert new_flow_id is not None and workspace.flow_by_id(new_flow_id).name == "新流程"
    assert app._stats_flows_var.get() == "流程 3"
    flows_tab._append_default_chain()
    app.update()
    flow = workspace.require_flow(new_flow_id)
    assert len(flow.nodes) == 5 and len(flow.edges) == 4
    assert len(flows_tab.canvas.nodes) == 5 and len(flows_tab.canvas.edges) == 4
    assert calls["error"] == []
    flows_tab._delete_flow()
    app.update()
    assert workspace.flow_by_id(new_flow_id) is None
    assert app._stats_flows_var.get() == "流程 2"


def test_agents_tab_worker_and_decision_runs(gui_app) -> None:
    app, workspace, calls, _ = gui_app
    app.select_tab("agents")
    app.update()
    agents_tab = app.tabs[4]

    assert agents_tab.selected_agent_id == "cls_risk_agent"
    assert len(agents_tab.agent_tree.get_children()) == 2
    assert len(agents_tab.tools_tree.get_children()) == 9
    assert "离线 FunctionModel" in agents_tab._model_var.get()
    assert agents_tab.run_button.instate(["!disabled"])

    agents_tab._on_run()
    assert agents_tab._running is True
    _pump(app, lambda: not agents_tab._running)
    assert agents_tab._decision_var.get() == "approved"
    assert len(agents_tab.trace_tree.get_children()) == 1
    assert "运行成功" in agents_tab._run_status_var.get() or "完成" in agents_tab._run_status_var.get()
    raw = agents_tab.raw_text.get("1.0", "end")
    assert "order_repository_get" in raw
    assert "approved" in raw
    assert calls["error"] == []

    # switch to the decision-making agent
    agents_tab._select_agent("cls_decision_agent", sync_tree=True)
    app.update()
    assert len(agents_tab.tools_tree.get_children()) == 10
    assert "决策型" in agents_tab._preview_badge_var.get()
    agents_tab._on_run()
    _pump(app, lambda: not agents_tab._running)
    assert agents_tab._decision_var.get() == "approved"
    assert len(agents_tab.trace_tree.get_children()) == 6
    raw = agents_tab.raw_text.get("1.0", "end")
    assert "risk_agent_decide" in raw
    assert "boss_dashboard_present" in raw
    assert calls["error"] == []

    # invalid context JSON is rejected with an error dialog before any run starts.
    agents_tab.context_text.delete("1.0", "end")
    agents_tab.context_text.insert("1.0", "{not-json")
    previous_errors = len(calls["error"])
    agents_tab._on_run()
    app.update()
    assert len(calls["error"]) == previous_errors + 1
    assert agents_tab._running is False
    agents_tab._reset_inputs()
    assert json.loads(agents_tab.context_text.get("1.0", "end"))["total"] == 6936.0


def test_ai_settings_dialog_saves_model_without_key(gui_app, monkeypatch) -> None:
    app, workspace, calls, _ = gui_app
    for name in ("ONTOLOGYFLOW_MODEL", "ONTOLOGYFLOW_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    app.select_tab("agents")
    app.update()
    agents_tab = app.tabs[4]
    from ontologyflow.gui.ai_settings import AISettingsDialog

    saved_status: list[dict] = []

    def on_saved(status: dict) -> None:
        saved_status.append(status)
        agents_tab._on_ai_settings_saved(status)

    dialog = AISettingsDialog(agents_tab, app, on_saved=on_saved)
    app.update()
    dialog.provider_var.set(dialog._key_to_display["deepseek"])
    dialog._on_provider_changed()
    assert dialog.model_var.get() == "deepseek-chat"
    assert dialog.base_url_var.get() == "https://api.deepseek.com"
    dialog.key_var.set("sk-gui-secret")
    dialog._on_save()
    app.update()

    assert saved_status and saved_status[-1]["spec"] == "deepseek:deepseek-chat"
    assert saved_status[-1]["api_key_configured"] is True
    assert "deepseek:deepseek-chat" in agents_tab._model_var.get()
    settings = workspace.repository.load_settings()
    assert settings["ai"]["model_spec"] == "deepseek:deepseek-chat"
    assert "sk-gui-secret" not in json.dumps(settings)

    # A fresh runtime restores the saved model spec but needs a key from env or the dialog.
    from ontologyflow.flow.tools import ToolRuntime

    fresh_status = ToolRuntime(workspace).agent_runtime.ai_status()
    assert fresh_status["spec"] == "deepseek:deepseek-chat"
    assert fresh_status["ready"] is False
    assert fresh_status["base_url"] == "https://api.deepseek.com"

    # Dialog reopens on the saved provider; switching back to offline is persisted too.
    dialog2 = AISettingsDialog(agents_tab, app)
    app.update()
    assert dialog2._selected_key() == "deepseek"
    assert dialog2.model_var.get() == "deepseek-chat"
    assert dialog2.key_var.get() == ""
    dialog2.provider_var.set(dialog2._key_to_display["offline"])
    dialog2._on_provider_changed()
    dialog2._on_save()
    app.update()
    assert workspace.repository.load_settings()["ai"]["model_spec"] == "offline"
    assert ToolRuntime(workspace).agent_runtime.is_offline() is True
    assert calls["error"] == []


def test_code_tab_export_and_run_main(gui_app) -> None:
    app, workspace, calls, tmp_path = gui_app
    app.select_tab("code")
    app.update()
    code_tab = app.tabs[5]
    target = tmp_path / "gui_export"
    code_tab._export_dir_var.set(str(target))
    assert len(code_tab.file_tree.get_children()) == 6

    code_tab._on_export()
    app.update()
    for name in ("models.py", "business_logic.py", "flows.py", "main.py", "README.md", "__init__.py"):
        assert (target / name).exists()
    assert "已导出" in code_tab._run_status_var.get()
    assert "导出" in app.status_text
    assert calls["error"] == []

    # preview shows main.py content and file selection works
    code_tab.file_tree.selection_set("main.py")
    code_tab._on_file_select()
    app.update()
    preview = code_tab.preview_text.get("1.0", "end")
    assert "OntologyFlow 生成代码演示" in preview

    code_tab._on_run_main()
    assert code_tab._running is True
    _pump(app, lambda: not code_tab._running, timeout=120.0)
    console = code_tab.console_text.get("1.0", "end")
    assert "OntologyFlow 生成代码演示" in console
    assert "退出码 0" in console
    assert "运行成功" in code_tab._run_status_var.get()
    assert calls["error"] == []


def test_governance_tab_has_matrix_rows(gui_app) -> None:
    from ontologyflow.core.permissions import CALLER_KEYS, can_call

    app, workspace, calls, _ = gui_app
    app.select_tab("governance")
    app.update()
    governance_tab = app.tabs[3]
    assert len(governance_tab._cell_widgets) == len(CALLER_KEYS) ** 2
    governance_tab._select_cell("boss_view", "pricing_service")
    app.update()
    title = governance_tab._explanation_title_var.get()
    body = governance_tab._explanation_body_var.get()
    assert "禁止调用" in title
    assert "老板视图" in title
    assert body
    assert can_call("boss_view", "pricing_service") is False
    assert "BOSS_VIEW" in governance_tab._storage_var.get() or "MEMORY" in governance_tab._storage_var.get().upper()
    assert calls["error"] == []
    assert app.status_text != ""

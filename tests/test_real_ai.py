"""Real-LLM wiring through Pydantic AI, exercised against a local OpenAI-compatible stub.

No external network or real API key is needed: the fake HTTP server speaks the exact
OpenAI Chat Completions protocol, so Pydantic AI's OpenAIChatModel/provider layer,
tool-call loop, structured ``AgentDecision`` output and CLI/UI runtime paths are all
tested for real.
"""

from __future__ import annotations

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from ontologyflow.__main__ import main
from ontologyflow.agents.runtime import AgentRuntimeError
from ontologyflow.flow.tools import ToolRuntime


class _ThreadedServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class FakeOpenAIServer:
    """Minimal OpenAI-compatible ``/v1/chat/completions`` server."""

    def __init__(self, *, fail_status: int | None = None, leak_key_in_error: bool = False):
        self.fail_status = fail_status
        self.leak_key_in_error = leak_key_in_error
        self.requests: list[dict[str, Any]] = []
        self.auth_headers: list[str | None] = []
        self.paths: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:  # keep test output quiet
                return None

            def do_POST(self) -> None:  # noqa: N802 - http.server API
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length))
                outer.requests.append(body)
                outer.auth_headers.append(self.headers.get("Authorization"))
                outer.paths.append(self.path)

                if outer.fail_status:
                    message = "invalid api key"
                    if outer.leak_key_in_error:
                        message += " sk-secret-123"
                    outer._send(
                        self,
                        outer.fail_status,
                        {"error": {"message": message, "type": "authentication_error", "code": "invalid_api_key"}},
                    )
                    return

                messages = body.get("messages", [])
                tools = body.get("tools", [])
                if not tools:
                    # Connectivity probe: plain text answer without tool calls.
                    message = {"role": "assistant", "content": "OK"}
                    finish = "stop"
                elif messages and messages[-1].get("role") == "tool":
                    # Second turn: Pydantic AI expects the structured final_result tool.
                    message = {
                        "role": "assistant",
                        "tool_calls": [
                            {
                                "id": "call_final",
                                "type": "function",
                                "function": {
                                    "name": "final_result",
                                    "arguments": json.dumps(
                                        {
                                            "decision": "approved",
                                            "reason": "fake LLM 依据工具读取结果批准",
                                            "confidence": 0.91,
                                        },
                                        ensure_ascii=False,
                                    ),
                                },
                            }
                        ],
                    }
                    finish = "tool_calls"
                else:
                    # First turn: call one real permission-checked ontology tool.
                    message = {
                        "role": "assistant",
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "order_repository_get",
                                    "arguments": json.dumps(
                                        {"payload": {"instance_id": "order_001"}}, ensure_ascii=False
                                    ),
                                },
                            }
                        ],
                    }
                    finish = "tool_calls"

                outer._send(
                    self,
                    200,
                    {
                        "id": "chatcmpl-test",
                        "object": "chat.completion",
                        "created": 1700000000,
                        "model": body.get("model", "fake-model"),
                        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                    },
                )

        self._server = _ThreadedServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @staticmethod
    def _send(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def __enter__(self) -> "FakeOpenAIServer":
        self._thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


def _clear_ai_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ONTOLOGYFLOW_MODEL",
        "ONTOLOGYFLOW_API_KEY",
        "ONTOLOGYFLOW_BASE_URL",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "OPENAI_COMPATIBLE_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


def test_real_ai_connection_and_agent_tool_loop(workspace, monkeypatch) -> None:
    _clear_ai_env(monkeypatch)
    with FakeOpenAIServer() as server:
        runtime = ToolRuntime(workspace).agent_runtime

        # 1) Connectivity probe uses a real Pydantic AI OpenAIChatModel over HTTP.
        probe = asyncio.run(
            runtime.check_connection(
                "openai-compatible:fake-model",
                api_key="test-key",
                base_url=server.base_url,
            )
        )
        assert probe["ok"] is True
        assert probe["offline"] is False
        assert probe["reply"] == "OK"
        assert probe["model"] == "openai-compatible:fake-model"
        assert len(server.requests) == 1
        assert server.requests[0]["messages"][-1]["content"] == "只回复：OK"
        assert server.auth_headers[0] == "Bearer test-key"
        assert server.paths[0] == "/v1/chat/completions"

        # 2) Configure the real model (persisted config excludes the key).
        status = runtime.configure_ai(
            "openai-compatible:fake-model",
            api_key="test-key",
            base_url=server.base_url,
            persist=True,
        )
        assert status["ready"] is True
        assert status["offline"] is False
        assert status["api_key_configured"] is True
        assert "test-key" not in json.dumps(status)
        assert "test-key" not in json.dumps(workspace.repository.load_settings())

        # 3) Agent run performs a real tool-call loop: HTTP -> ontology tool -> HTTP.
        risk = workspace.require_class("cls_risk_agent")
        result = asyncio.run(
            runtime.run(risk, "评估订单风险", {"instance_id": "order_001", "total": 6936, "credit_limit": 50000})
        )
        assert result["agent_mode"] == "pydantic-ai-llm"
        assert result["model"] == "openai-compatible:fake-model"
        assert result["decision"] == "approved"
        assert result["reason"] == "fake LLM 依据工具读取结果批准"
        assert result["confidence"] == 0.91
        assert result["called_tools"] == ["order_repository_get"]
        assert len(result["tool_trace"]) == 1
        assert result["tool_trace"][0]["ok"] is True
        assert "华星科技" in result["tool_trace"][0]["result_preview"]

        assert len(server.requests) == 3
        first_agent_request, second_agent_request = server.requests[1], server.requests[2]
        first_tool_names = [tool["function"]["name"] for tool in first_agent_request["tools"]]
        assert "order_repository_get" in first_tool_names
        assert "final_result" in first_tool_names
        assert "boss_dashboard_present" not in first_tool_names
        assert first_agent_request["tool_choice"] == "required"
        # Second turn includes the real tool result returned by ToolRuntime.
        tool_messages = [m for m in second_agent_request["messages"] if m.get("role") == "tool"]
        assert len(tool_messages) == 1
        assert "华星科技" in tool_messages[0]["content"]
        assert all(header == "Bearer test-key" for header in server.auth_headers)


def test_real_ai_connection_failure_is_reported_and_key_redacted(workspace, monkeypatch) -> None:
    _clear_ai_env(monkeypatch)
    with FakeOpenAIServer(fail_status=401, leak_key_in_error=True) as server:
        runtime = ToolRuntime(workspace).agent_runtime
        runtime.configure_ai(
            "openai-compatible:fake-model",
            api_key="sk-secret-123",
            base_url=server.base_url,
            persist=True,
        )
        probe = asyncio.run(runtime.check_connection(timeout=10.0))
        assert probe["ok"] is False
        assert "连接失败" in probe["error"]
        assert "sk-secret-123" not in probe["error"]

        risk = workspace.require_class("cls_risk_agent")
        with pytest.raises(AgentRuntimeError) as excinfo:
            asyncio.run(runtime.run(risk, "评估", {"instance_id": "order_001"}))
        assert "调用失败" in str(excinfo.value)
        assert "sk-secret-123" not in str(excinfo.value)
        assert "sk-secret-123" not in json.dumps(workspace.repository.load_settings())


def test_cli_check_ai_and_flow_with_real_model(monkeypatch, capsys) -> None:
    _clear_ai_env(monkeypatch)
    with FakeOpenAIServer() as server:
        code = main(
            [
                "--backend",
                "memory",
                "--model",
                "openai-compatible:fake-model",
                "--api-key",
                "test-key",
                "--base-url",
                server.base_url,
                "--check-ai",
                "--run-flow",
                "flow_order_approval",
            ]
        )
        assert code == 0
        captured = capsys.readouterr()
        assert "真实 LLM：openai-compatible:fake-model" in captured.out
        assert "连接成功" in captured.out
        assert "流程：订单定价与审批流程（flow_order_approval）" in captured.out
        assert "执行成功" in captured.out
        assert '"agent_mode": "pydantic-ai-llm"' in captured.out
        assert '"reason": "fake LLM 依据工具读取结果批准"' in captured.out
        assert captured.err == ""


def test_cli_check_ai_offline_and_missing_key(monkeypatch, capsys) -> None:
    _clear_ai_env(monkeypatch)
    code = main(["--backend", "memory", "--check-ai"])
    assert code == 0
    out = capsys.readouterr().out
    assert "离线 FunctionModel" in out
    assert "不访问网络" in out

    code = main(["--backend", "memory", "--model", "deepseek:deepseek-chat", "--check-ai"])
    assert code == 1
    captured = capsys.readouterr()
    assert "AI 配置错误" in captured.err
    assert "DEEPSEEK_API_KEY" in captured.err

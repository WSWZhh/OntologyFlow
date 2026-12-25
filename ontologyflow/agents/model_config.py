"""Real-LLM provider configuration for Pydantic AI agents.

The project ships with a deterministic offline ``FunctionModel`` so every demo and
test can run without credentials.  Real providers are configured through:

* the GUI 「AI 设置」 dialog (stored non-secret model/base URL in the repository),
* environment variables (``ONTOLOGYFLOW_MODEL`` / ``ONTOLOGYFLOW_API_KEY`` /
  ``ONTOLOGYFLOW_BASE_URL`` or provider-specific keys), or
* CLI flags (``--model`` / ``--api-key`` / ``--base-url``).

API keys are never written to the SQLite database or returned in status payloads.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from typing import Any


class AIConfigError(ValueError):
    """User-facing configuration error (missing API key, bad model spec, ...)."""


@dataclass(frozen=True)
class ProviderPreset:
    key: str
    label: str
    kind: str  # openai | anthropic | google | native
    spec_prefix: str
    default_model: str
    default_base_url: str | None
    env_keys: tuple[str, ...]
    requires_api_key: bool = True
    local_key: str | None = None
    note: str = ""


PROVIDER_PRESETS: tuple[ProviderPreset, ...] = (
    ProviderPreset(
        key="openai",
        label="OpenAI",
        kind="openai",
        spec_prefix="openai",
        default_model="gpt-4o-mini",
        default_base_url=None,
        env_keys=("OPENAI_API_KEY",),
        note="官方 OpenAI API；Base URL 留空即使用默认地址。",
    ),
    ProviderPreset(
        key="deepseek",
        label="DeepSeek",
        kind="openai",
        spec_prefix="deepseek",
        default_model="deepseek-chat",
        default_base_url="https://api.deepseek.com",
        env_keys=("DEEPSEEK_API_KEY",),
    ),
    ProviderPreset(
        key="qwen",
        label="通义千问（DashScope）",
        kind="openai",
        spec_prefix="qwen",
        default_model="qwen-plus",
        default_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        env_keys=("DASHSCOPE_API_KEY", "QWEN_API_KEY"),
    ),
    ProviderPreset(
        key="moonshot",
        label="Moonshot（Kimi）",
        kind="openai",
        spec_prefix="moonshot",
        default_model="moonshot-v1-8k",
        default_base_url="https://api.moonshot.cn/v1",
        env_keys=("MOONSHOT_API_KEY",),
    ),
    ProviderPreset(
        key="zhipu",
        label="智谱 GLM",
        kind="openai",
        spec_prefix="zhipu",
        default_model="glm-4-flash",
        default_base_url="https://open.bigmodel.cn/api/paas/v4",
        env_keys=("ZHIPU_API_KEY", "ZHIPUAI_API_KEY"),
    ),
    ProviderPreset(
        key="siliconflow",
        label="SiliconFlow（硅基流动）",
        kind="openai",
        spec_prefix="siliconflow",
        default_model="deepseek-ai/DeepSeek-V3",
        default_base_url="https://api.siliconflow.cn/v1",
        env_keys=("SILICONFLOW_API_KEY",),
    ),
    ProviderPreset(
        key="openrouter",
        label="OpenRouter",
        kind="openai",
        spec_prefix="openrouter",
        default_model="openai/gpt-4o-mini",
        default_base_url="https://openrouter.ai/api/v1",
        env_keys=("OPENROUTER_API_KEY",),
    ),
    ProviderPreset(
        key="anthropic",
        label="Anthropic Claude",
        kind="anthropic",
        spec_prefix="anthropic",
        default_model="claude-3-5-haiku-latest",
        default_base_url=None,
        env_keys=("ANTHROPIC_API_KEY",),
    ),
    ProviderPreset(
        key="google",
        label="Google Gemini",
        kind="google",
        spec_prefix="google",
        default_model="gemini-2.0-flash",
        default_base_url=None,
        env_keys=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    ),
    ProviderPreset(
        key="ollama",
        label="Ollama（本地，无需 Key）",
        kind="openai",
        spec_prefix="ollama",
        default_model="qwen2.5:7b",
        default_base_url="http://localhost:11434/v1",
        env_keys=("OLLAMA_API_KEY",),
        requires_api_key=False,
        local_key="ollama",
        note="需要先在本机启动 Ollama 并拉取对应模型。",
    ),
    ProviderPreset(
        key="lmstudio",
        label="LM Studio（本地，无需 Key）",
        kind="openai",
        spec_prefix="lmstudio",
        default_model="local-model",
        default_base_url="http://localhost:1234/v1",
        env_keys=("LMSTUDIO_API_KEY",),
        requires_api_key=False,
        local_key="lm-studio",
        note="需要在 LM Studio 中开启本地 OpenAI 兼容服务器。",
    ),
    ProviderPreset(
        key="openai_compatible",
        label="OpenAI 兼容接口（自定义 Base URL）",
        kind="openai",
        spec_prefix="openai-compatible",
        default_model="",
        default_base_url=None,
        env_keys=("OPENAI_COMPATIBLE_API_KEY",),
        note="必须填写 Base URL 与模型名称，适用于 vLLM / OneAPI / 企业网关。",
    ),
)

PRESETS_BY_KEY: dict[str, ProviderPreset] = {preset.key: preset for preset in PROVIDER_PRESETS}

_ALIASES: dict[str, str] = {
    "openai-compatible": "openai_compatible",
    "openai_compatible": "openai_compatible",
    "compatible": "openai_compatible",
    "dashscope": "qwen",
    "qwen": "qwen",
    "aliyun": "qwen",
    "glm": "zhipu",
    "zhipuai": "zhipu",
    "kimi": "moonshot",
    "silicon": "siliconflow",
    "lm-studio": "lmstudio",
    "lm_studio": "lmstudio",
    "google-gla": "google",
    "gemini": "google",
}


@dataclass(frozen=True)
class AIConfig:
    """Resolved runtime configuration.  ``api_key`` is never serialized."""

    offline: bool = True
    spec: str = "offline"
    provider_key: str = "offline"
    provider_label: str = "离线 FunctionModel"
    kind: str = "offline"
    model_name: str = ""
    base_url: str | None = None
    api_key: str | None = field(default=None, repr=False)
    api_key_source: str = "无需 Key"

    @property
    def key_configured(self) -> bool:
        return bool(self.api_key)

    def description(self) -> str:
        if self.offline:
            return "离线 FunctionModel（Pydantic AI 真实工具调用循环，无需 API Key）"
        return f"真实 LLM：{self.spec}（由 Pydantic AI 驱动）"

    def public_dict(self) -> dict[str, Any]:
        return {
            "offline": self.offline,
            "spec": self.spec,
            "model_spec": self.spec,
            "provider_key": self.provider_key,
            "provider_label": self.provider_label,
            "model_name": self.model_name,
            "base_url": self.base_url,
            "api_key_configured": self.key_configured,
            "api_key_source": self.api_key_source,
            "description": self.description(),
        }


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _first_nonempty(*values: tuple[str, str | None]) -> tuple[str | None, str]:
    """Return first non-empty value and a human-readable source label."""
    for label, value in values:
        if _clean(value):
            return _clean(value), label
    return None, "未设置"


def _resolve_key(
    preset: ProviderPreset | None,
    explicit_key: str | None,
    prefix: str,
) -> tuple[str | None, str]:
    candidates: list[tuple[str, str | None]] = [
        ("本次输入", explicit_key),
        ("环境变量 ONTOLOGYFLOW_API_KEY", os.environ.get("ONTOLOGYFLOW_API_KEY")),
    ]
    if preset is not None:
        for env_name in preset.env_keys:
            candidates.append((f"环境变量 {env_name}", os.environ.get(env_name)))
    else:
        for env_name in (f"{prefix.upper()}_API_KEY", f"{prefix.upper()}_KEY"):
            candidates.append((f"环境变量 {env_name}", os.environ.get(env_name)))
    key, source = _first_nonempty(*candidates)
    if key:
        return key, source
    if preset is not None and not preset.requires_api_key:
        return preset.local_key or "local", "本地占位 Key（无需真实密钥）"
    return None, "未设置"


def resolve_ai_config(
    model_spec: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> AIConfig:
    """Resolve model spec + credentials into an :class:`AIConfig`.

    Precedence for the spec: explicit argument > ``ONTOLOGYFLOW_MODEL`` > ``offline``.
    Precedence for the key: explicit argument > ``ONTOLOGYFLOW_API_KEY`` > provider
    specific environment variable.  Missing credentials raise :class:`AIConfigError`
    with actionable guidance instead of failing later inside an HTTP client.
    """
    raw_spec = _clean(model_spec)
    if not raw_spec:
        raw_spec = _clean(os.environ.get("ONTOLOGYFLOW_MODEL")) or "offline"
    if raw_spec.lower() == "offline":
        return AIConfig()

    if ":" not in raw_spec:
        raise AIConfigError(
            f"模型标识 {raw_spec!r} 不完整：请使用「提供商:模型名」，"
            "例如 deepseek:deepseek-chat、openai:gpt-4o-mini。"
        )
    prefix_raw, model_name = raw_spec.split(":", 1)
    prefix = prefix_raw.strip().lower()
    model_name = model_name.strip()
    if not prefix or not model_name:
        raise AIConfigError(f"模型标识不合法：{raw_spec!r}，应为「提供商:模型名」。")

    canonical = _ALIASES.get(prefix, prefix)
    preset = PRESETS_BY_KEY.get(canonical)
    env_base_url = _clean(os.environ.get("ONTOLOGYFLOW_BASE_URL"))
    resolved_base = _clean(base_url) or env_base_url
    if preset is not None:
        if not resolved_base:
            resolved_base = preset.default_base_url or ""
        if preset.key == "openai_compatible" and not resolved_base:
            raise AIConfigError(
                "OpenAI 兼容接口必须填写 Base URL（或在环境变量 ONTOLOGYFLOW_BASE_URL 中设置）。"
            )
        key, source = _resolve_key(preset, api_key, prefix)
        if preset.requires_api_key and not key:
            env_hint = " / ".join(preset.env_keys)
            raise AIConfigError(
                f"使用 {preset.label} 需要 API Key：请在「AI 设置」中输入，或设置环境变量 "
                f"ONTOLOGYFLOW_API_KEY（或 {env_hint}）。"
            )
        return AIConfig(
            offline=False,
            spec=raw_spec,
            provider_key=preset.key,
            provider_label=preset.label,
            kind=preset.kind,
            model_name=model_name,
            base_url=resolved_base or None,
            api_key=key,
            api_key_source=source,
        )

    # Unknown prefix: delegate to Pydantic AI's native provider inference so models
    # such as groq:..., mistral:..., bedrock:... keep working when their extra is
    # installed and credentials are present in the environment.
    key, source = _resolve_key(None, api_key, prefix)
    return AIConfig(
        offline=False,
        spec=raw_spec,
        provider_key=canonical,
        provider_label=f"Pydantic AI 原生提供商（{prefix}）",
        kind="native",
        model_name=model_name,
        base_url=resolved_base or None,
        api_key=key,
        api_key_source=source,
    )


def build_model(config: AIConfig) -> Any:
    """Build a concrete Pydantic AI model for a real LLM configuration."""
    if config.offline:
        raise AIConfigError("离线模式不构建远程模型。")
    try:
        if config.kind == "openai":
            from pydantic_ai.models.openai import OpenAIChatModel
            from pydantic_ai.providers.openai import OpenAIProvider

            provider = OpenAIProvider(base_url=config.base_url, api_key=config.api_key)
            return OpenAIChatModel(config.model_name, provider=provider)
        if config.kind == "anthropic":
            from pydantic_ai.models.anthropic import AnthropicModel
            from pydantic_ai.providers.anthropic import AnthropicProvider

            provider = AnthropicProvider(base_url=config.base_url, api_key=config.api_key)
            return AnthropicModel(config.model_name, provider=provider)
        if config.kind == "google":
            from pydantic_ai.models.google import GoogleModel
            from pydantic_ai.providers.google import GoogleProvider

            provider = GoogleProvider(base_url=config.base_url, api_key=config.api_key)
            return GoogleModel(config.model_name, provider=provider)
        from pydantic_ai.models import infer_model

        return infer_model(config.spec)
    except AIConfigError:
        raise
    except Exception as exc:  # noqa: BLE001 - convert optional-extra import / SDK errors
        raise AIConfigError(
            f"无法创建模型 {config.spec}：{exc}。请确认已安装对应提供商 SDK（例如 "
            "pip install 'pydantic-ai-slim[openai]' 或 openai / anthropic / google-genai）。"
        ) from exc


def describe_provider_env(preset: ProviderPreset) -> str:
    """Return a short hint about which environment variables are currently set."""
    names = ("ONTOLOGYFLOW_API_KEY",) + preset.env_keys
    present = [name for name in names if _clean(os.environ.get(name))]
    env_text = "、".join(preset.env_keys)
    if present:
        return f"检测到环境变量：{'、'.join(present)}"
    if not preset.requires_api_key:
        return "本地服务无需 API Key"
    return f"未检测到环境变量（可设置 ONTOLOGYFLOW_API_KEY 或 {env_text}）"


def provider_public_list() -> list[dict[str, Any]]:
    """Provider metadata for the GUI dialog (never includes secrets)."""
    return [
        {
            "key": preset.key,
            "label": preset.label,
            "default_model": preset.default_model,
            "default_base_url": preset.default_base_url or "",
            "requires_api_key": preset.requires_api_key,
            "env_keys": list(preset.env_keys),
            "env_hint": describe_provider_env(preset),
            "note": preset.note,
        }
        for preset in PROVIDER_PRESETS
    ]


def canonical_provider_key(prefix: str) -> str:
    """Return the canonical provider key for CLI/env/status values (e.g. ``openai-compatible`` → ``openai_compatible``)."""
    cleaned = _clean(prefix).lower()
    return _ALIASES.get(cleaned, cleaned)


def compose_model_spec(provider_key: str, model_name: str) -> str:
    provider_key = _clean(provider_key).lower()
    if provider_key in {"", "offline"}:
        return "offline"
    canonical = canonical_provider_key(provider_key)
    preset = PRESETS_BY_KEY.get(canonical)
    if preset is None:
        raise AIConfigError(f"未知的提供商：{provider_key!r}")
    model_name = _clean(model_name)
    if not model_name:
        raise AIConfigError("模型名称不能为空。")
    return f"{preset.spec_prefix}:{model_name}"


async def check_ai_connection(config: AIConfig, *, timeout: float = 30.0) -> dict[str, Any]:
    """Make one tiny real Pydantic AI request to validate provider, model and key."""
    if config.offline:
        return {
            "ok": True,
            "offline": True,
            "model": "offline",
            "message": "离线 FunctionModel 可用（不访问网络）",
        }
    try:
        from pydantic_ai import Agent

        model = build_model(config)
        probe = Agent(
            model,
            output_type=str,
            instructions="你是连通性测试助手。请只回复 OK。",
            name="connectivity_probe",
            retries=1,
        )
        result = await asyncio.wait_for(probe.run("只回复：OK"), timeout=timeout)
        reply = str(result.output).strip()[:120]
        return {
            "ok": True,
            "offline": False,
            "model": config.spec,
            "provider": config.provider_label,
            "reply": reply,
            "message": f"连接成功：{config.spec} 返回「{reply or '（空）'}」",
        }
    except AIConfigError as exc:
        return {"ok": False, "offline": False, "model": config.spec, "error": str(exc)}
    except asyncio.TimeoutError:
        return {
            "ok": False,
            "offline": False,
            "model": config.spec,
            "error": f"连接超时（>{timeout:.0f} 秒）：请检查网络、Base URL 或本地模型服务。",
        }
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        if config.api_key:
            message = message.replace(config.api_key, "***")
        return {"ok": False, "offline": False, "model": config.spec, "error": f"连接失败：{message}"}

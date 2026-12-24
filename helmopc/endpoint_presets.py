"""模型端点预设表（CLI 首跑引导 `loadn setup` 与 Web 初始化引导页共用的单一真源）。

每个预设有稳定 `id`（Web/API 引用）、CLI 选单用 `key`（连续数字，兼容既有选单文案）、
`provider`（与 provider_config 契约对齐：anthropic=原生 SSE；openai_compat=chat-completions
三向转换）、`base_url` / `model` 默认值（Web 引导可改）、`desc` 一句话说明、`key_url`
密钥获取入口（引导页直链）。`custom=True` 的条目允许空 base_url/model（用户手填）。

维护纪律：只追加不重排——CLI 选单按 `key` 数字选，老用户肌肉记忆；Web 按 `id` 引用。
"""
from __future__ import annotations

PRESETS: list[dict] = [
    {"key": "1", "id": "glm", "name": "GLM 开放平台（智谱 BigModel）",
     "provider": "openai_compat",
     "base_url": "https://open.bigmodel.cn/api/paas/v4",
     "model": "glm-4.6",
     "desc": "国内直连、按量计费；GLM-4.6 系列。",
     "key_url": "https://open.bigmodel.cn/usercenter/apikeys"},
    {"key": "2", "id": "deepseek", "name": "DeepSeek",
     "provider": "openai_compat",
     "base_url": "https://api.deepseek.com",
     "model": "deepseek-chat",
     "desc": "OpenAI 兼容，价格低；deepseek-chat / deepseek-reasoner。",
     "key_url": "https://platform.deepseek.com/api_keys"},
    {"key": "3", "id": "zai", "name": "Z.AI（GLM Coding Plan，Anthropic 形态）",
     "provider": "anthropic",
     "base_url": "https://api.z.ai/api/anthropic",
     "model": "glm-4.6",
     "desc": "Coding Plan 订阅用户走 Anthropic Messages 形态（与 Claude Code 同口径）。",
     "key_url": "https://z.ai/manage-apikey/apikey-list"},
    {"key": "4", "id": "anthropic", "name": "Anthropic 官方",
     "provider": "anthropic",
     "base_url": "https://api.anthropic.com",
     "model": "claude-sonnet-4-5",
     "desc": "Claude 官方 API（需海外网络与官方密钥）。",
     "key_url": "https://console.anthropic.com/settings/keys"},
    {"key": "5", "id": "kimi", "name": "Kimi（Moonshot）",
     "provider": "openai_compat",
     "base_url": "https://api.moonshot.cn/v1",
     "model": "kimi-k2-turbo-preview",
     "desc": "Moonshot 开放平台，OpenAI 兼容。",
     "key_url": "https://platform.moonshot.cn/console/api-keys"},
    {"key": "6", "id": "openai", "name": "OpenAI 官方",
     "provider": "openai_compat",
     "base_url": "https://api.openai.com/v1",
     "model": "gpt-4o-mini",
     "desc": "OpenAI 官方 API（需海外网络）。",
     "key_url": "https://platform.openai.com/api-keys"},
    {"key": "7", "id": "ollama", "name": "Ollama 本地（免密钥）",
     "provider": "openai_compat",
     "base_url": "http://127.0.0.1:11434/v1",
     "model": "qwen3:8b",
     "desc": "本机 Ollama，无需 API Key；模型名以 `ollama list` 为准。",
     "key_url": "https://ollama.com/download"},
    {"key": "8", "id": "custom", "name": "自定义 OpenAI 兼容端点（vLLM/OneAPI/其他）",
     "provider": "openai_compat", "base_url": "", "model": "",
     "desc": "手填 base_url（含 /v1）与模型名；本地 vLLM / OneAPI / 各类网关。",
     "key_url": "", "custom": True},
]

# Claude Code 引擎（claude 内核）的可选第二步：与内置引擎独立——写的是 Claude Code 的
# settings（ANTHROPIC_BASE_URL / ANTHROPIC_AUTH_TOKEN），不碰内置引擎的 config.json。
CLAUDE_CODE_PRESET: dict = {
    "id": "zai-cc", "name": "Z.AI Coding Plan（Claude Code 引擎）",
    "provider": "anthropic",
    "base_url": "https://api.z.ai/api/anthropic",
    "model": "glm-4.6",
    "desc": "把 Claude Code 引擎的端点指到 Z.AI Coding Plan（Anthropic 形态）；内置引擎不受影响。",
    "key_url": "https://z.ai/manage-apikey/apikey-list",
}


def by_id(pid: str) -> dict | None:
    """按稳定 id 取预设（CLI 用 key，Web/API 用 id；找不到返回 None）。"""
    return next((p for p in PRESETS if p["id"] == pid), None)


def to_api(p: dict) -> dict:
    """API 形态：去掉 CLI 选单用的数字 key（Web 不该依赖它）。"""
    return {k: v for k, v in p.items() if k != "key"}

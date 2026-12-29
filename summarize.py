"""Optional AI summarisation of search results.

Uses any OpenAI-compatible chat-completions API, configured by env vars:

- ``AI_API_KEY``   — required to enable summarisation
- ``AI_BASE_URL``  — default ``https://api.openai.com/v1``
- ``AI_MODEL``     — default ``gpt-4o-mini``

Works with OpenAI, DeepSeek, OpenRouter, a local Ollama/LM Studio server,
etc. Without a key the bot simply returns the plain result list.
"""

from __future__ import annotations

import logging
import os

import requests

from search import SearchResult

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT = 30


class SummarizeError(Exception):
    """Raised when the AI provider cannot produce a summary."""


def ai_configured() -> bool:
    return bool(os.getenv("AI_API_KEY", "").strip())


def build_prompt(query: str, results: list[SearchResult]) -> str:
    lines = [
        f"用户搜索了：{query}",
        "",
        "以下是搜索到的结果（标题 / 链接 / 摘要）：",
    ]
    for i, result in enumerate(results, 1):
        lines.append(f"{i}. {result.title}")
        lines.append(f"   {result.url}")
        if result.snippet:
            lines.append(f"   {result.snippet}")
    lines += [
        "",
        "请用中文写一段简洁的总结（不超过 300 字）：",
        "- 说明这些结果整体是关于什么的；",
        "- 挑出最值得点开的 2-3 个，用 [序号] 标注，如 [1]；",
        "- 只能依据上面给出的信息，不要编造链接、频道名或事实；",
        "- 不要在正文里贴完整链接，链接会单独列在总结后面。",
    ]
    return "\n".join(lines)


def summarize_results(
    query: str,
    results: list[SearchResult],
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """Return an AI summary of ``results``.

    Blocking I/O; call via ``asyncio.to_thread`` from async code.
    Raises :class:`SummarizeError` on any provider/network problem so the
    caller can fall back to the plain result list.
    """
    api_key = os.getenv("AI_API_KEY", "").strip()
    if not api_key:
        raise SummarizeError("AI_API_KEY is not set")

    base_url = os.getenv("AI_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    model = os.getenv("AI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    try:
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "你是一个搜索结果总结助手，回答简洁、准确，不编造信息。",
                    },
                    {"role": "user", "content": build_prompt(query, results)},
                ],
                "temperature": 0.3,
            },
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        summary = data["choices"][0]["message"]["content"].strip()
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
        raise SummarizeError(f"AI summarisation failed: {exc}") from exc

    if not summary:
        raise SummarizeError("AI provider returned an empty summary")
    return summary


def format_summary(summary: str, results: list[SearchResult],
                   max_length: int = 4000) -> str:
    """Summary followed by a numbered source list (links we control)."""
    sources = "\n".join(
        f"[{i}] {result.title}\n{result.url}"
        for i, result in enumerate(results, 1)
    )
    text = f"🤖 AI 总结\n\n{summary}\n\n来源：\n{sources}"
    if len(text) <= max_length:
        return text
    # Keep the summary intact; drop trailing sources if needed.
    keep = max_length - len(summary) - 30
    return f"🤖 AI 总结\n\n{summary}\n\n来源：\n{sources[:max(keep, 0)].rstrip()}"

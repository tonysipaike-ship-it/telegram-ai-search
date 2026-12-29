"""Web search helpers for the Telegram bot.

Kept separate from ``bot.py`` so the parsing logic can be unit-tested
without a Telegram token or the python-telegram-bot package.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

SEARCH_API = "https://html.duckduckgo.com/html/"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 15
DEFAULT_LIMIT = 8


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str = ""

    def format(self) -> str:
        lines = [f"🔹 {self.title}", self.url]
        if self.snippet:
            lines.append(self.snippet)
        return "\n".join(lines)


def _real_url(href: str) -> str:
    """DuckDuckGo wraps result links in a redirect; unwrap the real URL."""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return target
    return href


def parse_results(html: str, limit: int = DEFAULT_LIMIT) -> list[SearchResult]:
    """Parse DuckDuckGo HTML results, de-duplicated by URL."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[SearchResult] = []
    seen: set[str] = set()

    for item in soup.select(".result"):
        link = item.select_one(".result__a") or item.select_one(".result__title a")
        if link is None:
            continue
        title = link.get_text(" ", strip=True)
        url = _real_url(link.get("href", "").strip())
        if not title or not url.startswith(("http://", "https://")):
            continue
        if url in seen:
            continue
        seen.add(url)

        snippet_el = item.select_one(".result__snippet")
        snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        results.append(SearchResult(title=title, url=url, snippet=snippet))
        if len(results) >= limit:
            break

    return results


MODES = ("telegram", "web")


def build_query(query: str, mode: str = "telegram") -> str:
    """Effective search string for a mode.

    ``telegram`` biases results toward Telegram channels/groups by
    appending "Telegram"; ``web`` searches the query as-is.
    """
    if mode not in MODES:
        raise ValueError(f"unknown search mode: {mode!r} (expected one of {MODES})")
    return f"{query} Telegram" if mode == "telegram" else query


def search_web(
    query: str,
    limit: int = DEFAULT_LIMIT,
    timeout: int = DEFAULT_TIMEOUT,
    mode: str = "telegram",
) -> list[SearchResult]:
    """Search for ``query`` in ``telegram`` or ``web`` mode.

    This is blocking I/O; call it via ``asyncio.to_thread`` from async code.
    Raises ``requests.RequestException`` on network/HTTP errors so callers
    can tell "search failed" apart from "no results".
    """
    response = requests.get(
        SEARCH_API,
        params={"q": build_query(query, mode)},
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    response.raise_for_status()
    return parse_results(response.text, limit=limit)


def format_results(results: list[SearchResult], max_length: int = 4000) -> str:
    """Join results, dropping whole entries instead of cutting a link."""
    chunks: list[str] = []
    length = 0
    for result in results:
        chunk = result.format()
        extra = len(chunk) + (2 if chunks else 0)
        if length + extra > max_length:
            break
        chunks.append(chunk)
        length += extra
    return "\n\n".join(chunks)

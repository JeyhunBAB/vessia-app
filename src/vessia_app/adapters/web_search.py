from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from vessia_app.config import Settings


_RESULT_LINK_RE = re.compile(
    r'<a[^>]*class="result__a"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>',
    re.DOTALL,
)
_RESULT_SNIPPET_RE = re.compile(r'class="result__snippet"[^>]*>(?P<snippet>.*?)</a>', re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCTUATION_RE = re.compile(r"\s+([,.;:!?])")


class WebSearchError(RuntimeError):
    """Raised when web search is disabled or an upstream request fails."""


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str = ""


@dataclass
class WebSearchClient:
    settings: Settings

    @property
    def is_enabled(self) -> bool:
        return self.settings.web_search_enabled and bool(self.settings.web_search_base_url)

    async def search(self, query: str, *, max_results: int | None = None) -> list[SearchResult]:
        query = query.strip()
        if not query:
            return []
        if not self.is_enabled:
            raise WebSearchError("Web search is disabled")

        limit = max(1, min(max_results or self.settings.web_search_max_results, 5))
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; Vessia/0.1; +https://duckduckgo.com)",
            "Accept": "text/html,application/xhtml+xml",
        }
        timeout = httpx.Timeout(self.settings.web_search_timeout_seconds)

        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            response = await client.get(
                self.settings.web_search_base_url,
                params={"q": query},
                headers=headers,
            )

        if response.status_code >= 400:
            detail = response.text.strip()[:300]
            raise WebSearchError(
                f"Web search request failed with HTTP {response.status_code}: {detail}"
            )

        return self._parse_results(response.text, limit=limit)

    def _parse_results(self, markup: str, *, limit: int) -> list[SearchResult]:
        matches = list(_RESULT_LINK_RE.finditer(markup))
        results: list[SearchResult] = []

        for index, match in enumerate(matches):
            block_end = matches[index + 1].start() if index + 1 < len(matches) else len(markup)
            block = markup[match.start():block_end]
            title = _clean_html_fragment(match.group("title"))
            url = self._extract_result_url(match.group("href"))
            snippet_match = _RESULT_SNIPPET_RE.search(block)
            snippet = (
                _clean_html_fragment(snippet_match.group("snippet"))
                if snippet_match is not None
                else ""
            )
            if title and url:
                results.append(SearchResult(title=title, url=url, snippet=snippet))
            if len(results) >= limit:
                break

        return results

    def _extract_result_url(self, raw_href: str) -> str:
        decoded = html.unescape(raw_href.strip())
        if decoded.startswith("//"):
            decoded = f"https:{decoded}"
        parsed = urlparse(decoded)
        if parsed.netloc.endswith("duckduckgo.com") and parsed.path == "/l/":
            target = parse_qs(parsed.query).get("uddg", [""])[0]
            if target:
                return unquote(target)
        return decoded


def _clean_html_fragment(value: str) -> str:
    text = _HTML_TAG_RE.sub(" ", value)
    text = html.unescape(text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return _SPACE_BEFORE_PUNCTUATION_RE.sub(r"\1", text)
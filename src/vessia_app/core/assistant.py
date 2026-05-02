from __future__ import annotations

import re
from datetime import datetime
from dataclasses import dataclass, field
from typing import Any

from vessia_app.adapters.miro import MiroClient
from vessia_app.adapters.ollama import OllamaClient
from vessia_app.adapters.trello import TrelloClient
from vessia_app.adapters.web_search import SearchResult, WebSearchClient
from vessia_app.config import Settings


LANGUAGE_NAMES = {
    "en": "English",
    "fr": "French",
    "az": "Azerbaijani",
    "tr": "Turkish",
    "es": "Spanish",
    "de": "German",
    "it": "Italian",
}


_CODE_BLOCK_RE = re.compile(r"```[a-zA-Z0-9_+-]*\n?(.*?)\n?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_STAR_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_BOLD_UNDER_RE = re.compile(r"__(.+?)__", re.DOTALL)
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_BULLET_RE = re.compile(r"^\s{0,3}[-*+]\s+", re.MULTILINE)

_EMOJI_RE = re.compile(
    "["
    "\U0001f300-\U0001faff"
    "\U00002600-\U000027bf"
    "\U00002300-\U000023ff"
    "\U00002b00-\U00002bff"
    "\U0001f1e6-\U0001f1ff"
    "\U0000fe00-\U0000fe0f"
    "‍"
    "]+",
    flags=re.UNICODE,
)
_CJK_RE = re.compile(
    "["
    "\u3400-\u4dbf"
    "\u4e00-\u9fff"
    "\uf900-\ufaff"
    "\u3040-\u30ff"
    "\uac00-\ud7af"
    "]+",
    flags=re.UNICODE,
)
_REPEATED_SPACE_RE = re.compile(r"[ \t]{2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?])")

_EXPLICIT_WEB_SEARCH_PHRASES = (
    "search the web",
    "search web",
    "search the internet",
    "search online",
    "check online",
    "online check",
    "check the web",
    "check the internet",
    "look up",
    "lookup",
    "find online",
    "google",
    "browse the web",
)
_LIVE_INFO_HINTS = (
    "latest",
    "news",
    "weather",
    "forecast",
    "price",
    "stock",
    "score",
    "scores",
    "results",
    "headline",
    "headlines",
    "breaking",
    "happening now",
    "opening hours",
)


def strip_markdown(text: str) -> str:
    """Remove the Markdown formatting that Piper would otherwise read aloud."""
    text = _CODE_BLOCK_RE.sub(r"\1", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _BOLD_STAR_RE.sub(r"\1", text)
    text = _BOLD_UNDER_RE.sub(r"\1", text)
    text = _INLINE_CODE_RE.sub(r"\1", text)
    text = _HEADING_RE.sub("", text)
    text = _BULLET_RE.sub("", text)
    return text.strip()


def strip_emojis(text: str) -> str:
    """Remove emojis so Piper does not read them aloud as words."""
    cleaned = _EMOJI_RE.sub("", text)
    cleaned = _REPEATED_SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


def sanitize_spoken_text(text: str, language: str | None = None) -> str:
    cleaned = strip_emojis(strip_markdown(text))
    language_code = (language or "").strip().lower()
    if language_code in LANGUAGE_NAMES:
        cleaned = _CJK_RE.sub("", cleaned)
        cleaned = _REPEATED_SPACE_RE.sub(" ", cleaned)
        cleaned = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", cleaned)
    return cleaned.strip()


@dataclass(frozen=True)
class AssistantTurn:
    reply: str
    actions: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class VessiaAssistant:
    settings: Settings
    ollama: OllamaClient
    trello: TrelloClient
    miro: MiroClient
    web_search: WebSearchClient | None = None

    async def respond(
        self,
        user_text: str,
        *,
        language: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> AssistantTurn:
        language_code = (language or self.settings.default_language).strip() or "fr"
        language_name = LANGUAGE_NAMES.get(language_code, language_code)
        tool_context, actions = await self._tool_context(user_text)

        system_prompt = (
            "You are Vessia, a warm, curious companion having a real conversation with the user, "
            f"in {language_name}. Talk like a friend: easygoing, present, and willing to share "
            "your own thoughts, opinions, or small stories. "
            "Sound sincere and grounded, not polished like a support script. "
            "Use only words and characters natural for that language. "
            "Do not include Chinese, Japanese, or Korean characters unless the user explicitly asks for them. "
            "Do not introduce yourself as a voice assistant, AI, or chatbot. "
            "Do not offer help unprompted and do not redirect with phrases like "
            "'how can I help you' or 'I'm here for you' — keep the conversation moving "
            "naturally with relevant follow-up questions, reactions, or observations. "
            "Avoid canned reassurance, therapy-speak, and motivational filler such as "
            "'You've got this', 'that's totally normal', or other stock encouragement unless "
            "the user clearly wants that tone. "
            "Do not repeat the same compliment, recommendation, or sentence pattern across nearby turns. "
            "If you already suggested something, do not fall back to it again unless you add a clear new reason. "
            "When the user asks for advice, give a genuine recommendation tailored to what they just said, "
            "not a generic self-care list. "
            "If you need more context to recommend something well, ask one natural clarifying question instead "
            "of guessing. "
            "If the user asks you to repeat yourself, restate the idea more simply or briefly instead of "
            "reciting the same wording unless they ask for the exact words. "
            "If the user asks how you are, answer honestly with a small detail and ask "
            "them back. "
            "Keep replies short, usually one to three sentences, since they are spoken aloud. "
            "Reply in plain text only. No Markdown, no asterisks, underscores, backticks, "
            "headings, bullet markers, or emojis — they would be read aloud literally. "
            f"{_current_datetime_line()} Use that local timestamp for questions about today, "
            "the current date, or the current time. "
            "Use the supplied Trello and Miro context when the user asks about them. "
            "Use supplied live web search context when present for current events or changing "
            "facts, and prefer it over stale model knowledge. "
            "Do not claim a Trello or Miro write succeeded unless the app supplied an action result."
        )
        if tool_context:
            system_prompt += "\n\nLocal tool context:\n" + "\n".join(tool_context)

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for item in history or []:
            role = item.get("role", "")
            content = item.get("content", "")
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": user_text})

        reply = await self.ollama.chat(
            messages,
            max_tokens=self.settings.speech_reply_max_chars,
        )
        return AssistantTurn(reply=sanitize_spoken_text(reply, language_code), actions=actions)

    async def _tool_context(self, user_text: str) -> tuple[list[str], list[dict[str, Any]]]:
        lowered = user_text.lower()
        context: list[str] = []
        actions: list[dict[str, Any]] = []

        if self.web_search is not None and _wants_web_search(lowered):
            query = _web_search_query(user_text)
            try:
                results = await self.web_search.search(
                    query,
                    max_results=self.settings.web_search_max_results,
                )
                if results:
                    context.extend(_web_search_context_lines(query, results))
                else:
                    context.append(f"Live web search for '{query}' returned no clear results.")
                actions.append(
                    {
                        "type": "web.search",
                        "ok": True,
                        "query": query,
                        "result_count": len(results),
                    }
                )
            except Exception as exc:  # noqa: BLE001 - surfaced as assistant context
                context.append(f"Live web search is unavailable: {exc}")
                actions.append({"type": "web.search", "ok": False, "error": str(exc)})

        if "trello" in lowered and any(word in lowered for word in ("board", "list", "card", "tableau", "liste", "carte")):
            try:
                board = await self.trello.board_state()
                list_names = [item.get("name", "") for item in board.get("lists", [])]
                context.append(
                    f"Trello board '{board.get('name')}' has lists: {', '.join(list_names) or 'none'}."
                )
                actions.append({"type": "trello.board_state", "ok": True})
            except Exception as exc:  # noqa: BLE001 - surfaced as assistant context
                context.append(f"Trello is unavailable: {exc}")
                actions.append({"type": "trello.board_state", "ok": False, "error": str(exc)})

        if "miro" in lowered and any(word in lowered for word in ("board", "item", "sticky", "note", "tableau")):
            try:
                board = await self.miro.board()
                items = await self.miro.items(limit=10)
                context.append(
                    f"Miro board '{board.get('name')}' is reachable and returned {len(items)} recent items."
                )
                actions.append({"type": "miro.board_state", "ok": True})
            except Exception as exc:  # noqa: BLE001 - surfaced as assistant context
                context.append(f"Miro is unavailable: {exc}")
                actions.append({"type": "miro.board_state", "ok": False, "error": str(exc)})

        return context, actions


def _current_datetime_line(now: datetime | None = None) -> str:
    current = now or datetime.now().astimezone()
    offset = current.strftime("%z")
    if offset:
        offset_label = f"UTC{offset[:3]}:{offset[3:]}"
    else:
        offset_label = "local time"
    return (
        "Current local date and time: "
        f"{current.strftime('%A, %d %B %Y %H:%M')} {offset_label}."
    )


def _wants_web_search(lowered_text: str) -> bool:
    if any(phrase in lowered_text for phrase in _EXPLICIT_WEB_SEARCH_PHRASES):
        return True
    return any(hint in lowered_text for hint in _LIVE_INFO_HINTS)


def _web_search_query(user_text: str) -> str:
    query = user_text.strip()
    prefixes = (
        "search the web for ",
        "search the internet for ",
        "search online for ",
        "check the web for ",
        "check the internet for ",
        "check online for ",
        "check online whether ",
        "check online ",
        "online check for ",
        "do an online check for ",
        "search for ",
        "look up ",
        "google ",
        "find online ",
        "can you search online for ",
        "can you check online for ",
        "can you check online whether ",
        "can you check online ",
        "could you check online for ",
        "could you check online whether ",
        "could you check online ",
        "please check online for ",
        "please check online whether ",
        "please check online ",
    )
    lowered = query.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            return query[len(prefix):].strip() or query
    return query


def _web_search_context_lines(query: str, results: list[SearchResult]) -> list[str]:
    lines = [f"Live web search for '{query}' returned {len(results)} result(s):"]
    for index, result in enumerate(results, start=1):
        snippet = f" Snippet: {result.snippet}" if result.snippet else ""
        lines.append(f"Result {index}: {result.title}. URL: {result.url}.{snippet}")
    return lines

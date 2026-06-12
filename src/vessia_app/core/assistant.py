from __future__ import annotations

import re
from datetime import datetime
from dataclasses import dataclass, field
from typing import Any

from vessia_app.adapters.browser_tabs import BrowserPageSnapshot, BrowserTab, ChromeTabsClient
from vessia_app.adapters.miro import MiroClient
from vessia_app.adapters.ollama import OllamaClient
from vessia_app.adapters.trello import TrelloClient
from vessia_app.adapters.web_search import SearchResult, WebSearchClient
from vessia_app.config import Settings


LANGUAGE_NAMES = {
    "en": "English",
    "fr": "French",
    "ru": "Russian",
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
_EXPLICIT_BROWSER_TAB_PHRASES = (
    "open chrome tabs",
    "chrome tabs",
    "browser tabs",
    "open tabs",
    "read my tabs",
    "read my chrome tabs",
    "what tabs do i have open",
    "what do i have open in chrome",
    "what do i have open in my browser",
    "current chrome tab",
    "current tab",
    "active tab",
    "summarize my tabs",
    "summarise my tabs",
)
_EXPLICIT_BROWSER_PAGE_PHRASES = (
    "summarize this tab",
    "summarise this tab",
    "summarize current tab",
    "summarise current tab",
    "summarize this page",
    "summarise this page",
    "read this page",
    "summarize whatsapp messages",
    "summarise whatsapp messages",
    "read whatsapp messages",
    "summarize messages from whatsapp",
    "summarise messages from whatsapp",
    "summarize messages in whatsapp",
    "summarise messages in whatsapp",
)
_REPEAT_REQUEST_PHRASES = (
    "repeat what you just said",
    "can you repeat what you just said",
    "can you repeat that",
    "repeat that",
    "say that again",
    "can you say that again",
    "what did you just say",
    "tell me again",
)
_EXACT_REPEAT_HINTS = (
    "exactly",
    "exact words",
    "word for word",
    "verbatim",
)
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")
_FRENCH_STOPWORDS = {
    "je",
    "tu",
    "il",
    "elle",
    "on",
    "nous",
    "vous",
    "ils",
    "elles",
    "ne",
    "pas",
    "de",
    "du",
    "des",
    "la",
    "le",
    "les",
    "un",
    "une",
    "et",
    "ou",
    "mais",
    "donc",
    "car",
    "que",
    "qui",
    "quoi",
    "quand",
    "comment",
    "pour",
    "avec",
    "sans",
    "dans",
    "sur",
    "chez",
    "est",
    "suis",
    "es",
    "sommes",
    "etes",
    "sont",
    "ai",
    "as",
    "avons",
    "avez",
    "ont",
    "bonjour",
    "merci",
    "oui",
    "non",
    "aujourd'hui",
    "demain",
    "hier",
    "parce",
}
_FRENCH_COMPLEXITY_MARKERS = (
    "parce que",
    "pendant que",
    "alors que",
    "tandis que",
    "bien que",
    "afin que",
    "cependant",
    "pourtant",
    "neanmoins",
    "en revanche",
    "en effet",
    "il faut que",
    "je pense que",
    "j'aimerais",
    "j'aurais",
    "si j'avais",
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
    chrome_tabs: ChromeTabsClient | None = None

    async def respond(
        self,
        user_text: str,
        *,
        language: str | None = None,
        french_tutor_mode: bool | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> AssistantTurn:
        language_code = (language or self.settings.default_language).strip() or "fr"
        language_name = LANGUAGE_NAMES.get(language_code, language_code)
        history = history or []
        last_assistant_reply = _last_assistant_reply(history)
        tool_context, actions = await self._tool_context(user_text)
        tutor_enabled = french_tutor_mode if french_tutor_mode is not None else language_code.lower() == "fr"
        french_tutor_guidance = ""
        if language_code.lower() == "fr" and tutor_enabled:
            french_tutor_guidance = _french_tutor_guidance(history, user_text)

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
            "Use supplied Chrome tab context when the user asks about open Chrome tabs or what is open in the browser. "
            "Use supplied Chrome page context when the user asks about the visible contents of a tab or to summarize WhatsApp messages on screen. "
            "Use supplied live web search context when present for current events or changing "
            "facts, and prefer it over stale model knowledge. "
            "Do not claim a Trello or Miro write succeeded unless the app supplied an action result."
        )
        if french_tutor_guidance:
            system_prompt += f" {french_tutor_guidance}"
        if _wants_repeat_rephrase(user_text) and last_assistant_reply:
            system_prompt += (
                " The user is asking you to restate your previous reply. Rephrase your last reply "
                "in noticeably different words, a little shorter if possible. Do not begin with "
                "phrases like 'Sure', 'I said', or 'As I said', and do not recite the same wording."
            )
        if tool_context:
            system_prompt += "\n\nLocal tool context:\n" + "\n".join(tool_context)

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for item in history:
            role = item.get("role", "")
            content = item.get("content", "")
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})
        user_message = user_text
        if _wants_repeat_rephrase(user_text) and last_assistant_reply:
            user_message = (
                "Restate your most recent reply in different words, a little shorter if possible. "
                "Do not start with phrases like 'Sure', 'I said', or 'As I said'. "
                f"Keep the same meaning. Original reply: {last_assistant_reply}"
            )
        messages.append({"role": "user", "content": user_message})

        reply = await self.ollama.chat(
            messages,
            max_tokens=self.settings.speech_reply_max_chars,
        )
        return AssistantTurn(reply=sanitize_spoken_text(reply, language_code), actions=actions)

    async def _tool_context(self, user_text: str) -> tuple[list[str], list[dict[str, Any]]]:
        lowered = user_text.lower()
        context: list[str] = []
        actions: list[dict[str, Any]] = []

        wants_browser_page = _wants_browser_page_context(lowered)

        if self.chrome_tabs is not None and wants_browser_page:
            browser_query = _browser_page_query(lowered)
            try:
                snapshot = await self.chrome_tabs.page_snapshot(query=browser_query)
                if snapshot.text:
                    context.extend(_browser_page_context_lines(snapshot))
                elif snapshot.kind == "whatsapp":
                    context.append("The WhatsApp tab is open, but no visible message text could be read from the current view.")
                else:
                    context.append("The current Chrome page has no readable visible text in the current view.")
                action: dict[str, Any] = {
                    "type": "browser.page",
                    "ok": True,
                    "kind": snapshot.kind,
                    "message_count": snapshot.message_count,
                }
                if browser_query:
                    action["query"] = browser_query
                actions.append(action)
            except Exception as exc:  # noqa: BLE001 - surfaced as assistant context
                context.append(f"Google Chrome page reading is unavailable: {exc}")
                actions.append({"type": "browser.page", "ok": False, "error": str(exc)})

        if self.chrome_tabs is not None and _wants_browser_tabs(lowered) and not wants_browser_page:
            try:
                tabs = await self.chrome_tabs.tabs(limit=20)
                if tabs:
                    context.extend(_browser_tabs_context_lines(tabs))
                else:
                    context.append("Google Chrome is not running or has no readable open tabs.")
                actions.append({"type": "browser.tabs", "ok": True, "tab_count": len(tabs)})
            except Exception as exc:  # noqa: BLE001 - surfaced as assistant context
                context.append(f"Google Chrome tab access is unavailable: {exc}")
                actions.append({"type": "browser.tabs", "ok": False, "error": str(exc)})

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


def _wants_browser_tabs(lowered_text: str) -> bool:
    if any(phrase in lowered_text for phrase in _EXPLICIT_BROWSER_TAB_PHRASES):
        return True
    mentions_tabs = "tab" in lowered_text
    mentions_browser = "chrome" in lowered_text or "browser" in lowered_text
    return mentions_tabs and mentions_browser


def _wants_browser_page_context(lowered_text: str) -> bool:
    if any(phrase in lowered_text for phrase in _EXPLICIT_BROWSER_PAGE_PHRASES):
        return True
    wants_summary = any(word in lowered_text for word in ("summarize", "summarise", "summary", "read"))
    whatsapp_content = "whatsapp" in lowered_text and any(
        word in lowered_text for word in ("message", "messages", "chat", "conversation")
    )
    current_page = any(phrase in lowered_text for phrase in ("this tab", "current tab", "this page", "current page"))
    return whatsapp_content or (wants_summary and current_page)


def _browser_page_query(lowered_text: str) -> str | None:
    if "whatsapp" in lowered_text:
        return "whatsapp"
    return None


def _wants_repeat_rephrase(user_text: str) -> bool:
    lowered_text = user_text.lower()
    if any(hint in lowered_text for hint in _EXACT_REPEAT_HINTS):
        return False
    return any(phrase in lowered_text for phrase in _REPEAT_REQUEST_PHRASES)


def _last_assistant_reply(history: list[dict[str, str]]) -> str:
    for item in reversed(history):
        if item.get("role") == "assistant":
            return item.get("content", "").strip()
    return ""


def _french_tutor_guidance(history: list[dict[str, str]], current_user_text: str) -> str:
    level = _estimate_french_level(history, current_user_text)
    level_guidance = {
        "A1": "Use very short sentences, frequent repetition, and basic everyday vocabulary.",
        "A2": "Use short practical phrases and introduce one slightly new grammar pattern at a time.",
        "B1": "Use natural conversation with moderate detail and occasional connectors like parce que or cependant.",
        "B2": "Use richer vocabulary and mixed tenses while keeping explanations concise and clear.",
        "C1": "Use advanced, nuanced French and challenge the learner with idiomatic but still comprehensible phrasing.",
    }[level]
    return (
        "French Tutor Mode is active. Act like a patient French tutor and conversational partner. "
        f"Estimated learner level for this conversation: {level}. {level_guidance} "
        "Primarily respond in French. If the learner seems confused or asks directly, add a brief English clarification in one sentence max. "
        "Apply this same tutoring behavior for both typed messages and spoken/transcribed messages. "
        "After the main reply, include exactly one short coaching line starting with 'Conseil:'. "
        "When the learner makes a clear French mistake, gently provide the corrected phrasing inside that coaching line. "
        "When the learner makes a major mistake in grammar or word order, include one full corrected sentence in that coaching line using the pattern 'Phrase correcte: ...'. "
        "Keep the correction practical and directly reusable in conversation. "
        "Progressively raise difficulty as the learner improves: first vocabulary, then sentence length, then grammar precision. "
        "Do not overload a turn with many corrections; keep it motivating and practical for spoken practice."
    )


def _estimate_french_level(history: list[dict[str, str]], current_user_text: str) -> str:
    recent_user_messages: list[str] = [
        item.get("content", "") for item in history if item.get("role") == "user" and item.get("content")
    ]
    recent_user_messages.append(current_user_text)
    sample = " ".join(recent_user_messages[-8:]).strip().lower()
    if not sample:
        return "A1"

    tokens = _WORD_RE.findall(sample)
    if not tokens:
        return "A1"

    french_hits = sum(1 for token in tokens if token in _FRENCH_STOPWORDS)
    french_ratio = french_hits / max(1, len(tokens))

    sentence_lengths = [len(_WORD_RE.findall(chunk)) for chunk in re.split(r"[.!?]+", sample) if chunk.strip()]
    avg_sentence_len = sum(sentence_lengths) / len(sentence_lengths) if sentence_lengths else 0.0

    complexity_hits = sum(sample.count(marker) for marker in _FRENCH_COMPLEXITY_MARKERS)

    if len(tokens) < 10 or french_ratio < 0.08:
        return "A1"
    if avg_sentence_len < 7 and complexity_hits == 0:
        return "A2"
    if complexity_hits >= 4 and avg_sentence_len >= 16:
        return "C1"
    if complexity_hits >= 2 or avg_sentence_len >= 13:
        return "B2"
    return "B1"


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


def _browser_tabs_context_lines(tabs: list[BrowserTab]) -> list[str]:
    lines = [f"Google Chrome currently has {len(tabs)} readable open tab(s):"]
    for tab in tabs:
        title = tab.title or tab.url or f"Tab {tab.tab_index}"
        active = " (active)" if tab.active else ""
        url = f" URL: {tab.url}" if tab.url else ""
        lines.append(f"Window {tab.window_index}, tab {tab.tab_index}{active}: {title}.{url}")
    return lines


def _browser_page_context_lines(snapshot: BrowserPageSnapshot) -> list[str]:
    if snapshot.kind == "whatsapp":
        label = f" '{snapshot.chat_title}'" if snapshot.chat_title else ""
        lines = [
            f"Visible Chrome content is a WhatsApp chat{label} with {snapshot.message_count} readable recent message(s)."
        ]
        lines.extend(
            f"WhatsApp message: {line.strip()}"
            for line in snapshot.text.splitlines()
            if line.strip()
        )
        return lines

    title = snapshot.title or snapshot.url or "current Chrome page"
    lines = [f"Visible Chrome page content is from '{title}'."]
    lines.extend(
        f"Page text: {line.strip()}"
        for line in snapshot.text.splitlines()
        if line.strip()
    )
    return lines

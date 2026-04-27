from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from voxa_app.adapters.miro import MiroClient
from voxa_app.adapters.ollama import OllamaClient
from voxa_app.adapters.trello import TrelloClient
from voxa_app.config import Settings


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


@dataclass(frozen=True)
class AssistantTurn:
    reply: str
    actions: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class VoxaAssistant:
    settings: Settings
    ollama: OllamaClient
    trello: TrelloClient
    miro: MiroClient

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
            "You are Voxa, a local multilingual voice-avatar assistant. "
            f"Reply in {language_name}. Keep spoken replies concise and useful. "
            "Reply in plain text only. Do not use Markdown formatting: no asterisks, "
            "underscores, backticks, headings, or bullet markers. The reply will be "
            "read aloud, so any formatting symbols would be spoken literally. "
            "Use the supplied Trello and Miro context when present. "
            "Do not claim that a Trello or Miro write succeeded unless the app supplied an action result."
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
        return AssistantTurn(reply=strip_markdown(reply), actions=actions)

    async def _tool_context(self, user_text: str) -> tuple[list[str], list[dict[str, Any]]]:
        lowered = user_text.lower()
        context: list[str] = []
        actions: list[dict[str, Any]] = []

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

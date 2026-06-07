from __future__ import annotations

import asyncio
import json
import shutil
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from vessia_app.config import Settings


_FIELD_SEPARATOR = "\x1f"
_ROW_SEPARATOR = "\x1e"
_NOT_RUNNING_SENTINEL = "__NOT_RUNNING__"
_PAGE_SNAPSHOT_JS = r"""
(() => {
    const clean = (value) => (value || "").replace(/\u00a0/g, " ").replace(/\s+/g, " ").trim();
    const splitLines = (value) => (value || "").split(/\n+/).map(clean).filter(Boolean);
    const title = document.title || "";
    const url = location.href || "";

    if (/web\.whatsapp\.com/i.test(location.hostname || "")) {
        const chatTitle = clean(
            document.querySelector('#main header [title]')?.getAttribute('title') ||
            document.querySelector('#main header span[dir="auto"]')?.textContent ||
            document.querySelector('header span[title]')?.getAttribute('title') ||
            ""
        );
        const messageNodes = Array.from(document.querySelectorAll('#main [data-pre-plain-text]')).slice(-12);
        const messages = messageNodes
            .map((node) => {
                const meta = clean(node.getAttribute('data-pre-plain-text') || "");
                const textParts = Array.from(node.querySelectorAll('span.selectable-text span, span.selectable-text'))
                    .map((item) => clean(item.textContent || ""))
                    .filter(Boolean);
                const fallbackText = splitLines(node.innerText || "").join(" ");
                const text = (textParts.join(" ") || fallbackText).trim();
                if (!text) {
                    return null;
                }
                return { meta, text };
            })
            .filter(Boolean);

        return JSON.stringify({
            kind: 'whatsapp',
            title,
            url,
            chatTitle,
            messageCount: messages.length,
            text: messages.map((item) => [item.meta, item.text].filter(Boolean).join(' ')).join('\n').slice(0, 6000),
        });
    }

    const main = document.querySelector('main, article, [role="main"]');
    const lines = splitLines((main && main.innerText) || document.body.innerText || "").slice(0, 80);
    return JSON.stringify({
        kind: 'page',
        title,
        url,
        chatTitle: '',
        messageCount: 0,
        text: lines.join('\n').slice(0, 6000),
    });
})();
""".strip()
_APPLE_SCRIPT_LINES = (
        'set fieldSeparator to ASCII character 31',
        'set rowSeparator to ASCII character 30',
        'set output to ""',
        'tell application "Google Chrome"',
        f'if not running then return "{_NOT_RUNNING_SENTINEL}"',
        'repeat with w from 1 to count of windows',
        'set activeIndex to active tab index of window w',
        'repeat with tIndex from 1 to count of tabs of window w',
        'set currentTab to tab tIndex of window w',
        'if tIndex = activeIndex then',
        'set isActive to "1"',
        'else',
        'set isActive to "0"',
        'end if',
        'set output to output & (w as text) & fieldSeparator & (tIndex as text) & fieldSeparator & isActive & fieldSeparator & (title of currentTab) & fieldSeparator & (URL of currentTab) & rowSeparator',
        'end repeat',
        'end repeat',
        'end tell',
        'return output',
)


class BrowserTabsError(RuntimeError):
    """Raised when local browser tab access is unavailable or denied."""


@dataclass(frozen=True)
class BrowserTab:
    window_index: int
    tab_index: int
    active: bool
    title: str
    url: str


@dataclass(frozen=True)
class BrowserPageSnapshot:
    title: str
    url: str
    kind: str = "page"
    text: str = ""
    chat_title: str = ""
    message_count: int = 0
    window_index: int = 0
    tab_index: int = 0


@dataclass
class ChromeTabsClient:
    settings: Settings
    script_timeout_seconds: float = 5.0

    @property
    def is_supported(self) -> bool:
        return shutil.which("osascript") is not None

    async def tabs(self, *, limit: int = 10) -> list[BrowserTab]:
        self._require_support()
        payload = await self._run_osascript(_APPLE_SCRIPT_LINES, _browser_tabs_error_message)
        if payload.strip() == _NOT_RUNNING_SENTINEL:
            return []

        results: list[BrowserTab] = []
        for row in payload.split(_ROW_SEPARATOR):
            if not row.strip():
                continue
            parts = row.split(_FIELD_SEPARATOR, 4)
            if len(parts) != 5:
                continue
            window_index, tab_index, active, title, url = parts
            title = title.strip()
            url = _sanitize_url(url.strip())
            if not title and not url:
                continue
            results.append(
                BrowserTab(
                    window_index=int(window_index or 0),
                    tab_index=int(tab_index or 0),
                    active=active == "1",
                    title=title,
                    url=url,
                )
            )
            if len(results) >= max(1, limit):
                break
        return results

    async def find_tab(self, query: str, *, limit: int = 50) -> BrowserTab | None:
        lowered_query = query.strip().lower()
        if not lowered_query:
            return None
        tabs = await self.tabs(limit=max(1, limit))
        matches = [
            tab
            for tab in tabs
            if lowered_query in f"{tab.title} {tab.url}".lower()
        ]
        if not matches:
            return None
        matches.sort(key=lambda tab: (not tab.active, tab.window_index, tab.tab_index))
        return matches[0]

    async def page_snapshot(self, *, query: str | None = None) -> BrowserPageSnapshot:
        self._require_support()
        target_tab = await self.find_tab(query, limit=50) if query else None
        if query and target_tab is None:
            raise BrowserTabsError(f"No open Google Chrome tab matched '{query}'.")

        target_reference = _page_target_reference(target_tab)
        script_line = f"execute {target_reference} javascript {_apple_script_string(_PAGE_SNAPSHOT_JS)}"
        payload = await self._run_osascript(
            (
                'tell application "Google Chrome"',
                'if not running then error "Google Chrome is not running."',
                script_line,
                'end tell',
            ),
            _browser_page_error_message,
        )
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise BrowserTabsError("Chrome page reader returned unreadable data.") from exc

        return BrowserPageSnapshot(
            title=str(data.get("title") or "").strip(),
            url=_sanitize_url(str(data.get("url") or "").strip()),
            kind=str(data.get("kind") or "page").strip() or "page",
            text=str(data.get("text") or "").strip(),
            chat_title=str(data.get("chatTitle") or "").strip(),
            message_count=int(data.get("messageCount") or 0),
            window_index=target_tab.window_index if target_tab is not None else 0,
            tab_index=target_tab.tab_index if target_tab is not None else 0,
        )

    def _require_support(self) -> None:
        if not self.is_supported:
            raise BrowserTabsError("Chrome tab access is only supported on macOS via osascript.")

    async def _run_osascript(
        self,
        lines: tuple[str, ...],
        error_formatter,
    ) -> str:
        cmd = ["osascript"]
        for line in lines:
            cmd.extend(["-e", line])
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=self.script_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            proc.kill()
            await proc.communicate()
            raise BrowserTabsError(
                "Chrome lookup timed out. Approve macOS Automation access if prompted."
            ) from exc

        if proc.returncode != 0:
            detail = (stderr or stdout).decode("utf-8", errors="replace").strip()
            raise BrowserTabsError(error_formatter(detail))
        return stdout.decode("utf-8", errors="replace")


def _sanitize_url(value: str) -> str:
    if not value:
        return ""
    parsed = urlsplit(value)
    if not parsed.scheme and not parsed.netloc:
        return value
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def _page_target_reference(tab: BrowserTab | None) -> str:
    if tab is None:
        return "active tab of front window"
    return f"tab {tab.tab_index} of window {tab.window_index}"


def _apple_script_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _browser_tabs_error_message(detail: str) -> str:
    lowered = detail.lower()
    if "not authorized" in lowered or "-1743" in lowered:
        return (
            "Chrome tab access was denied. Allow Automation access for Terminal or Python in "
            "System Settings > Privacy & Security > Automation."
        )
    if "application isn't running" in lowered or "application is not running" in lowered:
        return "Google Chrome is not running."
    if "can’t get application \"google chrome\"" in lowered:
        return "Google Chrome is not installed."
    return f"Chrome tab lookup failed: {detail[:500] or 'unknown error'}"


def _browser_page_error_message(detail: str) -> str:
    lowered = detail.lower()
    if (
        "allow javascript from apple events" in lowered
        or "executing javascript through applescript is turned off" in lowered
    ):
        return (
            "Chrome page reading is disabled. In Chrome, open View > Developer > "
            "Allow JavaScript from Apple Events, then retry."
        )
    if "not authorized" in lowered or "-1743" in lowered:
        return (
            "Chrome page reading was denied. Allow Automation access for Terminal or Python in "
            "System Settings > Privacy & Security > Automation."
        )
    if "application isn't running" in lowered or "application is not running" in lowered:
        return "Google Chrome is not running."
    if "can’t get application \"google chrome\"" in lowered:
        return "Google Chrome is not installed."
    return f"Chrome page reading failed: {detail[:500] or 'unknown error'}"
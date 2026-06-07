import pytest

from vessia_app.adapters.browser_tabs import BrowserPageSnapshot, BrowserTab
from vessia_app.core.assistant import VessiaAssistant
from vessia_app.adapters.web_search import SearchResult
from vessia_app.config import Settings


class FakeOllamaClient:
    def __init__(self, reply: str = "Bonjour"):
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []

    async def chat(self, messages, *, max_tokens=None):
        self.calls.append(messages)
        return self.reply


class FakeWebSearchClient:
    def __init__(self, results: list[SearchResult]):
        self.results = results
        self.queries: list[tuple[str, int | None]] = []

    async def search(self, query: str, *, max_results: int | None = None):
        self.queries.append((query, max_results))
        return self.results


class FakeChromeTabsClient:
    def __init__(self, tabs: list[BrowserTab], page_snapshot: BrowserPageSnapshot | None = None):
        self._tabs = tabs
        self._page_snapshot = page_snapshot
        self.limits: list[int] = []
        self.snapshot_queries: list[str | None] = []

    async def tabs(self, *, limit: int = 10):
        self.limits.append(limit)
        return self._tabs[:limit]

    async def page_snapshot(self, *, query: str | None = None):
        self.snapshot_queries.append(query)
        if self._page_snapshot is None:
            raise AssertionError("Unexpected page_snapshot call")
        return self._page_snapshot


@pytest.mark.asyncio
async def test_assistant_includes_current_datetime_in_system_prompt(monkeypatch):
    fake_ollama = FakeOllamaClient()
    monkeypatch.setattr(
        "vessia_app.core.assistant._current_datetime_line",
        lambda now=None: "Current local date and time: Tuesday, 29 April 2026 10:00 UTC+00:00.",
    )

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond("What date is it today?")

    assert "Current local date and time: Tuesday, 29 April 2026 10:00 UTC+00:00." in fake_ollama.calls[0][0]["content"]


@pytest.mark.asyncio
async def test_assistant_uses_live_web_context_for_web_queries():
    fake_ollama = FakeOllamaClient()
    fake_web_search = FakeWebSearchClient(
        [
            SearchResult(
                title="Paris weather today",
                url="https://example.com/paris-weather",
                snippet="Light rain with a high of 18C.",
            )
        ]
    )

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None, fake_web_search)
    turn = await assistant.respond("Search the web for weather in Paris today")

    assert fake_web_search.queries == [("weather in Paris today", 3)]
    assert "Live web search for 'weather in Paris today' returned 1 result(s):" in fake_ollama.calls[0][0]["content"]
    assert "Paris weather today. URL: https://example.com/paris-weather. Snippet: Light rain with a high of 18C." in fake_ollama.calls[0][0]["content"]
    assert turn.actions == [{"type": "web.search", "ok": True, "query": "weather in Paris today", "result_count": 1}]


@pytest.mark.asyncio
async def test_assistant_uses_live_web_context_for_check_online_queries():
    fake_ollama = FakeOllamaClient()
    fake_web_search = FakeWebSearchClient(
        [
            SearchResult(
                title="Hugging Face leadership",
                url="https://example.com/hf-ceo",
                snippet="Clément Delangue is the CEO of Hugging Face.",
            )
        ]
    )

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None, fake_web_search)
    turn = await assistant.respond("Can you check online who is the CEO of Hugging Face?")

    assert fake_web_search.queries == [("who is the CEO of Hugging Face?", 3)]
    assert "Live web search for 'who is the CEO of Hugging Face?' returned 1 result(s):" in fake_ollama.calls[0][0]["content"]
    assert turn.actions == [{"type": "web.search", "ok": True, "query": "who is the CEO of Hugging Face?", "result_count": 1}]


@pytest.mark.asyncio
async def test_assistant_uses_chrome_tab_context_for_tab_queries():
    fake_ollama = FakeOllamaClient()
    fake_chrome_tabs = FakeChromeTabsClient(
        [
            BrowserTab(
                window_index=1,
                tab_index=1,
                active=True,
                title="Inbox - Gmail",
                url="https://mail.google.com/mail/u/0/",
            ),
            BrowserTab(
                window_index=1,
                tab_index=2,
                active=False,
                title="OpenAI",
                url="https://openai.com/",
            ),
        ]
    )

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None, None, fake_chrome_tabs)
    turn = await assistant.respond("What do I have open in Chrome right now?")

    assert fake_chrome_tabs.limits == [20]
    assert "Google Chrome currently has 2 readable open tab(s):" in fake_ollama.calls[0][0]["content"]
    assert "Window 1, tab 1 (active): Inbox - Gmail. URL: https://mail.google.com/mail/u/0/" in fake_ollama.calls[0][0]["content"]
    assert turn.actions == [{"type": "browser.tabs", "ok": True, "tab_count": 2}]


@pytest.mark.asyncio
async def test_assistant_uses_whatsapp_page_context_for_message_summary_queries():
    fake_ollama = FakeOllamaClient()
    fake_chrome_tabs = FakeChromeTabsClient(
        [],
        page_snapshot=BrowserPageSnapshot(
            title="WhatsApp",
            url="https://web.whatsapp.com/",
            kind="whatsapp",
            text="[10:00] Alex: Meet at 7?\n[10:02] You: Yes, works for me.",
            chat_title="Alex",
            message_count=2,
            window_index=1,
            tab_index=15,
        ),
    )

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None, None, fake_chrome_tabs)
    turn = await assistant.respond("Can you summarize my WhatsApp messages?")

    assert fake_chrome_tabs.snapshot_queries == ["whatsapp"]
    assert "Visible Chrome content is a WhatsApp chat 'Alex' with 2 readable recent message(s)." in fake_ollama.calls[0][0]["content"]
    assert "WhatsApp message: [10:00] Alex: Meet at 7?" in fake_ollama.calls[0][0]["content"]
    assert turn.actions == [{"type": "browser.page", "ok": True, "kind": "whatsapp", "message_count": 2, "query": "whatsapp"}]


@pytest.mark.asyncio
async def test_assistant_prompt_discourages_canned_reassurance_and_verbatim_repetition():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond("Can you repeat what you just said?")

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert "Avoid canned reassurance, therapy-speak, and motivational filler" in system_prompt
    assert "Do not repeat the same compliment, recommendation, or sentence pattern across nearby turns." in system_prompt
    assert "If the user asks you to repeat yourself, restate the idea more simply or briefly" in system_prompt


@pytest.mark.asyncio
async def test_assistant_prompt_adds_extra_paraphrase_guidance_for_repeat_requests():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond(
        "Can you repeat what you just said?",
        history=[{"role": "assistant", "content": "Healthy relationships need mutual respect and growth."}],
    )

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert "The user is asking you to restate your previous reply." in system_prompt
    assert "Do not begin with phrases like 'Sure', 'I said', or 'As I said'" in system_prompt


@pytest.mark.asyncio
async def test_assistant_rewrites_repeat_requests_into_paraphrase_task():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond(
        "Can you repeat what you just said?",
        history=[{"role": "assistant", "content": "Healthy relationships need mutual respect and growth."}],
    )

    assert fake_ollama.calls[0][-1]["role"] == "user"
    assert "Restate your most recent reply in different words" in fake_ollama.calls[0][-1]["content"]
    assert "Original reply: Healthy relationships need mutual respect and growth." in fake_ollama.calls[0][-1]["content"]


@pytest.mark.asyncio
async def test_assistant_enables_french_tutor_mode_when_language_is_french():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond("Salut, je veux pratiquer mon francais", language="fr")

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert "French Tutor Mode is active." in system_prompt
    assert "Estimated learner level for this conversation:" in system_prompt
    assert "include exactly one short coaching line starting with 'Conseil:'" in system_prompt
    assert "both typed messages and spoken/transcribed messages" in system_prompt
    assert "Phrase correcte:" in system_prompt


@pytest.mark.asyncio
async def test_assistant_french_tutor_mode_estimates_beginner_level_for_short_input():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond("Bonjour", language="fr")

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert "Estimated learner level for this conversation: A1." in system_prompt


@pytest.mark.asyncio
async def test_assistant_french_tutor_mode_estimates_higher_level_for_complex_input():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond(
        (
            "Je pense que je progresse parce que je lis en francais tous les jours, "
            "cependant j'aimerais mieux comprendre les nuances quand les gens parlent vite."
        ),
        language="fr",
    )

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert any(
        f"Estimated learner level for this conversation: {level}." in system_prompt
        for level in ("B1", "B2", "C1")
    )


@pytest.mark.asyncio
async def test_assistant_can_disable_french_tutor_mode_explicitly():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond(
        "Salut, je veux juste discuter normalement",
        language="fr",
        french_tutor_mode=False,
    )

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert "French Tutor Mode is active." not in system_prompt
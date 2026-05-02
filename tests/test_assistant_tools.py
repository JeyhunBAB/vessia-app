import pytest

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
async def test_assistant_prompt_discourages_canned_reassurance_and_verbatim_repetition():
    fake_ollama = FakeOllamaClient()

    assistant = VessiaAssistant(Settings(), fake_ollama, None, None)
    await assistant.respond("Can you repeat what you just said?")

    system_prompt = fake_ollama.calls[0][0]["content"]
    assert "Avoid canned reassurance, therapy-speak, and motivational filler" in system_prompt
    assert "Do not repeat the same compliment, recommendation, or sentence pattern across nearby turns." in system_prompt
    assert "If the user asks you to repeat yourself, restate the idea more simply or briefly" in system_prompt
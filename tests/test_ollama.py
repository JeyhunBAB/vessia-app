import json

import httpx
import pytest

from vessia_app.adapters.ollama import OllamaClient
from vessia_app.config import Settings


class FakeAsyncClient:
    def __init__(self, response: httpx.Response):
        self.response = response
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, json):
        self.requests.append((url, json))
        return self.response


@pytest.mark.asyncio
async def test_ollama_chat_uses_api_chat(monkeypatch):
    response = httpx.Response(
        200,
        content=json.dumps({"message": {"content": "Bonjour"}}).encode(),
    )
    fake = FakeAsyncClient(response)
    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: fake)

    client = OllamaClient(Settings(ollama_api_base="http://ollama.local", ollama_model="qwen3:8b"))
    reply = await client.chat([{"role": "user", "content": "Salut"}])

    assert reply == "Bonjour"
    assert fake.requests[0][0] == "http://ollama.local/api/chat"
    assert fake.requests[0][1]["model"] == "qwen3:8b"
    assert fake.requests[0][1]["stream"] is False
    assert fake.requests[0][1]["think"] is False

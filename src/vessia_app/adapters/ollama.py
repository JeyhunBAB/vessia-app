from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from vessia_app.config import Settings


class OllamaError(RuntimeError):
    """Raised when the local Ollama API cannot satisfy a request."""


@dataclass
class OllamaClient:
    settings: Settings

    async def tags(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.settings.ollama_api_base}/api/tags")
        if response.status_code >= 400:
            raise OllamaError(f"Ollama tags request failed with HTTP {response.status_code}")
        payload = response.json()
        return list(payload.get("models", []))

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.settings.ollama_model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "temperature": self.settings.ollama_temperature,
            },
        }
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens

        timeout = httpx.Timeout(self.settings.ollama_timeout_seconds)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{self.settings.ollama_api_base}/api/chat",
                json=payload,
            )

        if response.status_code >= 400:
            raise OllamaError(f"Ollama chat request failed with HTTP {response.status_code}")

        payload = response.json()
        message = payload.get("message") or {}
        content = str(message.get("content") or "").strip()
        if not content:
            raise OllamaError("Ollama returned an empty chat response")
        return content

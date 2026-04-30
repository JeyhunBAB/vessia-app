from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

import httpx

from vessia_app.config import Settings


class MiroError(RuntimeError):
    """Raised when Miro is not configured or returns an error."""


@dataclass
class MiroClient:
    settings: Settings
    base_url: str = "https://api.miro.com/v2"

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.miro_access_token and self.settings.miro_board_id)

    async def board(self) -> dict[str, Any]:
        self._require_config()
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await self._request_with_backoff(
                client,
                "GET",
                f"{self.base_url}/boards/{self.settings.miro_board_id}",
            )
        return self._json_or_error(response, "Miro board lookup failed")

    async def items(self, *, limit: int = 20) -> list[dict[str, Any]]:
        self._require_config()
        params = {"limit": max(1, min(limit, 50))}
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await self._request_with_backoff(
                client,
                "GET",
                f"{self.base_url}/boards/{self.settings.miro_board_id}/items",
                params=params,
            )
        payload = self._json_or_error(response, "Miro items lookup failed")
        return list(payload.get("data", []))

    async def create_sticky_note(
        self,
        *,
        content: str,
        x: float = 0,
        y: float = 0,
        fill_color: str = "light_yellow",
    ) -> dict[str, Any]:
        self._require_config()
        payload = {
            "data": {
                "content": content,
                "shape": "square",
            },
            "style": {
                "fillColor": fill_color,
                "textAlign": "center",
                "textAlignVertical": "top",
            },
            "position": {
                "x": x,
                "y": y,
            },
        }
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await self._request_with_backoff(
                client,
                "POST",
                f"{self.base_url}/boards/{self.settings.miro_board_id}/sticky_notes",
                json=payload,
            )
        return self._json_or_error(response, "Miro sticky note creation failed")

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.settings.miro_access_token}",
            "Content-Type": "application/json",
        }

    def _require_config(self) -> None:
        if not self.is_configured:
            raise MiroError("Miro is not configured. Set MIRO_ACCESS_TOKEN and MIRO_BOARD_ID.")

    async def _request_with_backoff(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}) or {})
        headers.update(self._headers())
        last_response: httpx.Response | None = None
        for attempt in range(3):
            response = await client.request(method, url, headers=headers, **kwargs)
            last_response = response
            if response.status_code != 429:
                return response
            retry_after = response.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 1.0 + attempt
            await asyncio.sleep(delay)
        return last_response  # type: ignore[return-value]

    def _json_or_error(self, response: httpx.Response, message: str) -> Any:
        if response.status_code >= 400:
            detail = response.text.strip()[:300]
            raise MiroError(f"{message} with HTTP {response.status_code}: {detail}")
        return response.json()

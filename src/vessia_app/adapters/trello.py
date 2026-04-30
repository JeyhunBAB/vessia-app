from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from vessia_app.config import Settings


class TrelloError(RuntimeError):
    """Raised when Trello is not configured or returns an error."""


@dataclass
class TrelloClient:
    settings: Settings
    base_url: str = "https://api.trello.com/1"

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.trello_api_key
            and self.settings.trello_api_token
            and self.settings.trello_board_id
        )

    async def board_state(self) -> dict[str, Any]:
        self._require_config()
        params = {
            **self._auth_params(),
            "fields": "name,url,closed",
            "lists": "open",
            "list_fields": "name",
            "labels": "all",
            "label_fields": "name,color",
        }
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(
                f"{self.base_url}/boards/{self.settings.trello_board_id}",
                params=params,
            )
        return self._json_or_error(response, "Trello board lookup failed")

    async def cards(self, *, list_name: str | None = None) -> list[dict[str, Any]]:
        board = await self.board_state()
        target = self._find_list(board, list_name or self.settings.trello_default_list)
        params = {
            **self._auth_params(),
            "fields": "name,desc,url,dateLastActivity,closed",
        }
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.get(
                f"{self.base_url}/lists/{target['id']}/cards",
                params=params,
            )
        payload = self._json_or_error(response, "Trello cards lookup failed")
        return list(payload)

    async def create_card(
        self,
        *,
        name: str,
        description: str = "",
        list_name: str | None = None,
        label_names: list[str] | None = None,
    ) -> dict[str, Any]:
        board = await self.board_state()
        target_list = self._find_list(board, list_name or self.settings.trello_default_list)
        label_ids = self._find_label_ids(board, label_names or [])

        params: dict[str, Any] = {
            **self._auth_params(),
            "idList": target_list["id"],
            "name": name,
            "desc": description,
        }
        if label_ids:
            params["idLabels"] = ",".join(label_ids)

        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            response = await client.post(f"{self.base_url}/cards", params=params)
        return self._json_or_error(response, "Trello card creation failed")

    def _auth_params(self) -> dict[str, str]:
        return {
            "key": self.settings.trello_api_key,
            "token": self.settings.trello_api_token,
        }

    def _require_config(self) -> None:
        if not self.is_configured:
            raise TrelloError(
                "Trello is not configured. Set TRELLO_API_KEY, TRELLO_API_TOKEN, and TRELLO_BOARD_ID."
            )

    def _find_list(self, board: dict[str, Any], name: str) -> dict[str, Any]:
        for item in board.get("lists", []):
            if str(item.get("name", "")).strip().lower() == name.strip().lower():
                return item
        available = ", ".join(str(item.get("name", "")) for item in board.get("lists", []))
        raise TrelloError(f"Trello list '{name}' was not found. Available lists: {available or 'none'}")

    def _find_label_ids(self, board: dict[str, Any], label_names: list[str]) -> list[str]:
        if not label_names:
            return []
        labels = {
            str(item.get("name", "")).strip().lower(): str(item.get("id"))
            for item in board.get("labels", [])
            if item.get("name") and item.get("id")
        }
        missing = [name for name in label_names if name.strip().lower() not in labels]
        if missing:
            raise TrelloError(f"Trello label(s) not found: {', '.join(missing)}")
        return [labels[name.strip().lower()] for name in label_names]

    def _json_or_error(self, response: httpx.Response, message: str) -> Any:
        if response.status_code >= 400:
            detail = response.text.strip()[:300]
            raise TrelloError(f"{message} with HTTP {response.status_code}: {detail}")
        return response.json()

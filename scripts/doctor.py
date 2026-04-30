#!/usr/bin/env python
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vessia_app.adapters.miro import MiroClient  # noqa: E402
from vessia_app.adapters.trello import TrelloClient  # noqa: E402
from vessia_app.config import get_settings  # noqa: E402


def mark(ok: bool, label: str, detail: str = "") -> bool:
    prefix = "ok" if ok else "warn"
    suffix = f" - {detail}" if detail else ""
    print(f"[{prefix}] {label}{suffix}")
    return ok


def check_command(label: str, command: str) -> bool:
    path = shutil.which(command)
    return mark(bool(path), label, path or f"{command} not found on PATH")


def check_model_file(label: str, configured_path: str) -> bool:
    if not configured_path:
        return mark(False, label, "not configured")
    expanded = Path(configured_path).expanduser()
    if not expanded.exists():
        return mark(False, label, f"file not found: {expanded}")
    return mark(True, label, str(expanded))


def check_ollama(strict_model: bool) -> bool:
    settings = get_settings()
    try:
        response = httpx.get(f"{settings.ollama_api_base}/api/tags", timeout=5.0)
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - diagnostic output
        return mark(False, "Ollama API", str(exc))

    models = [item.get("name") or item.get("model") for item in response.json().get("models", [])]
    has_model = settings.ollama_model in models
    detail = f"{settings.ollama_model}; installed: {', '.join(models) or 'none'}"
    return mark(has_model if strict_model else bool(models), "Ollama model", detail)


def check_trello() -> bool:
    settings = get_settings()
    client = TrelloClient(settings)
    if not client.is_configured:
        return mark(False, "Trello", "not configured")
    try:
        response = httpx.get(
            f"{client.base_url}/boards/{settings.trello_board_id}",
            params={
                "key": settings.trello_api_key,
                "token": settings.trello_api_token,
                "fields": "name,url,closed",
                "lists": "open",
                "list_fields": "name",
                "labels": "all",
                "label_fields": "name,color",
            },
            timeout=20.0,
            follow_redirects=True,
        )
        response.raise_for_status()
        payload = response.json()
        lists = payload.get("lists", [])
        return mark(True, "Trello", f"{payload.get('name')} with {len(lists)} list(s)")
    except Exception as exc:  # noqa: BLE001 - diagnostic output
        return mark(False, "Trello", str(exc))


def check_miro() -> bool:
    settings = get_settings()
    client = MiroClient(settings)
    if not client.is_configured:
        return mark(False, "Miro", "not configured")
    try:
        response = httpx.get(
            f"{client.base_url}/boards/{settings.miro_board_id}",
            headers={
                "Authorization": f"Bearer {settings.miro_access_token}",
                "Accept": "application/json",
            },
            timeout=20.0,
            follow_redirects=True,
        )
        response.raise_for_status()
        payload = response.json()
        return mark(True, "Miro", payload.get("name", "board reachable"))
    except Exception as exc:  # noqa: BLE001 - diagnostic output
        return mark(False, "Miro", str(exc))


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Vessia local services")
    parser.add_argument("--strict", action="store_true", help="Return non-zero when a check fails")
    args = parser.parse_args()
    settings = get_settings()

    results = [
        check_command("ffmpeg", settings.ffmpeg_binary),
        check_command("whisper.cpp", settings.whisper_cpp_binary),
        check_model_file("Whisper model file", settings.whisper_model_path),
        check_command("Piper", settings.piper_binary),
        check_model_file("Piper voice file (default)", settings.piper_voice_path),
        *[
            check_model_file(f"Piper voice file ({lang})", path)
            for lang, path in sorted(settings.piper_voice_overrides().items())
        ],
        check_ollama(strict_model=True),
        check_trello(),
        check_miro(),
    ]
    if args.strict and not all(results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

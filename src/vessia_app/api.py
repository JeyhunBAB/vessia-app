from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from vessia_app.adapters.browser_tabs import ChromeTabsClient
from vessia_app.adapters.miro import MiroClient
from vessia_app.adapters.ollama import OllamaClient
from vessia_app.adapters.stt import ToolUnavailable, WhisperCppTranscriber
from vessia_app.adapters.trello import TrelloClient
from vessia_app.adapters.tts import PiperSynthesizer, VoiceTuning
from vessia_app.adapters.web_search import WebSearchClient
from vessia_app.config import Settings, get_settings
from vessia_app.core.assistant import LANGUAGE_NAMES, VessiaAssistant, sanitize_spoken_text
from vessia_app.core.voice_pipeline import VoicePipeline


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    language: str | None = None
    french_tutor_mode: bool | None = None
    voice_variant: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)
    voice_speed: float | None = None
    voice_expressiveness: float | None = None
    voice_intonation: float | None = None
    voice_pause: float | None = None


class ChatResponse(BaseModel):
    reply: str
    audio_url: str | None = None
    actions: list[dict] = Field(default_factory=list)


class VoiceResponse(ChatResponse):
    transcript: str
    audio_url: str


class TrelloCardRequest(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""
    list_name: str | None = None
    label_names: list[str] = Field(default_factory=list)


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1)
    target_language: str = "en"


class TranslateResponse(BaseModel):
    translation: str


class MiroStickyRequest(BaseModel):
    content: str = Field(min_length=1)
    x: float = 0
    y: float = 0
    fill_color: str = "light_yellow"


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="Vessia",
        description="Local multilingual voice-avatar assistant",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    ollama = OllamaClient(settings)
    trello = TrelloClient(settings)
    miro = MiroClient(settings)
    web_search = WebSearchClient(settings)
    chrome_tabs = ChromeTabsClient(settings)
    assistant = VessiaAssistant(settings, ollama, trello, miro, web_search, chrome_tabs)
    pipeline = VoicePipeline(
        transcriber=WhisperCppTranscriber(settings),
        assistant=assistant,
        synthesizer=PiperSynthesizer(settings),
    )

    app.state.settings = settings
    app.state.ollama = ollama
    app.state.trello = trello
    app.state.miro = miro
    app.state.chrome_tabs = chrome_tabs
    app.state.assistant = assistant
    app.state.pipeline = pipeline

    @app.get("/api/health")
    async def health() -> dict:
        ollama_ok = False
        ollama_models: list[str] = []
        try:
            tags = await ollama.tags()
            ollama_models = [str(item.get("name") or item.get("model")) for item in tags]
            ollama_ok = settings.ollama_model in ollama_models
        except Exception:
            ollama_ok = False

        return {
            "app": "ok",
            "ollama": {
                "api_base": settings.ollama_api_base,
                "model": settings.ollama_model,
                "reachable": bool(ollama_models),
                "model_available": ollama_ok,
                "models": ollama_models,
            },
            "tools": {
                "ffmpeg": bool(shutil.which(settings.ffmpeg_binary)),
                "whisper_cpp": bool(shutil.which(settings.whisper_cpp_binary)),
                "whisper_model_configured": bool(settings.whisper_model_path),
                "piper": bool(shutil.which(settings.piper_binary)),
                "piper_voice_configured": bool(
                    settings.piper_voice_path
                    or any(option["available"] for option in settings.piper_voice_options("en"))
                ),
                "chrome_tabs": chrome_tabs.is_supported,
                "web_search": settings.web_search_enabled,
            },
            "voice": _voice_defaults(settings),
            "voice_options": {
                "en": settings.piper_voice_options("en"),
            },
            "connectors": {
                "trello_configured": trello.is_configured,
                "miro_configured": miro.is_configured,
            },
        }

    @app.get("/api/browser/tabs")
    async def browser_tabs(limit: int = 10) -> list[dict]:
        try:
            tabs = await chrome_tabs.tabs(limit=max(1, min(limit, 20)))
            return [
                {
                    "window_index": tab.window_index,
                    "tab_index": tab.tab_index,
                    "active": tab.active,
                    "title": tab.title,
                    "url": tab.url,
                }
                for tab in tabs
            ]
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/browser/page")
    async def browser_page(query: str | None = None) -> dict:
        try:
            snapshot = await chrome_tabs.page_snapshot(query=query.strip() or None if query else None)
            return {
                "window_index": snapshot.window_index,
                "tab_index": snapshot.tab_index,
                "title": snapshot.title,
                "url": snapshot.url,
                "kind": snapshot.kind,
                "chat_title": snapshot.chat_title,
                "message_count": snapshot.message_count,
                "text": snapshot.text,
            }
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        try:
            turn = await assistant.respond(
                request.message,
                language=request.language,
                french_tutor_mode=request.french_tutor_mode,
                history=[item.model_dump() for item in request.history],
            )
            speech = await pipeline.synthesizer.synthesize(
                turn.reply,
                language=request.language,
                voice_variant=request.voice_variant,
                tuning=_voice_tuning_from_controls(
                    speed=request.voice_speed,
                    expressiveness=request.voice_expressiveness,
                    intonation=request.voice_intonation,
                    pause=request.voice_pause,
                ),
            )
            return ChatResponse(
                reply=turn.reply,
                audio_url=f"/api/audio/{speech.audio_path.name}",
                actions=turn.actions,
            )
        except ToolUnavailable as exc:
            raise HTTPException(status_code=424, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/voice", response_model=VoiceResponse)
    async def voice(
        audio: UploadFile = File(...),
        language: str = Form(default=settings.default_language),
        french_tutor_mode: bool | None = Form(default=None),
        voice_variant: str | None = Form(default=None),
        history_json: str = Form(default="[]"),
        voice_speed: float | None = Form(default=None),
        voice_expressiveness: float | None = Form(default=None),
        voice_intonation: float | None = Form(default=None),
        voice_pause: float | None = Form(default=None),
    ) -> VoiceResponse:
        upload_path = await _save_upload(settings.upload_dir, audio)
        history = _parse_history(history_json)
        voice_tuning = _voice_tuning_from_controls(
            speed=voice_speed,
            expressiveness=voice_expressiveness,
            intonation=voice_intonation,
            pause=voice_pause,
        )
        try:
            turn = await pipeline.run(
                upload_path,
                language=language,
                french_tutor_mode=french_tutor_mode,
                voice_variant=voice_variant,
                history=history,
                voice_tuning=voice_tuning,
            )
        except ToolUnavailable as exc:
            raise HTTPException(status_code=424, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return VoiceResponse(
            transcript=turn.transcript,
            reply=turn.reply,
            actions=turn.actions,
            audio_url=f"/api/audio/{turn.audio_path.name}",
        )

    @app.get("/api/audio/{filename}")
    async def audio(filename: str) -> FileResponse:
        safe_name = Path(filename).name
        audio_path = settings.speech_dir / safe_name
        if not audio_path.exists():
            raise HTTPException(status_code=404, detail="Audio file not found")
        return FileResponse(audio_path, media_type="audio/wav")

    @app.post("/api/translate", response_model=TranslateResponse)
    async def translate(request: TranslateRequest) -> TranslateResponse:
        target_name = LANGUAGE_NAMES.get(request.target_language, request.target_language)
        messages = [
            {
                "role": "system",
                "content": (
                    f"Translate the user's message into {target_name}. "
                    "Reply with only the translation. No quotes, no preface, no explanation."
                ),
            },
            {"role": "user", "content": request.text},
        ]
        try:
            translation = await ollama.chat(messages, max_tokens=settings.speech_reply_max_chars)
            return TranslateResponse(translation=sanitize_spoken_text(translation, request.target_language))
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/trello/board")
    async def trello_board() -> dict:
        try:
            return await trello.board_state()
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/trello/cards")
    async def trello_cards(list_name: str | None = None) -> list[dict]:
        try:
            return await trello.cards(list_name=list_name)
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/trello/cards")
    async def trello_create_card(request: TrelloCardRequest) -> dict:
        try:
            return await trello.create_card(
                name=request.name,
                description=request.description,
                list_name=request.list_name,
                label_names=request.label_names,
            )
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/miro/board")
    async def miro_board() -> dict:
        try:
            return await miro.board()
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/miro/items")
    async def miro_items(limit: int = 20) -> list[dict]:
        try:
            return await miro.items(limit=limit)
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/miro/sticky-notes")
    async def miro_create_sticky_note(request: MiroStickyRequest) -> dict:
        try:
            return await miro.create_sticky_note(
                content=request.content,
                x=request.x,
                y=request.y,
                fill_color=request.fill_color,
            )
        except Exception as exc:  # noqa: BLE001 - converted to API error
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


async def _save_upload(upload_dir: Path, upload: UploadFile) -> Path:
    suffix = Path(upload.filename or "audio.webm").suffix or ".webm"
    target = upload_dir / f"{uuid.uuid4().hex}{suffix}"
    with target.open("wb") as handle:
        while chunk := await upload.read(1024 * 1024):
            handle.write(chunk)
    return target


def _parse_history(raw: str) -> list[dict[str, str]]:
    try:
        payload = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, list):
        return []
    history: list[dict[str, str]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            history.append({"role": role, "content": content})
    return history


def _voice_defaults(settings: Settings) -> dict[str, float]:
    length_scale = settings.piper_length_scale if settings.piper_length_scale > 0 else 1.0
    noise_scale = settings.piper_noise_scale if settings.piper_noise_scale > 0 else 0.667
    noise_w_scale = settings.piper_noise_w_scale if settings.piper_noise_w_scale > 0 else 0.8
    sentence_silence = (
        settings.piper_sentence_silence if settings.piper_sentence_silence > 0 else 0.2
    )
    return {
        "speed": round(1 / length_scale, 2),
        "expressiveness": round(noise_scale, 3),
        "intonation": round(noise_w_scale, 3),
        "pause": round(sentence_silence, 2),
    }


def _voice_tuning_from_controls(
    *,
    speed: float | None = None,
    expressiveness: float | None = None,
    intonation: float | None = None,
    pause: float | None = None,
) -> VoiceTuning:
    return VoiceTuning.from_controls(
        speed=speed,
        expressiveness=expressiveness,
        intonation=intonation,
        pause=pause,
    )


app = build_app()


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "vessia_app.api:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )

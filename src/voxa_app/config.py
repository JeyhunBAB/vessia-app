from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _float_env(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def _csv_env(name: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        return default
    values = tuple(part.strip() for part in raw.split(",") if part.strip())
    return values or default


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
AUDIO_DIR = DATA_DIR / "audio"
UPLOAD_DIR = AUDIO_DIR / "uploads"
SPEECH_DIR = AUDIO_DIR / "speech"


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    data_dir: Path = DATA_DIR
    audio_dir: Path = AUDIO_DIR
    upload_dir: Path = UPLOAD_DIR
    speech_dir: Path = SPEECH_DIR

    host: str = field(default_factory=lambda: os.getenv("VOXA_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int_env("VOXA_PORT", 8000))
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: _csv_env(
            "VOXA_ALLOWED_ORIGINS",
            (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:4173",
                "http://127.0.0.1:4173",
            ),
        )
    )
    default_language: str = field(default_factory=lambda: os.getenv("VOXA_DEFAULT_LANGUAGE", "fr"))
    speech_reply_max_chars: int = field(
        default_factory=lambda: _int_env("VOXA_SPEECH_REPLY_MAX_CHARS", 800)
    )

    ollama_api_base: str = field(
        default_factory=lambda: os.getenv("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/")
    )
    ollama_model: str = field(
        default_factory=lambda: os.getenv("OLLAMA_MODEL", os.getenv("VOXA_OLLAMA_MODEL", "qwen3:8b"))
    )
    ollama_timeout_seconds: float = field(
        default_factory=lambda: _float_env("OLLAMA_TIMEOUT_SECONDS", 90)
    )
    ollama_temperature: float = field(default_factory=lambda: _float_env("OLLAMA_TEMPERATURE", 0.2))

    whisper_cpp_binary: str = field(default_factory=lambda: os.getenv("WHISPER_CPP_BINARY", "whisper-cli"))
    whisper_model_path: str = field(default_factory=lambda: os.getenv("WHISPER_MODEL_PATH", ""))
    whisper_extra_args: tuple[str, ...] = field(default_factory=lambda: _csv_env("WHISPER_EXTRA_ARGS"))
    ffmpeg_binary: str = field(default_factory=lambda: os.getenv("FFMPEG_BINARY", "ffmpeg"))

    piper_binary: str = field(default_factory=lambda: os.getenv("PIPER_BINARY", "piper"))
    piper_voice_path: str = field(default_factory=lambda: os.getenv("PIPER_VOICE_PATH", ""))
    piper_config_path: str = field(default_factory=lambda: os.getenv("PIPER_CONFIG_PATH", ""))
    piper_extra_args: tuple[str, ...] = field(default_factory=lambda: _csv_env("PIPER_EXTRA_ARGS"))

    trello_api_key: str = field(default_factory=lambda: os.getenv("TRELLO_API_KEY", ""))
    trello_api_token: str = field(default_factory=lambda: os.getenv("TRELLO_API_TOKEN", ""))
    trello_board_id: str = field(default_factory=lambda: os.getenv("TRELLO_BOARD_ID", ""))
    trello_default_list: str = field(default_factory=lambda: os.getenv("TRELLO_DEFAULT_LIST", "Inbox"))

    miro_access_token: str = field(default_factory=lambda: os.getenv("MIRO_ACCESS_TOKEN", ""))
    miro_board_id: str = field(default_factory=lambda: os.getenv("MIRO_BOARD_ID", ""))

    debug: bool = field(default_factory=lambda: _bool_env("VOXA_DEBUG", False))

    def ensure_dirs(self) -> None:
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.speech_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _raw_env(name: str, *fallback_names: str) -> str | None:
    for key in (name, *fallback_names):
        raw = os.getenv(key)
        if raw is not None:
            return raw
    return None


def _env(name: str, default: str = "", *fallback_names: str) -> str:
    raw = _raw_env(name, *fallback_names)
    return default if raw is None else raw


def _bool_env(name: str, default: bool = False, *fallback_names: str) -> bool:
    raw = _raw_env(name, *fallback_names)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, *fallback_names: str) -> int:
    raw = _raw_env(name, *fallback_names)
    return int(raw if raw is not None else str(default))


def _float_env(name: str, default: float, *fallback_names: str) -> float:
    raw = _raw_env(name, *fallback_names)
    return float(raw if raw is not None else str(default))


def _csv_env(name: str, default: tuple[str, ...] = (), *fallback_names: str) -> tuple[str, ...]:
    raw = _raw_env(name, *fallback_names)
    if raw is None:
        return default
    values = tuple(part.strip() for part in raw.split(",") if part.strip())
    return values or default


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
AUDIO_DIR = DATA_DIR / "audio"
UPLOAD_DIR = AUDIO_DIR / "uploads"
SPEECH_DIR = AUDIO_DIR / "speech"
ENGLISH_VOICE_OPTIONS = (
    ("alan", "Alan", "Current male voice"),
    ("jenny", "Jenny", "Soft female British voice"),
    ("amy", "Amy", "Warm female American voice"),
)


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    data_dir: Path = DATA_DIR
    audio_dir: Path = AUDIO_DIR
    upload_dir: Path = UPLOAD_DIR
    speech_dir: Path = SPEECH_DIR

    host: str = field(default_factory=lambda: _env("VESSIA_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int_env("VESSIA_PORT", 8000))
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: _csv_env(
            "VESSIA_ALLOWED_ORIGINS",
            (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:4173",
                "http://127.0.0.1:4173",
            ),
        )
    )
    default_language: str = field(
        default_factory=lambda: _env("VESSIA_DEFAULT_LANGUAGE", "fr")
    )
    speech_reply_max_chars: int = field(
        default_factory=lambda: _int_env(
            "VESSIA_SPEECH_REPLY_MAX_CHARS",
            800,
        )
    )

    ollama_api_base: str = field(
        default_factory=lambda: os.getenv("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/")
    )
    ollama_model: str = field(
        default_factory=lambda: _env("OLLAMA_MODEL", "qwen3:8b", "VESSIA_OLLAMA_MODEL")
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
    piper_length_scale: float = field(default_factory=lambda: _float_env("PIPER_LENGTH_SCALE", 0.0))
    piper_noise_scale: float = field(default_factory=lambda: _float_env("PIPER_NOISE_SCALE", 0.0))
    piper_noise_w_scale: float = field(default_factory=lambda: _float_env("PIPER_NOISE_W_SCALE", 0.0))
    piper_sentence_silence: float = field(default_factory=lambda: _float_env("PIPER_SENTENCE_SILENCE", 0.0))

    web_search_enabled: bool = field(
        default_factory=lambda: _bool_env("VESSIA_WEB_SEARCH_ENABLED", True, "WEB_SEARCH_ENABLED")
    )
    web_search_base_url: str = field(
        default_factory=lambda: _env(
            "VESSIA_WEB_SEARCH_BASE_URL",
            "https://html.duckduckgo.com/html/",
            "WEB_SEARCH_BASE_URL",
        ).strip()
    )
    web_search_timeout_seconds: float = field(
        default_factory=lambda: _float_env(
            "VESSIA_WEB_SEARCH_TIMEOUT_SECONDS",
            10.0,
            "WEB_SEARCH_TIMEOUT_SECONDS",
        )
    )
    web_search_max_results: int = field(
        default_factory=lambda: _int_env(
            "VESSIA_WEB_SEARCH_MAX_RESULTS",
            3,
            "WEB_SEARCH_MAX_RESULTS",
        )
    )

    def piper_voice_for(self, language: str | None, variant: str | None = None) -> str:
        code = (language or self.default_language).strip().lower()
        if code:
            normalized_variant = _normalize_voice_variant(variant)
            if normalized_variant:
                override = self._piper_voice_variant_path(code, normalized_variant)
                if override:
                    return override
                return ""
            override = os.getenv(f"PIPER_VOICE_PATH_{code.upper()}", "").strip()
            if override:
                return override
        return self.piper_voice_path

    def piper_voice_options(self, language: str | None) -> list[dict[str, str | bool]]:
        code = (language or self.default_language).strip().lower()
        if code != "en":
            return []

        options: list[dict[str, str | bool]] = []
        for option_id, label, description in ENGLISH_VOICE_OPTIONS:
            path = self._piper_voice_variant_path(code, option_id)
            options.append(
                {
                    "id": option_id,
                    "label": label,
                    "description": description,
                    "available": bool(path and Path(path).expanduser().exists()),
                }
            )
        return options

    def piper_voice_overrides(self) -> dict[str, str]:
        overrides: dict[str, str] = {}
        for key, value in os.environ.items():
            if key.startswith("PIPER_VOICE_PATH_") and value.strip():
                overrides[key[len("PIPER_VOICE_PATH_"):].lower()] = value.strip()
        return overrides

    def _piper_voice_variant_path(self, language_code: str, variant: str) -> str:
        env_names = [f"PIPER_VOICE_PATH_{language_code.upper()}_{variant.upper()}"]
        if language_code == "en" and variant == "alan":
            env_names.append("PIPER_VOICE_PATH_EN")
        for env_name in env_names:
            override = os.getenv(env_name, "").strip()
            if override:
                return override
        return ""

    trello_api_key: str = field(default_factory=lambda: os.getenv("TRELLO_API_KEY", ""))
    trello_api_token: str = field(default_factory=lambda: os.getenv("TRELLO_API_TOKEN", ""))
    trello_board_id: str = field(default_factory=lambda: os.getenv("TRELLO_BOARD_ID", ""))
    trello_default_list: str = field(default_factory=lambda: os.getenv("TRELLO_DEFAULT_LIST", "Inbox"))

    miro_access_token: str = field(default_factory=lambda: os.getenv("MIRO_ACCESS_TOKEN", ""))
    miro_board_id: str = field(default_factory=lambda: os.getenv("MIRO_BOARD_ID", ""))

    debug: bool = field(default_factory=lambda: _bool_env("VESSIA_DEBUG", False))

    def ensure_dirs(self) -> None:
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.speech_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings


def _normalize_voice_variant(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().lower().replace("-", "_").replace(" ", "_")

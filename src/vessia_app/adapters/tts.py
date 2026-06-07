from __future__ import annotations

import asyncio
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from vessia_app.config import Settings
from vessia_app.adapters.stt import ToolUnavailable


MIN_SPEED = 0.85
MAX_SPEED = 1.15
MIN_EXPRESSIVENESS = 0.35
MAX_EXPRESSIVENESS = 0.95
MIN_INTONATION = 0.35
MAX_INTONATION = 1.0
MIN_PAUSE = 0.0
MAX_PAUSE = 0.8


@dataclass(frozen=True)
class SpeechResult:
    audio_path: Path
    media_type: str = "audio/wav"


@dataclass(frozen=True)
class VoiceTuning:
    length_scale: float | None = None
    noise_scale: float | None = None
    noise_w_scale: float | None = None
    sentence_silence: float | None = None

    @classmethod
    def from_controls(
        cls,
        *,
        speed: float | None = None,
        expressiveness: float | None = None,
        intonation: float | None = None,
        pause: float | None = None,
    ) -> "VoiceTuning":
        return cls(
            length_scale=(1 / _clamp(speed, MIN_SPEED, MAX_SPEED)) if speed is not None else None,
            noise_scale=(
                _clamp(expressiveness, MIN_EXPRESSIVENESS, MAX_EXPRESSIVENESS)
                if expressiveness is not None
                else None
            ),
            noise_w_scale=(
                _clamp(intonation, MIN_INTONATION, MAX_INTONATION)
                if intonation is not None
                else None
            ),
            sentence_silence=_clamp(pause, MIN_PAUSE, MAX_PAUSE) if pause is not None else None,
        )


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


@dataclass
class PiperSynthesizer:
    settings: Settings

    async def synthesize(
        self,
        text: str,
        *,
        language: str | None = None,
        voice_variant: str | None = None,
        tuning: VoiceTuning | None = None,
    ) -> SpeechResult:
        voice_path = self._resolve_voice(language, voice_variant)
        output_path = self.settings.speech_dir / f"{uuid.uuid4().hex}.wav"
        tuning = tuning or VoiceTuning()

        cmd = [
            self.settings.piper_binary,
            "--model",
            voice_path,
            "--output_file",
            str(output_path),
            *self.settings.piper_extra_args,
        ]
        if self.settings.piper_config_path:
            cmd.extend(["--config", self.settings.piper_config_path])
        self._append_optional_float(
            cmd,
            "--length-scale",
            tuning.length_scale,
            self.settings.piper_length_scale,
            allow_zero=False,
        )
        self._append_optional_float(
            cmd,
            "--noise-scale",
            tuning.noise_scale,
            self.settings.piper_noise_scale,
            allow_zero=False,
        )
        self._append_optional_float(
            cmd,
            "--noise-w",
            tuning.noise_w_scale,
            self.settings.piper_noise_w_scale,
            allow_zero=False,
        )
        self._append_optional_float(
            cmd,
            "--sentence-silence",
            tuning.sentence_silence,
            self.settings.piper_sentence_silence,
            allow_zero=True,
        )

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate(text.encode("utf-8"))
        if proc.returncode != 0:
            detail = (stderr or stdout).decode("utf-8", errors="replace").strip()
            raise ToolUnavailable(f"Piper synthesis failed: {detail[:500]}")
        if not output_path.exists() or output_path.stat().st_size == 0:
            raise ToolUnavailable("Piper did not produce an audio file")
        return SpeechResult(audio_path=output_path)

    def _append_optional_float(
        self,
        cmd: list[str],
        flag: str,
        override: float | None,
        configured: float,
        *,
        allow_zero: bool,
    ) -> None:
        value = override if override is not None else configured
        if value > 0 or (allow_zero and override is not None and value >= 0):
            cmd.extend([flag, str(value)])

    def _resolve_voice(self, language: str | None, voice_variant: str | None = None) -> str:
        if not shutil.which(self.settings.piper_binary):
            raise ToolUnavailable(f"Missing Piper binary: {self.settings.piper_binary}")
        voice_path = self.settings.piper_voice_for(language, voice_variant)
        if not voice_path:
            variant_detail = f" and variant '{voice_variant}'" if voice_variant else ""
            raise ToolUnavailable(
                f"No Piper voice configured for language '{language}'{variant_detail} "
                "(set PIPER_VOICE_PATH, PIPER_VOICE_PATH_<LANG>, or PIPER_VOICE_PATH_<LANG>_<VARIANT>)"
            )
        if not Path(voice_path).expanduser().exists():
            raise ToolUnavailable(f"Piper voice not found: {voice_path}")
        return voice_path

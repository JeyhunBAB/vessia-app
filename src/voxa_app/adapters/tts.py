from __future__ import annotations

import asyncio
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from voxa_app.config import Settings
from voxa_app.adapters.stt import ToolUnavailable


@dataclass(frozen=True)
class SpeechResult:
    audio_path: Path
    media_type: str = "audio/wav"


@dataclass
class PiperSynthesizer:
    settings: Settings

    async def synthesize(self, text: str, *, language: str | None = None) -> SpeechResult:
        self._require_tools()
        output_path = self.settings.speech_dir / f"{uuid.uuid4().hex}.wav"

        cmd = [
            self.settings.piper_binary,
            "--model",
            self.settings.piper_voice_path,
            "--output_file",
            str(output_path),
            *self.settings.piper_extra_args,
        ]
        if self.settings.piper_config_path:
            cmd.extend(["--config", self.settings.piper_config_path])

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

    def _require_tools(self) -> None:
        if not shutil.which(self.settings.piper_binary):
            raise ToolUnavailable(f"Missing Piper binary: {self.settings.piper_binary}")
        if not self.settings.piper_voice_path:
            raise ToolUnavailable("PIPER_VOICE_PATH is not configured")
        if not Path(self.settings.piper_voice_path).expanduser().exists():
            raise ToolUnavailable(f"Piper voice not found: {self.settings.piper_voice_path}")

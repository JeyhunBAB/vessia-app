from __future__ import annotations

import asyncio
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from vessia_app.config import Settings


class ToolUnavailable(RuntimeError):
    """Raised when a required local speech tool is missing or not configured."""


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    language: str
    wav_path: Path


@dataclass
class WhisperCppTranscriber:
    settings: Settings

    async def transcribe(self, audio_path: Path, *, language: str | None = None) -> TranscriptionResult:
        self._require_tools()

        language_code = (language or self.settings.default_language or "auto").strip()
        work_id = uuid.uuid4().hex
        wav_path = self.settings.upload_dir / f"{work_id}.wav"
        output_base = self.settings.upload_dir / f"{work_id}_transcript"
        output_txt = output_base.with_suffix(".txt")

        await self._run(
            [
                self.settings.ffmpeg_binary,
                "-y",
                "-i",
                str(audio_path),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ],
            "ffmpeg conversion failed",
        )

        cmd = [
            self.settings.whisper_cpp_binary,
            "-m",
            self.settings.whisper_model_path,
            "-f",
            str(wav_path),
            "-otxt",
            "-of",
            str(output_base),
            "-nt",
            *self.settings.whisper_extra_args,
        ]
        if language_code and language_code != "auto":
            cmd.extend(["-l", language_code])

        await self._run(cmd, "whisper.cpp transcription failed")

        text = output_txt.read_text(encoding="utf-8").strip() if output_txt.exists() else ""
        if not text:
            raise ToolUnavailable("whisper.cpp produced an empty transcript")
        return TranscriptionResult(text=text, language=language_code, wav_path=wav_path)

    def _require_tools(self) -> None:
        if not shutil.which(self.settings.ffmpeg_binary):
            raise ToolUnavailable(f"Missing ffmpeg binary: {self.settings.ffmpeg_binary}")
        if not shutil.which(self.settings.whisper_cpp_binary):
            raise ToolUnavailable(f"Missing whisper.cpp binary: {self.settings.whisper_cpp_binary}")
        if not self.settings.whisper_model_path:
            raise ToolUnavailable("WHISPER_MODEL_PATH is not configured")
        if not Path(self.settings.whisper_model_path).expanduser().exists():
            raise ToolUnavailable(f"Whisper model not found: {self.settings.whisper_model_path}")

    async def _run(self, cmd: list[str], error_message: str) -> None:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            detail = (stderr or stdout).decode("utf-8", errors="replace").strip()
            raise ToolUnavailable(f"{error_message}: {detail[:500]}")

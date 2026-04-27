from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from voxa_app.adapters.stt import WhisperCppTranscriber
from voxa_app.adapters.tts import PiperSynthesizer
from voxa_app.core.assistant import AssistantTurn, VoxaAssistant


@dataclass(frozen=True)
class VoiceTurn:
    transcript: str
    reply: str
    audio_path: Path
    actions: list[dict]


@dataclass
class VoicePipeline:
    transcriber: WhisperCppTranscriber
    assistant: VoxaAssistant
    synthesizer: PiperSynthesizer

    async def run(
        self,
        audio_path: Path,
        *,
        language: str,
        history: list[dict[str, str]] | None = None,
    ) -> VoiceTurn:
        transcription = await self.transcriber.transcribe(audio_path, language=language)
        turn: AssistantTurn = await self.assistant.respond(
            transcription.text,
            language=language,
            history=history,
        )
        speech = await self.synthesizer.synthesize(turn.reply, language=language)
        return VoiceTurn(
            transcript=transcription.text,
            reply=turn.reply,
            audio_path=speech.audio_path,
            actions=turn.actions,
        )

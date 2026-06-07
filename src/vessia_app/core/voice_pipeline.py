from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from vessia_app.adapters.stt import WhisperCppTranscriber
from vessia_app.adapters.tts import PiperSynthesizer, VoiceTuning
from vessia_app.core.assistant import AssistantTurn, VessiaAssistant


@dataclass(frozen=True)
class VoiceTurn:
    transcript: str
    reply: str
    audio_path: Path
    actions: list[dict]


@dataclass
class VoicePipeline:
    transcriber: WhisperCppTranscriber
    assistant: VessiaAssistant
    synthesizer: PiperSynthesizer

    async def run(
        self,
        audio_path: Path,
        *,
        language: str,
        french_tutor_mode: bool | None = None,
        voice_variant: str | None = None,
        history: list[dict[str, str]] | None = None,
        voice_tuning: VoiceTuning | None = None,
    ) -> VoiceTurn:
        transcription = await self.transcriber.transcribe(audio_path, language=language)
        turn: AssistantTurn = await self.assistant.respond(
            transcription.text,
            language=language,
            french_tutor_mode=french_tutor_mode,
            history=history,
        )
        speech = await self.synthesizer.synthesize(
            turn.reply,
            language=language,
            voice_variant=voice_variant,
            tuning=voice_tuning,
        )
        return VoiceTurn(
            transcript=transcription.text,
            reply=turn.reply,
            audio_path=speech.audio_path,
            actions=turn.actions,
        )

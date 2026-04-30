import asyncio

import pytest

from vessia_app.adapters.tts import PiperSynthesizer, VoiceTuning
from vessia_app.config import Settings


def test_voice_tuning_maps_speed_to_inverse_length_scale():
    tuning = VoiceTuning.from_controls(speed=1.25)

    assert tuning.length_scale == pytest.approx(1 / 1.15)


def test_voice_tuning_passes_prosody_controls_through():
    tuning = VoiceTuning.from_controls(
        expressiveness=0.75,
        intonation=0.95,
        pause=0.35,
    )

    assert tuning.noise_scale == 0.75
    assert tuning.noise_w_scale == 0.95
    assert tuning.sentence_silence == 0.35


def test_voice_tuning_clamps_extreme_values():
    tuning = VoiceTuning.from_controls(
        speed=10,
        expressiveness=0,
        intonation=4,
        pause=-2,
    )

    assert tuning.length_scale == pytest.approx(1 / 1.15)
    assert tuning.noise_scale == 0.35
    assert tuning.noise_w_scale == 1.0
    assert tuning.sentence_silence == 0.0


def test_voice_tuning_clamps_pause_to_safe_upper_bound():
    tuning = VoiceTuning.from_controls(pause=1.2)

    assert tuning.sentence_silence == 0.8


@pytest.mark.asyncio
async def test_piper_command_uses_noise_w_flag(tmp_path, monkeypatch):
    voice_path = tmp_path / "voice.onnx"
    voice_path.write_bytes(b"model")
    captured: dict[str, tuple[str, ...]] = {}

    class FakeProcess:
        returncode = 0

        async def communicate(self, data: bytes) -> tuple[bytes, bytes]:
            return b"", b""

    async def fake_create_subprocess_exec(*cmd, **kwargs):
        captured["cmd"] = tuple(cmd)
        output_path = tmp_path / "speech.wav"
        if "--output_file" in cmd:
            output_path = tmp_path / cmd[cmd.index("--output_file") + 1].split("/")[-1]
        output_path.write_bytes(b"RIFF")
        return FakeProcess()

    monkeypatch.setattr("vessia_app.adapters.tts.shutil.which", lambda _: "/usr/bin/piper")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_create_subprocess_exec)

    synthesizer = PiperSynthesizer(
        Settings(
            speech_dir=tmp_path,
            piper_voice_path=str(voice_path),
        )
    )
    await synthesizer.synthesize(
        "Hello",
        tuning=VoiceTuning.from_controls(intonation=0.95),
    )

    assert "--noise-w" in captured["cmd"]
    assert "--noise-w-scale" not in captured["cmd"]

from vessia_app.config import Settings, get_settings


def test_settings_reads_environment_when_created(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("VESSIA_DEFAULT_LANGUAGE", "fr")

    settings = Settings()

    assert settings.ollama_model == "qwen3:8b"
    assert settings.default_language == "fr"


def test_settings_reads_vessia_environment(monkeypatch):
    monkeypatch.setenv("VESSIA_DEFAULT_LANGUAGE", "az")
    monkeypatch.setenv("VESSIA_PORT", "8123")

    settings = Settings()

    assert settings.default_language == "az"
    assert settings.port == 8123


def test_settings_creates_audio_directories(tmp_path):
    get_settings.cache_clear()
    settings = Settings(
        data_dir=tmp_path,
        audio_dir=tmp_path / "audio",
        upload_dir=tmp_path / "audio" / "uploads",
        speech_dir=tmp_path / "audio" / "speech",
    )

    settings.ensure_dirs()

    assert settings.upload_dir.exists()
    assert settings.speech_dir.exists()


def test_settings_resolves_english_voice_variants(monkeypatch, tmp_path):
    alan = tmp_path / "en_GB-alan-medium.onnx"
    jenny = tmp_path / "en_GB-jenny_dioco-medium.onnx"
    amy = tmp_path / "en_US-amy-medium.onnx"
    alan.touch()
    jenny.touch()
    amy.touch()

    monkeypatch.setenv("PIPER_VOICE_PATH_EN", str(alan))
    monkeypatch.setenv("PIPER_VOICE_PATH_EN_JENNY", str(jenny))
    monkeypatch.setenv("PIPER_VOICE_PATH_EN_AMY", str(amy))

    settings = Settings()

    assert settings.piper_voice_for("en", "alan") == str(alan)
    assert settings.piper_voice_for("en", "jenny") == str(jenny)
    assert settings.piper_voice_for("en", "amy") == str(amy)
    assert settings.piper_voice_options("en") == [
        {
            "id": "alan",
            "label": "Alan",
            "description": "Current male voice",
            "available": True,
        },
        {
            "id": "jenny",
            "label": "Jenny",
            "description": "Soft female British voice",
            "available": True,
        },
        {
            "id": "amy",
            "label": "Amy",
            "description": "Warm female American voice",
            "available": True,
        },
    ]


def test_settings_resolves_russian_voice_override(monkeypatch, tmp_path):
    voice = tmp_path / "ru_RU-irina-medium.onnx"
    voice.touch()

    monkeypatch.setenv("PIPER_VOICE_PATH_RU", str(voice))

    settings = Settings()

    assert settings.piper_voice_for("ru") == str(voice)

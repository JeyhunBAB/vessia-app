from vessia_app.config import Settings, get_settings


def test_settings_reads_environment_when_created(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("VESSIA_DEFAULT_LANGUAGE", "fr")

    settings = Settings()

    assert settings.ollama_model == "qwen3:8b"
    assert settings.default_language == "fr"


def test_settings_reads_legacy_voxa_environment(monkeypatch):
    monkeypatch.delenv("VESSIA_DEFAULT_LANGUAGE", raising=False)
    monkeypatch.setenv("VOXA_DEFAULT_LANGUAGE", "az")
    monkeypatch.delenv("VESSIA_PORT", raising=False)
    monkeypatch.setenv("VOXA_PORT", "8123")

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

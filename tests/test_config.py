"""Tests for config.load_settings choosing the AI provider."""

import pytest

import config


@pytest.fixture
def env(monkeypatch):
    """Clear the AI settings and stop load_dotenv from reading the real .env file."""
    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    for name in ("AI_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "OLLAMA_MODEL", "OLLAMA_URL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_auto_without_key_uses_local_model(env):
    """Auto mode with no Gemini key switches to Ollama instead of stopping."""
    assert config.load_settings()["provider"] == "ollama"


def test_gemini_mode_without_key_stops(env):
    """Gemini-only mode still stops with a clear message when the key is missing."""
    env.setenv("AI_PROVIDER", "gemini")
    with pytest.raises(SystemExit, match="GEMINI_API_KEY"):
        config.load_settings()


def test_unknown_provider_stops(env):
    """A typo in AI_PROVIDER stops with a message listing the valid choices."""
    env.setenv("AI_PROVIDER", "chatgpt")
    with pytest.raises(SystemExit, match="auto, gemini, ollama"):
        config.load_settings()

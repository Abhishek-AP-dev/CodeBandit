"""Tests for ai_client.call_model's retry and error handling, using a fake Gemini client (no network)."""

from types import SimpleNamespace

import pytest
from google.genai import errors

import ai_client


class FakeModels:
    """Stands in for client.models: returns or raises the queued results one by one."""

    def __init__(self, results):
        """Store the results to hand back, in order."""
        self.results = list(results)
        self.calls = 0

    def generate_content(self, **kwargs):
        """Return the next queued reply, or raise it if it is an exception."""
        self.calls += 1
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(text=result)


SETTINGS = {"api_key": "fake", "model": "test-gemini", "ollama_model": "test-local", "ollama_url": "http://x"}


@pytest.fixture
def fake(monkeypatch):
    """Swap in a fake Gemini client (Gemini-only mode) and skip the real backoff sleep."""
    def install(*results, provider="gemini"):
        """Install a fake client that will give back these results."""
        models = FakeModels(results)
        monkeypatch.setattr(ai_client, "_get_settings", lambda: {**SETTINGS, "provider": provider})
        monkeypatch.setattr(ai_client, "_get_gemini_client", lambda: SimpleNamespace(models=models))
        monkeypatch.setattr(ai_client.time, "sleep", lambda seconds: None)
        return models
    return install


@pytest.fixture
def fake_ollama(monkeypatch):
    """Replace the local-model call with one that returns a fixed reply or raises AIError."""
    def install(reply):
        """Make _call_ollama return this reply, or raise it if it is an AIError."""
        def fake_call(*args):
            """Stand in for _call_ollama."""
            if isinstance(reply, Exception):
                raise reply
            return reply
        monkeypatch.setattr(ai_client, "_call_ollama", fake_call)
    return install


def api_error(code):
    """Build a Gemini APIError with the given HTTP status code."""
    return errors.APIError(code, {"error": {"code": code, "message": "x", "status": "x"}})


def test_returns_text_on_success(fake):
    """A normal reply comes back unchanged."""
    fake("hello")
    assert ai_client.call_model("sys", "hi") == "hello"


def test_retries_once_on_busy_then_succeeds(fake):
    """A 503 is retried once, and the second answer is returned."""
    models = fake(api_error(503), "ok")
    assert ai_client.call_model("sys", "hi") == "ok"
    assert models.calls == 2


def test_gives_up_after_one_retry_with_friendly_message(fake):
    """Two 503s in a row raise AIError with a plain-English message."""
    models = fake(api_error(503), api_error(503))
    with pytest.raises(ai_client.AIError, match="busy"):
        ai_client.call_model("sys", "hi")
    assert models.calls == 2


def test_rate_limit_message(fake):
    """A 429 twice says the free-tier limit was hit."""
    fake(api_error(429), api_error(429))
    with pytest.raises(ai_client.AIError, match="Too many requests"):
        ai_client.call_model("sys", "hi")


def test_bad_key_is_not_retried(fake):
    """A 403 fails straight away, because retrying won't fix a bad key."""
    models = fake(api_error(403))
    with pytest.raises(ai_client.AIError, match="API key"):
        ai_client.call_model("sys", "hi")
    assert models.calls == 1


def test_timeout_is_retried_then_reported(fake):
    """Two timeouts raise AIError saying Gemini didn't answer in time."""
    fake(ai_client.httpx.ReadTimeout("slow"), ai_client.httpx.ReadTimeout("slow"))
    with pytest.raises(ai_client.AIError, match="didn't answer"):
        ai_client.call_model("sys", "hi")


def test_empty_reply_is_an_error(fake):
    """An empty reply counts as a failure, not a result."""
    fake("   ")
    with pytest.raises(ai_client.AIError, match="empty"):
        ai_client.call_model("sys", "hi")


def test_auto_mode_falls_back_to_local_model_when_gemini_is_busy(fake, fake_ollama):
    """In auto mode, two 503s from Gemini switch to the local model and record why."""
    fake(api_error(503), api_error(503), provider="auto")
    fake_ollama("local answer")
    assert ai_client.call_model("sys", "hi") == "local answer"
    assert ai_client.last_call_info["fell_back"] is True
    assert "test-local" in ai_client.last_call_info["model"]


def test_auto_mode_does_not_hide_a_bad_key(fake, fake_ollama):
    """A rejected key is a setup mistake, so auto mode reports it instead of falling back."""
    fake(api_error(403), provider="auto")
    fake_ollama("should not be used")
    with pytest.raises(ai_client.AIError, match="API key"):
        ai_client.call_model("sys", "hi")


def test_auto_mode_reports_both_failures(fake, fake_ollama):
    """If Gemini is busy and the local model fails too, the message mentions both."""
    fake(api_error(503), api_error(503), provider="auto")
    fake_ollama(ai_client.AIError("Start the Ollama app"))
    with pytest.raises(ai_client.AIError, match="busy.*Ollama"):
        ai_client.call_model("sys", "hi")


def test_ollama_mode_never_calls_gemini(fake, fake_ollama):
    """With AI_PROVIDER=ollama, Gemini is never asked."""
    models = fake(provider="ollama")
    fake_ollama("local only")
    assert ai_client.call_model("sys", "hi") == "local only"
    assert models.calls == 0

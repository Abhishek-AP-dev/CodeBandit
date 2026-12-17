"""Shared test setup: import from the project root, and swap the real AI for the fake one in every test."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# These imports must come after the sys.path change above.
import fake_ai_client

import analyzer


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    """Make every test use fake_ai_client.call_model, so no test can reach Gemini or Ollama."""
    fake_ai_client.calls.clear()
    monkeypatch.setattr(analyzer, "call_model", fake_ai_client.call_model)

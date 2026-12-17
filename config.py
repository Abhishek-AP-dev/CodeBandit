"""Loads settings for Code Bandit AI from the .env file."""

import os
import sys

from dotenv import load_dotenv

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:7b"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
PROVIDERS = ("auto", "gemini", "ollama")


def _has_real_key(api_key: str) -> bool:
    """Return True if the key is filled in and isn't the .env.example placeholder."""
    return bool(api_key) and api_key != "your-key-here"


def load_settings() -> dict:
    """Read the AI settings from .env and stop with a clear message if Gemini is needed but has no key."""
    load_dotenv()
    provider = os.getenv("AI_PROVIDER", "auto").strip().lower() or "auto"
    if provider not in PROVIDERS:
        sys.exit(f"AI_PROVIDER must be one of {', '.join(PROVIDERS)}, not '{provider}'.")

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if provider == "gemini" and not _has_real_key(api_key):
        sys.exit(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and "
            "paste your own key from https://aistudio.google.com/apikey"
        )
    if provider == "auto" and not _has_real_key(api_key):
        provider = "ollama"  # No key: auto mode can only use the local model.

    return {
        "provider": provider,
        "api_key": api_key if _has_real_key(api_key) else "",
        "model": os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL,
        "ollama_model": os.getenv("OLLAMA_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL,
        "ollama_url": (os.getenv("OLLAMA_URL", "").strip() or DEFAULT_OLLAMA_URL).rstrip("/"),
    }

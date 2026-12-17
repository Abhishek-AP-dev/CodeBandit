"""Loads settings for Code Bandit AI from the .env file."""

import os
import sys

from dotenv import load_dotenv

DEFAULT_MODEL = "gemini-3.8-flash"


def load_settings() -> dict:
    """Read GEMINI_API_KEY and GEMINI_MODEL from .env and stop with a clear message if the key is missing."""
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your-key-here":
        sys.exit(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and "
            "paste your own key from https://aistudio.google.com/apikey"
        )
    model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL
    return {"api_key": api_key, "model": model}

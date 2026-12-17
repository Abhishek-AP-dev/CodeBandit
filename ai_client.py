"""The only file that talks to Gemini; the rest of the app calls call_model()."""

from google import genai
from google.genai import types

from config import load_settings

_client = None
_model = None


def _get_client():
    """Create the Gemini client once, on first use, and reuse it after that."""
    global _client, _model
    if _client is None:
        settings = load_settings()
        _client = genai.Client(api_key=settings["api_key"])
        _model = settings["model"]
    return _client, _model


def call_model(system_prompt: str, user_text: str, temperature: float = 0.2) -> str:
    """Send the system prompt and the user's text to Gemini and return the reply text."""
    client, model = _get_client()
    response = client.models.generate_content(
        model=model,
        contents=user_text,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
        ),
    )
    return response.text or ""

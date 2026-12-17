"""The only file that talks to an AI model: Gemini in the cloud, or a local model through Ollama."""

import time

import requests

try:
    import httpx2 as httpx  # The HTTP library google-genai uses for its requests.
except ImportError:
    import httpx  # Older google-genai versions use httpx instead.
from google import genai
from google.genai import errors, types

from config import load_settings

TIMEOUT_SECONDS = 60          # Give up on a single Gemini request after this long.
OLLAMA_TIMEOUT_SECONDS = 180  # Local models on a laptop are slower, so they get longer.
OLLAMA_CONTEXT_TOKENS = 8192  # The local model's reading window (prompt + code + reply).
MAX_ATTEMPTS = 2              # The first try plus one retry.
BACKOFF_SECONDS = 2           # Wait before retrying; doubles on each later retry.
RETRYABLE_CODES = {429, 500, 502, 503, 504}  # Busy or temporary errors worth retrying.

_settings = None
_gemini_client = None

# Which model answered the most recent call, so the app can show it.
last_call_info = {"model": "", "fell_back": False, "reason": ""}


class AIError(Exception):
    """An AI call failed; the message is safe and friendly enough to show to the user."""

    def __init__(self, message: str, can_fall_back: bool = False):
        """Store the friendly message and whether trying the local model might help."""
        super().__init__(message)
        self.can_fall_back = can_fall_back


def _get_settings() -> dict:
    """Load the settings from .env once and reuse them after that."""
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


def _get_gemini_client():
    """Create the Gemini client once, on first use, and reuse it after that."""
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(
            api_key=_get_settings()["api_key"],
            http_options=types.HttpOptions(
                timeout=TIMEOUT_SECONDS * 1000,  # The SDK counts in milliseconds.
                # Turn off the SDK's own silent retries (4 by default), so our retry
                # below is the only one and a busy server fails fast with a clear message.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
    return _gemini_client


def _friendly_message(code: int | None) -> str:
    """Turn an HTTP error code from Gemini into a plain-English message for the user."""
    if code == 429:
        return "Too many requests to Gemini in a short time (free-tier limit). Wait a minute and try again."
    if code in (500, 502, 503, 504):
        return "Gemini is busy or having a problem right now. Please try again in a few minutes."
    if code in (401, 403):
        return "Gemini rejected the API key. Check GEMINI_API_KEY in your .env file."
    if code == 404:
        return "The model in GEMINI_MODEL wasn't found. Pick a current model from Google AI Studio."
    if code == 400:
        return "Gemini couldn't accept this request. The input may be too large or invalid."
    return "The AI service didn't respond properly. Please try again."


def _call_gemini(system_prompt: str, user_text: str, temperature: float, json_mode: bool) -> str:
    """Ask Gemini, retrying once on busy, rate-limit or timeout errors, and return the reply text."""
    client = _get_gemini_client()
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=temperature,
        # Asks Gemini to reply with raw JSON only, no markdown or chatter.
        response_mime_type="application/json" if json_mode else None,
    )
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(
                model=_get_settings()["model"], contents=user_text, config=config
            )
        except errors.APIError as err:
            retryable = err.code in RETRYABLE_CODES
            if not retryable or attempt == MAX_ATTEMPTS:
                # Busy or rate-limited: the local model may still work. A bad key or
                # model name is a setup mistake, so it is shown instead of hidden.
                raise AIError(_friendly_message(err.code), can_fall_back=retryable) from err
        except httpx.TimeoutException as err:
            if attempt == MAX_ATTEMPTS:
                raise AIError(
                    f"Gemini didn't answer within {TIMEOUT_SECONDS} seconds.", can_fall_back=True
                ) from err
        except httpx.HTTPError as err:
            raise AIError("Couldn't reach Gemini. Check your internet connection.", can_fall_back=True) from err
        else:
            text = (response.text or "").strip()
            if not text:
                raise AIError("Gemini sent back an empty reply.", can_fall_back=True)
            return text
        # Exponential backoff: wait 2s before retry 1, 4s before retry 2, and so on.
        time.sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))


def _call_ollama(system_prompt: str, user_text: str, temperature: float, json_mode: bool) -> str:
    """Ask the local Ollama model through its REST API and return the reply text."""
    settings = _get_settings()
    model = settings["ollama_model"]
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
        "stream": False,  # One complete reply instead of word-by-word chunks.
        # num_ctx is how many tokens the model can read at once. Ollama's default
        # of 4096 is too small for a prompt plus a longer file.
        "options": {"temperature": temperature, "num_ctx": OLLAMA_CONTEXT_TOKENS},
    }
    if json_mode:
        body["format"] = "json"  # Ollama's equivalent of Gemini's JSON mode.
    try:
        response = requests.post(
            f"{settings['ollama_url']}/api/chat", json=body, timeout=OLLAMA_TIMEOUT_SECONDS
        )
    except requests.ConnectionError as err:
        raise AIError("The local model isn't reachable. Start the Ollama app and try again.") from err
    except requests.Timeout as err:
        raise AIError(f"The local model didn't answer within {OLLAMA_TIMEOUT_SECONDS} seconds.") from err
    if response.status_code == 404:
        raise AIError(f"The local model '{model}' isn't downloaded. Run: ollama pull {model}")
    if not response.ok:
        raise AIError(f"The local model returned an error (HTTP {response.status_code}).")
    text = (response.json().get("message", {}).get("content") or "").strip()
    if not text:
        raise AIError("The local model sent back an empty reply.")
    return text


def call_model(system_prompt: str, user_text: str, temperature: float = 0.2, json_mode: bool = False) -> str:
    """Send the prompt to the configured AI (falling back from Gemini to Ollama in auto mode) and return the reply."""
    settings = _get_settings()
    provider = settings["provider"]
    local_name = f"{settings['ollama_model']} (local, Ollama)"

    if provider == "ollama":
        last_call_info.update(model=local_name, fell_back=False, reason="")
        return _call_ollama(system_prompt, user_text, temperature, json_mode)

    try:
        reply = _call_gemini(system_prompt, user_text, temperature, json_mode)
        last_call_info.update(model=f"{settings['model']} (Gemini)", fell_back=False, reason="")
        return reply
    except AIError as gemini_error:
        if provider == "gemini" or not gemini_error.can_fall_back:
            raise
        # Auto mode: Gemini had a temporary problem, so try the local model instead.
        last_call_info.update(model=local_name, fell_back=True, reason=str(gemini_error))
        try:
            return _call_ollama(system_prompt, user_text, temperature, json_mode)
        except AIError as local_error:
            raise AIError(f"{gemini_error} The local model also failed: {local_error}") from local_error

"""Thin client for the Sarvam AI APIs: speech-to-text, chat (LLM), text-to-speech."""
import os
import re
import httpx
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.environ.get("sarvam_key") or os.environ.get("SARVAM_KEY")

KEY_MISSING_MSG = ("Sarvam API key not set. Copy .env.example to .env and add your "
                   "sarvam_key to enable voice and chat features.")


class KeyMissingError(RuntimeError):
    pass


def _require_key():
    if not API_KEY:
        raise KeyMissingError(KEY_MISSING_MSG)

BASE = "https://api.sarvam.ai"
CHAT_MODEL = "sarvam-105b"
STT_MODEL = "saarika:v2.5"
TTS_MODEL = "bulbul:v3"
TTS_SPEAKER = "simran"  # warm, expressive Hindi support voice

_client = httpx.Client(timeout=60.0)

DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def speech_to_text(wav_bytes: bytes) -> dict:
    """Transcribe audio. Returns {transcript, language_code}."""
    _require_key()
    r = _client.post(
        f"{BASE}/speech-to-text",
        headers={"api-subscription-key": API_KEY},
        files={"file": ("audio.wav", wav_bytes, "audio/wav")},
        data={"model": STT_MODEL},
    )
    r.raise_for_status()
    d = r.json()
    return {
        "transcript": d.get("transcript", ""),
        "language_code": d.get("language_code") or "hi-IN",
    }


def chat(messages: list, tools: list | None = None, temperature: float = 0.3) -> dict:
    """One chat completion. Returns the assistant message dict."""
    _require_key()
    body = {
        "model": CHAT_MODEL,
        "messages": messages,
        "temperature": temperature,
        # the model reasons internally before answering, so leave generous headroom
        "max_tokens": 4096,
    }
    if tools:
        body["tools"] = tools
    r = _client.post(
        f"{BASE}/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}"},
        json=body,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]


def text_to_speech(text: str, language_code: str | None = None) -> str:
    """Synthesize speech. Returns base64-encoded WAV."""
    _require_key()
    text = text.strip()[:1400]
    if not text:
        return ""
    if not language_code:
        language_code = "hi-IN" if DEVANAGARI.search(text) else "en-IN"
    r = _client.post(
        f"{BASE}/text-to-speech",
        headers={"api-subscription-key": API_KEY},
        json={
            "text": text,
            "target_language_code": language_code,
            "speaker": TTS_SPEAKER,
            "model": TTS_MODEL,
        },
    )
    r.raise_for_status()
    return r.json()["audios"][0]

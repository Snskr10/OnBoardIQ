from typing import Any, Dict

import requests


class SpeechService:
    """
    Speech-to-text service using Groq Whisper API.
    """

    def __init__(self, *, groq_api_key: str | None, model: str = "whisper-large-v3-turbo") -> None:
        self._groq_api_key = groq_api_key
        self._model = model

    def transcribe_audio(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str | None = None,
    ) -> Dict[str, Any]:
        if not self._groq_api_key:
            raise RuntimeError("Missing GROQ_API_KEY for audio transcription.")

        files = {
            "file": (filename, content, content_type or "application/octet-stream"),
        }
        data = {
            "model": self._model,
            "response_format": "verbose_json",
            "temperature": "0",
        }
        headers = {"Authorization": f"Bearer {self._groq_api_key}"}

        response = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers=headers,
            files=files,
            data=data,
            timeout=60,
        )
        if response.status_code >= 400:
            raise RuntimeError(
                f"Speech transcription failed ({response.status_code}): {response.text}"
            )

        payload = response.json()
        transcript = str(payload.get("text", "")).strip()
        if not transcript:
            raise RuntimeError("Speech transcription returned empty text.")

        return {
            "transcript": transcript,
            "provider": "groq_whisper",
            "language": payload.get("language"),
            "duration": payload.get("duration"),
        }
"""Reference transcribers: an OpenAI-compatible HTTP adapter and a test fake."""

from __future__ import annotations

import os

import httpx

from agents_system.audio.port import Transcript, TranscriptionError

_EXTENSIONS = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/ogg": "ogg",
    "audio/webm": "webm",
    "audio/flac": "flac",
}


class OpenAICompatibleTranscriber:
    """Speech-to-text over an OpenAI-compatible ``audio/transcriptions`` endpoint.

    URL rule: if ``base_url`` ends in ``/v1`` the request goes to
    ``{base_url}/audio/transcriptions``, otherwise to
    ``{base_url}/v1/audio/transcriptions``.

    The API key is referenced by environment-variable name (``api_key_env``)
    and read once at construction; a named variable that is unset raises
    ``ValueError``. The key is never logged and never appears in ``repr``.
    Pass ``client`` to inject an ``httpx.AsyncClient`` (its lifecycle is the
    caller's); otherwise a short-lived client is used per call.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key_env: str | None = None,
        prompt: str | None = None,
        timeout_s: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if timeout_s <= 0:
            raise ValueError("timeout_s must be greater than 0")
        base = base_url.rstrip("/")
        suffix = (
            "/audio/transcriptions"
            if base.endswith("/v1")
            else "/v1/audio/transcriptions"
        )
        self._url = base + suffix
        self._model = model
        self._prompt = prompt
        self._timeout_s = timeout_s
        self._client = client
        self._api_key: str | None = None
        if api_key_env is not None:
            key = os.environ.get(api_key_env)
            if not key:
                raise ValueError(f"environment variable {api_key_env!r} is not set")
            self._api_key = key

    def __repr__(self) -> str:
        return f"OpenAICompatibleTranscriber(url={self._url!r}, model={self._model!r})"

    async def transcribe(
        self, audio: bytes, mime_type: str, *, language: str | None = None
    ) -> Transcript:
        data = {"model": self._model, "response_format": "verbose_json"}
        if language:
            data["language"] = language
        if self._prompt:
            data["prompt"] = self._prompt
        filename = "audio." + _EXTENSIONS.get(mime_type, "bin")
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            if self._client is not None:
                response = await self._post(
                    self._client, audio, mime_type, filename, data, headers
                )
            else:
                async with httpx.AsyncClient() as client:
                    response = await self._post(
                        client, audio, mime_type, filename, data, headers
                    )
        except httpx.TimeoutException as exc:
            raise TranscriptionError("transcription request timed out") from exc
        except httpx.HTTPError as exc:
            raise TranscriptionError(
                f"transcription request failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise TranscriptionError(
                f"transcription endpoint answered {response.status_code}"
            )
        return self._parse(response)

    async def _post(
        self,
        client: httpx.AsyncClient,
        audio: bytes,
        mime_type: str,
        filename: str,
        data: dict[str, str],
        headers: dict[str, str],
    ) -> httpx.Response:
        return await client.post(
            self._url,
            data=data,
            files={"file": (filename, audio, mime_type)},
            headers=headers,
            timeout=self._timeout_s,
        )

    @staticmethod
    def _parse(response: httpx.Response) -> Transcript:
        try:
            body = response.json()
        except ValueError as exc:
            raise TranscriptionError(
                "transcription response is not valid JSON"
            ) from exc
        if not isinstance(body, dict) or not isinstance(body.get("text"), str):
            raise TranscriptionError("transcription response has no text field")
        language = body.get("language")
        duration = body.get("duration")
        return Transcript(
            text=body["text"],
            language=language if isinstance(language, str) else None,
            duration_s=float(duration)
            if isinstance(duration, int | float) and not isinstance(duration, bool)
            else None,
        )


class FakeTranscriber:
    """A transcriber for tests: returns fixed text (or raises) and records its calls."""

    def __init__(
        self,
        text: str = "",
        *,
        error: Exception | None = None,
        duration_s: float | None = None,
    ) -> None:
        self.text = text
        self.error = error
        self.duration_s = duration_s
        self.calls: list[tuple[bytes, str, str | None]] = []

    async def transcribe(
        self, audio: bytes, mime_type: str, *, language: str | None = None
    ) -> Transcript:
        self.calls.append((audio, mime_type, language))
        if self.error is not None:
            raise self.error
        return Transcript(text=self.text, language=language, duration_s=self.duration_s)

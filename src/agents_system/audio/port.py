"""The speech-to-text port: what the audio module needs from a transcriber."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class TranscriptionError(Exception):
    """A transcriber could not turn audio into text (timeout, HTTP or format error)."""


@dataclass(frozen=True)
class Transcript:
    """The result of one transcription."""

    text: str
    language: str | None = None
    duration_s: float | None = None


class Transcriber(Protocol):
    """Turns audio bytes into text. Implementations raise ``TranscriptionError``."""

    async def transcribe(
        self, audio: bytes, mime_type: str, *, language: str | None = None
    ) -> Transcript: ...

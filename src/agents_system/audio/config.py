"""Configuration of the audio module: mode, limits, fallback and template."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, get_args

from agents_system.audio.port import Transcriber

AudioMode = Literal["auto", "native", "transcribe", "off"]

DEFAULT_MIME_TYPES: frozenset[str] = frozenset(
    {
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/mp4",
        "audio/ogg",
        "audio/webm",
        "audio/flac",
    }
)

DEFAULT_FALLBACK_TEXT = (
    "I could not process the audio you sent. Please send your message as text instead."
)
DEFAULT_TRANSCRIPT_TEMPLATE = "[Voice message, transcribed automatically]: {text}"


@dataclass(frozen=True)
class AudioLimits:
    """Refusal limits, checked before any decoding or transcriber call."""

    allowed_mime_types: frozenset[str] = DEFAULT_MIME_TYPES
    max_bytes: int = 10 * 1024 * 1024
    max_duration_s: float | None = 300.0

    def __post_init__(self) -> None:
        if not self.allowed_mime_types:
            raise ValueError("allowed_mime_types must not be empty")
        for mime in self.allowed_mime_types:
            if mime != mime.strip().lower() or ";" in mime or "/" not in mime:
                raise ValueError(
                    f"allowed_mime_types entry {mime!r} must be a lowercase MIME type "
                    "without parameters, e.g. 'audio/wav'"
                )
        if self.max_bytes <= 0:
            raise ValueError("max_bytes must be greater than 0")
        if self.max_duration_s is not None and self.max_duration_s <= 0:
            raise ValueError("max_duration_s must be greater than 0 or None")


@dataclass(frozen=True)
class AudioConfig:
    """How audio input is handled.

    ``mode``: ``auto`` sends native audio when the model is known to accept it
    (``model_accepts_audio`` or ``native_models``) and transcribes otherwise;
    ``native`` always sends native audio; ``transcribe`` always transcribes;
    ``off`` refuses every audio input with the fallback text.

    ``transcribe`` (or ``auto`` resolving to it) with no ``transcriber`` is
    allowed: it degrades to the fallback text with reason ``no_transcriber``.
    """

    mode: AudioMode = "auto"
    transcriber: Transcriber | None = None
    limits: AudioLimits = field(default_factory=AudioLimits)
    fallback_text: str = DEFAULT_FALLBACK_TEXT
    transcript_template: str = DEFAULT_TRANSCRIPT_TEMPLATE
    language: str | None = None
    native_models: frozenset[str] = frozenset()
    cache_size: int = 128

    def __post_init__(self) -> None:
        if self.mode not in get_args(AudioMode):
            raise ValueError(
                f"mode must be one of {get_args(AudioMode)}, got {self.mode!r}"
            )
        if "{text}" not in self.transcript_template:
            raise ValueError("transcript_template must contain the {text} placeholder")
        if not self.fallback_text.strip():
            raise ValueError("fallback_text must not be empty")
        if self.cache_size < 0:
            raise ValueError("cache_size must be 0 (disabled) or greater")

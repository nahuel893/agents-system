"""Decide what the model receives for one audio input.

Checks (mode, MIME type, size, base64, WAV duration) all run before any
transcriber call. Failures never raise: they resolve to the fallback text.
Logs carry kind, reason, MIME type, byte size and duration, never the audio
or the transcript.
"""

from __future__ import annotations

import base64 as b64
import binascii
import hashlib
import io
import re
import wave
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Literal

import structlog

from agents_system.audio.config import AudioConfig
from agents_system.audio.port import Transcript, TranscriptionError

logger = structlog.get_logger(__name__)

_WAV_TYPES = frozenset({"audio/wav", "audio/x-wav"})


@dataclass(frozen=True)
class AudioInput:
    """One audio payload: exactly one of raw ``data`` or ``base64``."""

    mime_type: str
    data: bytes | None = None
    base64: str | None = None

    def __post_init__(self) -> None:
        if (self.data is None) == (self.base64 is None):
            raise ValueError("AudioInput needs exactly one of data or base64")


@dataclass(frozen=True)
class AudioResolution:
    """What the model gets: a LangChain standard content block plus how it was chosen."""

    kind: Literal["native", "transcript", "fallback"]
    block: dict[str, Any]
    reason: str | None = None


class AudioProcessor:
    """Applies an ``AudioConfig`` to audio inputs."""

    def __init__(self, config: AudioConfig) -> None:
        self._config = config
        self._cache: OrderedDict[tuple[str, str | None], Transcript] = OrderedDict()
        prefix = config.transcript_template.split("{text}", 1)[0].strip()
        self._marker = re.compile(re.escape(prefix), re.IGNORECASE) if prefix else None

    @property
    def fallback_text(self) -> str:
        """The text that stands in for audio that could not be processed."""
        return self._config.fallback_text

    async def resolve(
        self,
        audio: AudioInput,
        *,
        model_id: str | None,
        model_accepts_audio: bool | None,
    ) -> AudioResolution:
        mime = audio.mime_type.split(";", 1)[0].strip().lower()
        stats: dict[str, Any] = {}
        resolution = await self._resolve(
            audio, mime, model_id, model_accepts_audio, stats
        )
        logger.info(
            "audio.resolved",
            kind=resolution.kind,
            reason=resolution.reason,
            mime_type=mime,
            size_bytes=stats.get("size"),
            duration_s=stats.get("duration"),
        )
        return resolution

    def _fallback(self, reason: str) -> AudioResolution:
        return AudioResolution(
            "fallback", _text_block(self._config.fallback_text), reason
        )

    async def _resolve(
        self,
        audio: AudioInput,
        mime: str,
        model_id: str | None,
        model_accepts_audio: bool | None,
        stats: dict[str, Any],
    ) -> AudioResolution:
        cfg = self._config
        limits = cfg.limits
        if cfg.mode == "off":
            return self._fallback("off")
        if mime not in limits.allowed_mime_types:
            return self._fallback("unsupported_mime")

        if audio.data is not None:
            data = audio.data
            encoded = None
            if len(data) > limits.max_bytes:
                stats["size"] = len(data)
                return self._fallback("too_large")
        else:
            encoded = (audio.base64 or "").strip()
            estimate = len(encoded) * 3 // 4 - encoded.count("=")
            if estimate > limits.max_bytes:
                stats["size"] = estimate
                return self._fallback("too_large")
            try:
                data = b64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                return self._fallback("invalid_audio")
            if len(data) > limits.max_bytes:
                stats["size"] = len(data)
                return self._fallback("too_large")
        if not data:
            return self._fallback("invalid_audio")

        duration: float | None = None
        if mime in _WAV_TYPES:
            duration = _wav_duration(data)
            if duration is None:
                stats["size"] = len(data)
                return self._fallback("invalid_audio")
            if limits.max_duration_s is not None and duration > limits.max_duration_s:
                stats["size"], stats["duration"] = len(data), duration
                return self._fallback("too_long")
        stats["size"], stats["duration"] = len(data), duration

        if cfg.mode == "native" or (
            cfg.mode == "auto"
            and (model_accepts_audio is True or (model_id or "") in cfg.native_models)
        ):
            payload = (
                encoded if encoded is not None else b64.b64encode(data).decode("ascii")
            )
            return AudioResolution(
                "native", {"type": "audio", "base64": payload, "mime_type": mime}
            )
        return await self._transcribe(data, mime, stats)

    async def _transcribe(
        self, data: bytes, mime: str, stats: dict[str, Any]
    ) -> AudioResolution:
        cfg = self._config
        if cfg.transcriber is None:
            return self._fallback("no_transcriber")
        key = (hashlib.sha256(data).hexdigest(), cfg.language)
        transcript = self._cache.get(key)
        if transcript is not None:
            self._cache.move_to_end(key)
        else:
            try:
                transcript = await cfg.transcriber.transcribe(
                    data, mime, language=cfg.language
                )
            except (TranscriptionError, TimeoutError):
                return self._fallback("transcription_failed")
            limit = cfg.limits.max_duration_s
            reported = transcript.duration_s
            if reported is not None:
                stats["duration"] = reported
                if limit is not None and reported > limit:
                    return self._fallback("too_long")
            text = self._neutralize(transcript.text)
            if not text:
                return self._fallback("empty_transcript")
            transcript = Transcript(text, transcript.language, transcript.duration_s)
            if cfg.cache_size > 0:
                self._cache[key] = transcript
                while len(self._cache) > cfg.cache_size:
                    self._cache.popitem(last=False)
        block = cfg.transcript_template.replace("{text}", transcript.text)
        return AudioResolution("transcript", _text_block(block))

    def _neutralize(self, text: str) -> str:
        """Strip occurrences of the template's marker prefix so speech cannot forge it."""
        if self._marker is not None:
            previous = None
            while previous != text:
                previous = text
                text = self._marker.sub("", text)
        return text.strip()


def _text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _wav_duration(data: bytes) -> float | None:
    """Duration in seconds from the WAV header, or None when it cannot be parsed."""
    try:
        with wave.open(io.BytesIO(data)) as handle:
            rate = handle.getframerate()
            if rate <= 0:
                return None
            return float(handle.getnframes() / rate)
    except (wave.Error, EOFError):
        return None

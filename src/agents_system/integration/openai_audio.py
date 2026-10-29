"""OpenAI ``input_audio`` content parts, resolved through the audio module (#320).

``apply_audio`` is the adapter's only contact with the audio module: it
translates each ``input_audio`` part of the user messages, asks an
``AudioProcessor`` what the model should receive, and swaps the part for
that block. ``map_messages`` stays pure and never sees the difference.
Logs carry the failure class only, never the audio or the transcript.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import structlog

from agents_system.audio import AudioConfig, AudioInput, AudioProcessor

logger = structlog.get_logger(__name__)

# OpenAI's ``input_audio.format`` -> MIME type. A format outside the table maps
# to ``audio/<format>``: the processor refuses it as ``unsupported_mime``
# unless the deployment's allow-list names it.
_FORMAT_MIME: dict[str, str] = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "mpeg": "audio/mpeg",
    "mp4": "audio/mp4",
    "m4a": "audio/mp4",
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "webm": "audio/webm",
    "flac": "audio/flac",
}


@dataclass(frozen=True)
class AudioApplied:
    """The messages with audio parts resolved, and whether the latest user
    message was audio only and none of it could be processed."""

    messages: list[dict[str, Any]]
    all_audio_failed: bool


@dataclass(frozen=True)
class AudioRouting:
    """The processors ``create_app(audio=...)`` built: one for every runtime,
    or one per runtime id. Built once so each cache lives across requests."""

    default: AudioProcessor | None = None
    by_runtime: Mapping[str, AudioProcessor] | None = None

    def processor_for(self, runtime_id: str) -> AudioProcessor | None:
        if self.by_runtime is not None:
            return self.by_runtime.get(runtime_id)
        return self.default


def build_audio_routing(
    audio: AudioConfig | Mapping[str, AudioConfig] | None,
) -> AudioRouting | None:
    """Validate ``create_app(audio=...)`` and build its processors."""
    if audio is None:
        return None
    if isinstance(audio, AudioConfig):
        return AudioRouting(default=AudioProcessor(audio))
    if isinstance(audio, Mapping):
        for runtime_id, config in audio.items():
            if not isinstance(config, AudioConfig):
                raise TypeError(
                    f"audio[{runtime_id!r}] must be an AudioConfig, "
                    f"got {type(config).__name__}."
                )
        return AudioRouting(
            by_runtime={rid: AudioProcessor(cfg) for rid, cfg in audio.items()}
        )
    raise TypeError(
        "audio must be an AudioConfig or a mapping of runtime id to AudioConfig, "
        f"got {type(audio).__name__}."
    )


def _is_audio_part(part: Any) -> bool:
    return isinstance(part, dict) and part.get("type") == "input_audio"


def _to_audio_input(part: dict[str, Any]) -> AudioInput:
    payload = part.get("input_audio")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), str):
        raise TypeError("input_audio part without a base64 data string")
    fmt = payload.get("format")
    fmt = fmt.strip().lower() if isinstance(fmt, str) else ""
    mime = _FORMAT_MIME.get(fmt, f"audio/{fmt}" if fmt else "application/octet-stream")
    return AudioInput(mime_type=mime, base64=payload["data"])


async def _resolve_part(
    part: dict[str, Any],
    processor: AudioProcessor,
    model_id: str | None,
    model_accepts_audio: bool | None,
) -> tuple[dict[str, Any], bool]:
    """The block for one part, and whether it is the fallback. Never raises."""
    try:
        resolution = await processor.resolve(
            _to_audio_input(part),
            model_id=model_id,
            model_accepts_audio=model_accepts_audio,
        )
    except Exception as error:
        # The class only: an exception message may quote the payload.
        logger.warning("adapter.audio_failed", error_type=type(error).__name__)
        return {"type": "text", "text": processor.fallback_text}, True
    return resolution.block, resolution.kind == "fallback"


async def apply_audio(
    openai_messages: list[dict[str, Any]],
    processor: AudioProcessor,
    *,
    model_id: str | None,
    model_accepts_audio: bool | None,
) -> AudioApplied:
    """Replace every ``input_audio`` part of the user messages with the block
    the model should receive. The caller's messages are never mutated."""
    latest_user = max(
        (i for i, m in enumerate(openai_messages) if m.get("role") == "user"),
        default=None,
    )
    result: list[dict[str, Any]] = []
    all_failed = False
    for index, message in enumerate(openai_messages):
        content = message.get("content")
        if (
            message.get("role") != "user"
            or not isinstance(content, list)
            or not any(_is_audio_part(p) for p in content)
        ):
            result.append(message)
            continue
        parts: list[Any] = []
        fallbacks: list[bool] = []
        for part in content:
            if not _is_audio_part(part):
                parts.append(part)
                continue
            block, failed = await _resolve_part(
                part, processor, model_id, model_accepts_audio
            )
            parts.append(block)
            fallbacks.append(failed)
        if index == latest_user:
            all_failed = len(fallbacks) == len(content) and all(fallbacks)
        result.append({**message, "content": parts})
    return AudioApplied(messages=result, all_audio_failed=all_failed)

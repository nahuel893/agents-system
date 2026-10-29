"""Validation of the audio module configuration."""

from __future__ import annotations

import pytest

from agents_system.audio import AudioConfig, AudioLimits


def test_defaults_are_valid() -> None:
    cfg = AudioConfig()
    assert cfg.mode == "auto"
    assert cfg.transcriber is None
    assert cfg.limits.max_bytes == 10 * 1024 * 1024
    assert cfg.limits.max_duration_s == 300
    assert "audio/wav" in cfg.limits.allowed_mime_types
    assert "{text}" in cfg.transcript_template
    assert cfg.cache_size == 128


def test_transcribe_mode_without_transcriber_is_allowed() -> None:
    assert AudioConfig(mode="transcribe").transcriber is None


def test_invalid_mode_is_rejected() -> None:
    with pytest.raises(ValueError, match="mode"):
        AudioConfig(mode="loud")  # type: ignore[arg-type]


def test_template_without_placeholder_is_rejected() -> None:
    with pytest.raises(ValueError, match=r"\{text\}"):
        AudioConfig(transcript_template="voice message")


def test_empty_fallback_is_rejected() -> None:
    with pytest.raises(ValueError, match="fallback_text"):
        AudioConfig(fallback_text="   ")


def test_negative_cache_size_is_rejected_and_zero_allowed() -> None:
    with pytest.raises(ValueError, match="cache_size"):
        AudioConfig(cache_size=-1)
    assert AudioConfig(cache_size=0).cache_size == 0


@pytest.mark.parametrize("max_bytes", [0, -5])
def test_limits_reject_non_positive_max_bytes(max_bytes: int) -> None:
    with pytest.raises(ValueError, match="max_bytes"):
        AudioLimits(max_bytes=max_bytes)


def test_limits_reject_non_positive_duration_but_allow_none() -> None:
    with pytest.raises(ValueError, match="max_duration_s"):
        AudioLimits(max_duration_s=0)
    assert AudioLimits(max_duration_s=None).max_duration_s is None


def test_limits_reject_empty_or_malformed_mime_types() -> None:
    with pytest.raises(ValueError, match="allowed_mime_types"):
        AudioLimits(allowed_mime_types=frozenset())
    with pytest.raises(ValueError, match="allowed_mime_types"):
        AudioLimits(allowed_mime_types=frozenset({"Audio/WAV"}))
    with pytest.raises(ValueError, match="allowed_mime_types"):
        AudioLimits(allowed_mime_types=frozenset({"audio/ogg; codecs=opus"}))

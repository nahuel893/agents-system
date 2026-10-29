"""Channel-agnostic audio input: native blocks or transcripts, with limits and a fallback."""

from agents_system.audio.config import AudioConfig, AudioLimits, AudioMode
from agents_system.audio.port import Transcriber, Transcript, TranscriptionError
from agents_system.audio.processor import AudioInput, AudioProcessor, AudioResolution
from agents_system.audio.transcriber import FakeTranscriber, OpenAICompatibleTranscriber

__all__ = [
    "AudioConfig",
    "AudioInput",
    "AudioLimits",
    "AudioMode",
    "AudioProcessor",
    "AudioResolution",
    "FakeTranscriber",
    "OpenAICompatibleTranscriber",
    "Transcriber",
    "Transcript",
    "TranscriptionError",
]

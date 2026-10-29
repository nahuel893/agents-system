"""OpenAICompatibleTranscriber and FakeTranscriber. No network: httpx.MockTransport."""

from __future__ import annotations

import httpx
import pytest

from agents_system.audio import (
    FakeTranscriber,
    OpenAICompatibleTranscriber,
    TranscriptionError,
)

AUDIO = b"RIFFfake-audio-bytes"


def _client(handler: httpx.MockTransport | object) -> httpx.AsyncClient:
    transport = (
        handler
        if isinstance(handler, httpx.MockTransport)
        else httpx.MockTransport(handler)
    )  # type: ignore[arg-type]
    return httpx.AsyncClient(transport=transport)


@pytest.mark.asyncio
async def test_request_shape_and_parsed_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STT_KEY", "secret-key-value")
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(
            200, json={"text": "hola", "language": "es", "duration": 2.5}
        )

    async with _client(handler) as http:
        stt = OpenAICompatibleTranscriber(
            "https://stt.example.test",
            "whisper-1",
            api_key_env="STT_KEY",
            prompt="names: Ana",
            client=http,
        )
        result = await stt.transcribe(AUDIO, "audio/ogg", language="es")

    request = captured["request"]
    assert request.method == "POST"
    assert str(request.url) == "https://stt.example.test/v1/audio/transcriptions"
    assert request.headers["authorization"] == "Bearer secret-key-value"
    assert request.headers["content-type"].startswith("multipart/form-data")
    body = request.content
    for field in (b'name="model"', b"whisper-1", b'name="language"', b'name="prompt"'):
        assert field in body
    assert b'name="response_format"' in body and b"verbose_json" in body
    assert b'name="file"; filename="audio.ogg"' in body
    assert b"audio/ogg" in body and AUDIO in body
    assert (result.text, result.language, result.duration_s) == ("hola", "es", 2.5)


@pytest.mark.asyncio
async def test_base_url_ending_in_v1_is_not_doubled() -> None:
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json={"text": "ok"})

    async with _client(handler) as http:
        stt = OpenAICompatibleTranscriber(
            "https://stt.example.test/v1/", "m", client=http
        )
        result = await stt.transcribe(AUDIO, "audio/wav")

    request = captured["request"]
    assert str(request.url) == "https://stt.example.test/v1/audio/transcriptions"
    assert "authorization" not in request.headers
    assert b'name="language"' not in request.content
    assert b'name="prompt"' not in request.content
    assert result.language is None and result.duration_s is None


def test_api_key_is_not_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STT_KEY", "secret-key-value")
    stt = OpenAICompatibleTranscriber("https://x.test", "m", api_key_env="STT_KEY")
    assert "secret-key-value" not in repr(stt)


def test_unset_api_key_env_is_a_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STT_MISSING", raising=False)
    with pytest.raises(ValueError, match="STT_MISSING"):
        OpenAICompatibleTranscriber("https://x.test", "m", api_key_env="STT_MISSING")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(401, json={"error": "nope"}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"language": "es"}),
        httpx.Response(200, json=["text"]),
        httpx.Response(200, json={"text": 5}),
    ],
)
async def test_http_and_format_errors_raise_transcription_error(
    response: httpx.Response,
) -> None:
    async with _client(lambda request: response) as http:
        stt = OpenAICompatibleTranscriber("https://x.test", "m", client=http)
        with pytest.raises(TranscriptionError):
            await stt.transcribe(AUDIO, "audio/wav")


@pytest.mark.asyncio
async def test_timeout_and_transport_errors_raise_transcription_error() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    for handler in (timeout, refused):
        async with _client(handler) as http:
            stt = OpenAICompatibleTranscriber("https://x.test", "m", client=http)
            with pytest.raises(TranscriptionError):
                await stt.transcribe(AUDIO, "audio/wav")


def test_timeout_must_be_positive() -> None:
    with pytest.raises(ValueError, match="timeout_s"):
        OpenAICompatibleTranscriber("https://x.test", "m", timeout_s=0)


@pytest.mark.asyncio
async def test_fake_transcriber_records_calls_and_can_fail() -> None:
    fake = FakeTranscriber("hello", duration_s=1.0)
    result = await fake.transcribe(AUDIO, "audio/wav", language="en")
    assert (result.text, result.duration_s) == ("hello", 1.0)
    assert fake.calls == [(AUDIO, "audio/wav", "en")]

    failing = FakeTranscriber(error=TranscriptionError("x"))
    with pytest.raises(TranscriptionError):
        await failing.transcribe(AUDIO, "audio/wav")
    assert len(failing.calls) == 1

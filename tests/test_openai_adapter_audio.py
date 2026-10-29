"""#320 -- the OpenAI-compatible adapter resolves ``input_audio`` parts through
the audio module: native block, transcript or fallback, never a 500.

Same isolation as tests/test_openai_adapter.py: no lifespan, runtimes set on
``app.state``, ``get_settings`` patched at the adapter module.
"""

from __future__ import annotations

import base64
import copy
import io
import json
import wave
from collections.abc import Sequence
from typing import Any, ClassVar
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import structlog.testing
from conftest import create_test_app
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult

from agents_system.agent.graph import AgentRuntime, TurnResult
from agents_system.audio import AudioConfig, AudioLimits, FakeTranscriber
from agents_system.harness.factory import EquippedRuntime
from agents_system.harness.loader import AgentDefinition
from agents_system.integration.openai_audio import apply_audio

FALLBACK = "Audio could not be processed."
TRANSCRIPT = "[Voice message, transcribed automatically]: please list my orders"


def make_wav(seconds: float = 0.1, rate: int = 8000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


WAV_B64 = base64.b64encode(make_wav()).decode("ascii")


def audio_part(data: str = WAV_B64, fmt: str = "wav") -> dict[str, Any]:
    return {"type": "input_audio", "input_audio": {"data": data, "format": fmt}}


def text_part(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def user(*parts: dict[str, Any]) -> dict[str, Any]:
    return {"role": "user", "content": list(parts)}


def config(transcriber: FakeTranscriber | None = None, **kwargs: Any) -> AudioConfig:
    kwargs.setdefault("fallback_text", FALLBACK)
    return AudioConfig(transcriber=transcriber, **kwargs)


def mock_runtime(
    *, accepts_audio: bool | None = None, model_id: str = "provider/model"
) -> MagicMock:
    runtime = MagicMock()
    runtime.accepts_audio = accepts_audio
    runtime.model_id = model_id
    runtime.run_turn_with_usage = AsyncMock(
        return_value=TurnResult(messages=[AIMessage(content="ok")], usage=None)  # type: ignore[arg-type]
    )
    return runtime


def make_client(
    monkeypatch: pytest.MonkeyPatch,
    runtimes: dict[str, Any],
    *,
    audio: Any = None,
    max_body_bytes: int = 1_048_576,
) -> TestClient:
    app = create_test_app(audio=audio)
    app.state.runtimes = runtimes
    app.state.adapter_model_ids = frozenset(runtimes)
    app.state.engine = MagicMock()

    import agents_system.integration.openai_adapter as adapter_mod

    fake_settings = MagicMock()
    fake_settings.adapter_api_key = ""
    fake_settings.adapter_max_body_bytes = max_body_bytes
    monkeypatch.setattr(adapter_mod, "get_settings", lambda: fake_settings)
    return TestClient(app)


def post(client: TestClient, messages: list[dict[str, Any]], model: str = "rt") -> Any:
    return client.post(
        "/v1/chat/completions", json={"model": model, "messages": messages}
    )


def sent_content(runtime: MagicMock) -> Any:
    """The content of the last message the runtime's turn received."""
    return runtime.run_turn_with_usage.call_args.kwargs["messages"][-1].content


# ---------------------------------------------------------------------------
# Modes: native, transcript, unknown profile
# ---------------------------------------------------------------------------


def test_auto_with_an_audio_model_sends_a_native_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=True)
    transcriber = FakeTranscriber("unused")
    client = make_client(monkeypatch, {"rt": runtime}, audio=config(transcriber))

    response = post(client, [user(text_part("hi"), audio_part())])

    assert response.status_code == 200
    assert sent_content(runtime) == [
        text_part("hi"),
        {"type": "audio", "base64": WAV_B64, "mime_type": "audio/wav"},
    ]
    assert transcriber.calls == []


def test_auto_with_a_model_without_audio_sends_the_transcript(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    transcriber = FakeTranscriber("please list my orders")
    client = make_client(monkeypatch, {"rt": runtime}, audio=config(transcriber))

    response = post(client, [user(audio_part())])

    assert response.status_code == 200
    assert sent_content(runtime) == [text_part(TRANSCRIPT)]
    assert len(transcriber.calls) == 1


def test_an_unknown_profile_transcribes(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime = mock_runtime(accepts_audio=None)
    client = make_client(
        monkeypatch,
        {"rt": runtime},
        audio=config(FakeTranscriber("please list my orders")),
    )

    post(client, [user(audio_part())])

    assert sent_content(runtime) == [text_part(TRANSCRIPT)]


def test_native_models_forces_a_native_block_for_a_listed_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=None, model_id="vendor/audio-model")
    client = make_client(
        monkeypatch,
        {"rt": runtime},
        audio=config(native_models=frozenset({"vendor/audio-model"})),
    )

    post(client, [user(audio_part())])

    assert sent_content(runtime)[0]["type"] == "audio"


# ---------------------------------------------------------------------------
# Fallback and the short-circuit
# ---------------------------------------------------------------------------


def test_audio_only_with_nothing_to_process_it_answers_the_fallback_without_a_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime}, audio=config())

    response = post(client, [user(audio_part())])

    assert response.status_code == 200
    body = response.json()
    assert body["choices"][0]["message"] == {"role": "assistant", "content": FALLBACK}
    assert body["choices"][0]["finish_reason"] == "stop"
    assert body["usage"] == {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    assert body["model"] == "rt"
    runtime.run_turn_with_usage.assert_not_called()


def test_the_short_circuit_enters_no_admission_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime}, audio=config())
    limiter = MagicMock()
    client.app.state.turn_admission_limiter = limiter  # type: ignore[attr-defined]

    response = post(client, [user(audio_part())])

    assert response.status_code == 200
    limiter.slot.assert_not_called()


def test_mixed_text_and_failed_audio_runs_the_turn_with_the_fallback_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime}, audio=config())

    response = post(client, [user(text_part("see attached"), audio_part())])

    assert response.status_code == 200
    assert sent_content(runtime) == [text_part("see attached"), text_part(FALLBACK)]


def test_only_the_latest_user_message_decides_the_short_circuit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime}, audio=config())

    post(
        client,
        [
            user(audio_part()),
            {"role": "assistant", "content": "earlier reply"},
            user(text_part("and now text")),
        ],
    )

    runtime.run_turn_with_usage.assert_called_once()
    first = runtime.run_turn_with_usage.call_args.kwargs["messages"][0]
    assert first.content == [text_part(FALLBACK)]


# ---------------------------------------------------------------------------
# Refusals happen before any transcriber call
# ---------------------------------------------------------------------------


def test_a_mime_refusal_happens_before_the_transcriber(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    transcriber = FakeTranscriber("x")
    client = make_client(monkeypatch, {"rt": runtime}, audio=config(transcriber))

    response = post(client, [user(audio_part(fmt="aac"))])

    assert response.json()["choices"][0]["message"]["content"] == FALLBACK
    assert transcriber.calls == []


def test_a_size_refusal_happens_before_the_transcriber(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    transcriber = FakeTranscriber("x")
    client = make_client(
        monkeypatch,
        {"rt": runtime},
        audio=config(transcriber, limits=AudioLimits(max_bytes=10)),
    )

    response = post(client, [user(audio_part())])

    assert response.json()["choices"][0]["message"]["content"] == FALLBACK
    assert transcriber.calls == []
    runtime.run_turn_with_usage.assert_not_called()


# ---------------------------------------------------------------------------
# Configuration: per-runtime mapping, build-time validation, unset
# ---------------------------------------------------------------------------


def test_a_mapping_applies_per_runtime_and_leaves_others_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured = mock_runtime(accepts_audio=True)
    plain = mock_runtime(accepts_audio=True)
    client = make_client(
        monkeypatch,
        {"configured": configured, "plain": plain},
        audio={"configured": config()},
    )

    post(client, [user(audio_part())], model="configured")
    post(client, [user(audio_part())], model="plain")

    assert sent_content(configured)[0]["type"] == "audio"
    assert sent_content(plain) == [audio_part()]


def test_the_wrong_type_is_rejected_at_build() -> None:
    with pytest.raises(TypeError, match="AudioConfig"):
        create_test_app(audio="auto")
    with pytest.raises(TypeError, match="'rt'"):
        create_test_app(audio={"rt": "auto"})


@pytest.mark.asyncio
async def test_boot_refuses_audio_for_a_runtime_it_does_not_build() -> None:
    from test_deployment_execution_limits import _served_app, _served_settings

    from agents_system.main import lifespan

    app = _served_app(audio={"typo": config()})
    with (
        patch("agents_system.main.get_settings", return_value=_served_settings()),
        pytest.raises(ValueError, match="typo"),
    ):
        async with lifespan(app):
            pass


def test_without_audio_configured_input_audio_passes_through_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime})

    response = post(client, [user(text_part("hi"), audio_part())])

    assert response.status_code == 200
    assert sent_content(runtime) == [text_part("hi"), audio_part()]


# ---------------------------------------------------------------------------
# Robustness, logs, purity
# ---------------------------------------------------------------------------


def test_an_unexpected_processor_exception_degrades_to_the_fallback_never_a_500(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime}, audio=config())
    routing = client.app.state.audio  # type: ignore[attr-defined]
    processor = routing.processor_for("rt")
    processor.resolve = AsyncMock(side_effect=RuntimeError("boom with secret-token"))

    with structlog.testing.capture_logs() as logs:
        response = post(client, [user(audio_part())])

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == FALLBACK
    failed = [entry for entry in logs if entry["event"] == "adapter.audio_failed"]
    assert len(failed) == 1


def test_a_malformed_audio_part_degrades_to_the_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(monkeypatch, {"rt": runtime}, audio=config())

    response = post(
        client,
        [user(text_part("hi"), {"type": "input_audio", "input_audio": "nope"})],
    )

    assert response.status_code == 200
    assert sent_content(runtime) == [text_part("hi"), text_part(FALLBACK)]


def test_neither_the_audio_nor_the_transcript_reaches_the_logs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = mock_runtime(accepts_audio=False)
    client = make_client(
        monkeypatch,
        {"rt": runtime},
        audio=config(FakeTranscriber("my secret spoken words")),
    )

    with structlog.testing.capture_logs() as logs:
        post(client, [user(audio_part())])

    dump = json.dumps(logs, default=str)
    assert "my secret spoken words" not in dump
    assert WAV_B64 not in dump


@pytest.mark.asyncio
async def test_apply_audio_does_not_mutate_the_callers_messages() -> None:
    from agents_system.audio import AudioProcessor

    messages = [
        user(text_part("hi"), audio_part()),
        {"role": "assistant", "content": "x"},
    ]
    snapshot = copy.deepcopy(messages)
    processor = AudioProcessor(config(FakeTranscriber("hello")))

    applied = await apply_audio(
        messages, processor, model_id="m", model_accepts_audio=False
    )

    assert messages == snapshot
    assert applied.messages is not messages
    assert applied.messages[0]["content"][1] == text_part(
        "[Voice message, transcribed automatically]: hello"
    )
    assert applied.all_audio_failed is False


@pytest.mark.asyncio
async def test_apply_audio_leaves_string_content_and_other_parts_alone() -> None:
    from agents_system.audio import AudioProcessor

    image = {"type": "image_url", "image_url": {"url": "http://x/y.png"}}
    messages = [
        {"role": "user", "content": "plain"},
        {"role": "system", "content": [audio_part()]},
        user(image),
    ]
    processor = AudioProcessor(config())

    applied = await apply_audio(
        messages, processor, model_id="m", model_accepts_audio=False
    )

    assert applied.messages == messages
    assert applied.all_audio_failed is False


# ---------------------------------------------------------------------------
# AgentRuntime.accepts_audio and an end-to-end native turn
# ---------------------------------------------------------------------------


class _RecordingModel(FakeMessagesListChatModel):
    seen: ClassVar[list[list[BaseMessage]]] = []

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> _RecordingModel:  # type: ignore[override]
        return self

    def _generate(
        self, messages: list[BaseMessage], *args: Any, **kwargs: Any
    ) -> ChatResult:
        self.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def _agent_runtime(model: Any) -> AgentRuntime:
    definition = AgentDefinition(
        role_name="sales-agent",
        version="1.0",
        deployment=None,
        system_prompt="You are a helpful assistant.",
        tools=(),
        skills=(),
        context={},
        permissions=(),
        autonomy="supervised",
        escalation_rules={},
        delegation_policy={},
        memory_policy={},
        audit_policy={},
        execution_limits=None,
    )
    equipped = EquippedRuntime(
        definition=definition,
        system_prompt="You are a helpful assistant.",
        tools=(),
        denied_tools=(),
        skills=(),
    )
    return AgentRuntime(equipped, model)


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        ({"audio_inputs": True}, True),
        ({"audio_inputs": False}, False),
        ({"text_inputs": True}, None),
        (None, None),
    ],
)
def test_agent_runtime_accepts_audio_reads_the_model_profile(
    profile: dict[str, Any] | None, expected: bool | None
) -> None:
    model = _RecordingModel(responses=[AIMessage(content="ok")], profile=profile)

    runtime = _agent_runtime(model)

    assert runtime.accepts_audio is expected


def test_agent_runtime_exposes_the_provider_model_id() -> None:
    model = _RecordingModel(responses=[AIMessage(content="ok")])

    assert isinstance(_agent_runtime(model).model_id, str)


def test_a_real_runtime_with_an_audio_model_receives_the_native_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _RecordingModel(
        responses=[AIMessage(content="heard you")], profile={"audio_inputs": True}
    )
    _RecordingModel.seen = []
    client = make_client(monkeypatch, {"rt": _agent_runtime(model)}, audio=config())

    response = post(client, [user(audio_part())])

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "heard you"
    human = _RecordingModel.seen[0][-1]
    assert human.content == [
        {"type": "audio", "base64": WAV_B64, "mime_type": "audio/wav"}
    ]

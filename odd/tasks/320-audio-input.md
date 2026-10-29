# 320 — Audio input: native when the model supports it, a configurable transcriber otherwise

Issue: #320 — Audio input for every entry point: native audio when the model supports it, a configurable transcriber otherwise.
Branch: `feat/320-audio-input`, from main (98aa9e8).

## Objective

A channel-agnostic audio module decides what the model receives for an audio input. If the model accepts audio, it receives a native LangChain audio block. Otherwise it receives a transcript from a separate speech-to-text model. When neither works, it receives a fallback text, never a silent drop. The OpenAI-compatible adapter is the first consumer, for `input_audio` content parts. With nothing configured, behavior is exactly today's.

## Why

Today no entry point can take audio:
- WhatsApp drops every non-text message.
- The adapter forwards `input_audio` unchanged, so it works only if the model happens to accept it, with no limits and no fallback.

The owner asked for a native, configurable and parameterizable audio module (2026-10-27), and this slice starts it (2026-10-29).

## Scope (authorized by the owner on 2026-10-29, "arranca con el modulo de audio")

- The core module `src/agents_system/audio/`, with no FastAPI import:
  - the `Transcriber` port and `Transcript`;
  - `AudioConfig` (mode `auto|native|transcribe|off`, limits, fallback text, transcript template);
  - the reference `OpenAICompatibleTranscriber` over `/v1/audio/transcriptions`, on an injected `httpx.AsyncClient`;
  - `FakeTranscriber`;
  - `AudioProcessor`, which runs the checks first and then picks a path.
- The adapter consumer, for `input_audio` parts:
  - registered as `create_app(audio=...)`;
  - a single `AudioConfig`, or a mapping keyed by runtime id with unknown ids rejected at build;
  - `AgentRuntime.accepts_audio`, read from the model's LangChain profile.
- Offline tests (TDD), docs EN + ES, the `features.md` row (EN + ES).

Not in scope:
- channels, which wait for #210, with #206 for the WhatsApp wiring;
- folding speech-to-text cost into `TurnUsage`, a follow-up that is documented as not counted;
- an `AUDIO_*` env fallback;
- streaming (#314).

## Design decisions (from the exploration, recommendations accepted by the parent)

- `auto` uses native audio only when `model.profile["audio_inputs"] is True`. An unknown profile (common for `openai_compatible` ids) transcribes. `AudioConfig.native_models` forces native for listed model ids.
- Checks run before any decoding or model call:
  - the MIME type is checked against the allow-list;
  - the size is estimated from the base64 length, then checked exactly;
  - the duration is checked from the WAV header (stdlib). For other formats, the duration the transcriber reports is checked after the call. The docs say so.
- Failures never answer 500. A part that cannot be processed becomes the fallback text. If every content part of the latest user message is audio and none can be processed, the adapter answers the fallback text as the assistant reply and runs no turn. The sender gets it once, and no model cost is spent on a reply invented without the audio.
- A transcript replaces the audio part as text, through a configurable template that defaults to `[Voice message, transcribed automatically]: <text>`. Marker-like text inside the transcript is neutralized, so speech cannot forge the marker. The text stays untrusted user input (ADR-002 C.11/C.13), like typed text.
- The transcriber has its own timeout (`timeout_s`). The API key is referenced by environment-variable name, never held as a value in the config.
- Resent history: a small in-process LRU, keyed by the SHA-256 of the audio, avoids re-transcribing earlier turns' audio on every request.
- Raw audio is never persisted. Logs carry the MIME type, byte size, duration and path, never the audio or the transcript.

## Tasks

- [x] T1 — Core module `audio/` with tests (route: delegated writer; trigger: 2+ non-trivial files plus reading that prepares the write).
- [x] T2 — Adapter consumer, `create_app(audio=...)`, `AgentRuntime.accepts_audio`, tests, docs EN + ES and features rows (route: the same delegated writer).
- [x] T3 — Offline checks: `ruff check .`, `ruff format --check .`, `mypy src/`, `pytest -q`; forbidden-terms scan.
- [x] T4 — Live: the adapter touches the served app, so run `tests/test_live_eval_phase1.py`, `tests/test_live_smoke.py` and the composition scenarios, on Haiku.
- [ ] T5 — Native review (done, approved); push and PR with `Closes #320` only after the owner's go-ahead.

## Delivery

The forecast is about 900 authored lines across T1 and T2, so there are two work units:
- T1, the core module: slice 1;
- T2, the adapter consumer: slice 2, stacked on slice 1.

This is the same shape the owner accepted for #321/#323.

Update 2026-10-29: the assessment kept both commits under the review budget (medium risk, `under_budget`), so the native review covered the whole range `98aa9e8..00b0000` as one candidate. One PR now carries both commits, and each work unit stays a separate commit for reading.

## Acceptance criteria (from #320, adapter scope)

- With `mode=auto`, an audio-capable model receives a native audio block and another model receives a transcript. Both are tested offline with fakes.
- With no transcriber configured and a model without audio input, the sender gets the fallback text once and the turn completes.
- Limits and MIME refusals are tested before any model or transcriber call.
- Every option is configurable without editing the library.
- No behavior change when the module is not configured.
- Docs EN + ES and the `features.md` row.

## Progress

- 2026-10-29: worktree, CodeGraph index and feature document created. Exploration done (delegated, read-only).
- 2026-10-29: T1 done, route delegated writer. Added src/agents_system/audio with port, config, transcriber and processor, plus 57 offline tests. RED observed first as a collection ImportError, then GREEN. Observed: ruff check clean, ruff format check clean, mypy src clean, pytest -q 4038 passed 17 xfailed 0 failed, forbidden-terms scan clean.
- 2026-10-29: T2 done, route delegated writer. Added integration/openai_audio.py with apply_audio and build_audio_routing, AgentRuntime.accepts_audio and model_id, create_app audio argument with the adapter wiring and the short-circuit, 25 offline tests, the deployment sections and the features rows, EN + ES. RED observed first as a collection ModuleNotFoundError, then GREEN. Observed: ruff check clean, ruff format check clean, mypy src clean, pytest -q 4063 passed 17 xfailed 0 failed, forbidden-terms scan clean, no new absolute paths. Deviations: a mapping with an unknown runtime id is rejected at boot in _boot_plan like execution_limits, because runtime ids are only known there, while a wrong type is rejected at create_app. Added AudioProcessor.fallback_text to the T1 module so the adapter can answer the fallback. A format outside the MIME table maps to audio/FORMAT, which the processor refuses as unsupported_mime unless the allow-list names it.
- 2026-10-29: the parent spot-checked T1 and T2. `pytest -q tests/test_audio_*.py`: 57 passed. `pytest -q tests/test_openai_adapter_audio.py`: 25 passed. Both commits use the noreply identity and carry no attribution trailer.
- 2026-10-29: T4 done (delegated verification) on 00b0000, `claude-haiku-5-5`, `EVAL_RUNS=3`. The reference model's key answers 401, so this needs a re-run on the reference model before release. The Haiku price in `MODEL_PRICES` was assumed, so costs are indicative only. Results:
  - `tests/test_live_eval_phase1.py`: 3 passed (`check_stock` 3/3, `sql_query` 3/3);
  - `tests/test_live_smoke.py`: 2 passed;
  - `tests/test_live_eval_composition.py`: 3 passed, 11 scenarios at 3/3.
  No live scenario sends audio. The runs show no regression, and the feature itself is covered offline.
- 2026-10-29: native review of `98aa9e8..00b0000` (medium, granted by the owner): approved and acknowledged, lineage review-05ba898fc9672315, reliability lens, no correction and no findings.

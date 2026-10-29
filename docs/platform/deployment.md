# Deployment Model

The platform separates predefined role definitions from client-specific implementations through a two-layer structure. Predefined roles define the behavioral template and capability boundaries. Deployments extend and specialize those roles for a specific client context.

This separation is the resolution of open decision #5: platform IP lives in `platform/roles/`. Client-specific implementation lives in `deployments/{client}/`.

---

## Folder structure

```
platform/
  roles/
    sales-agent/          ← predefined: what a sales agent is
      role.md
      manifest.md
      policy.md
    orchestrator/
      role.md
      manifest.md
      policy.md
    data-agent/
      role.md
      manifest.md
      policy.md
    summary-agent/
      role.md
      manifest.md
      policy.md

deployments/
  acme/
    sales-agent/          ← ACME override: preventista + DeW + colloquial AR Spanish
      role.md
      manifest.md
      policy.md
      skills/
        order_extraction.md
        colloquial_matching.md
        confirm_flow.md
  other-client/
    sales-agent/          ← different override: different language, tools, policy
      role.md
      manifest.md
```

---

## Merge semantics

When the harness instantiates an agent for a deployment, it builds the final definition in two steps:

1. Load the predefined role from `platform/roles/{role-type}/`
2. Merge the client override from `deployments/{client}/{role-type}/`
3. Build the runtime from the merged definition

The override follows these rules per file:

### `role.md` override

The deployment `role.md` extends the predefined role with client-specific context:
- Adds company name, domain, language, and business vocabulary
- Adds client-specific purpose statement on top of the predefined one
- Cannot remove or contradict the predefined role's scope boundaries

### `manifest.md` override

The deployment `manifest.md` can:
- Add tools from the approved platform registry (e.g., `dew_connector`, `app_preventas_writer`)
- Declare which skills from the deployment's `skills/` folder are active
- Restrict context scope (narrower than predefined)

The deployment `manifest.md` cannot:
- Add tools not present in the platform registry
- Elevate the permission requirements of any tool
- Expand context access beyond what the predefined manifest allows

### `policy.md` override

The deployment `policy.md` can:
- Restrict autonomy level (e.g., `supervised` → `confirm`)
- Add stricter escalation rules: `escalation_rules: {inherit: true, add: [...]}` adds conditions, and its `descriptions` describe the ones it adds
- Tighten audit redaction (add `redact_keys`)
- Reduce execution limits (shorter timeouts, fewer tool calls)
- Define client-specific human-in-the-loop thresholds

The deployment `policy.md` cannot:
- Elevate autonomy level beyond the predefined role's ceiling
- Remove an escalation condition defined in the predefined policy. A plain `escalation_rules` mapping replaces the role's, so it must restate every condition; a `remove:` directive may not name an inherited one
- Reword an inherited condition's description, or change or blank the role's `escalate_to`. A plain `escalation_rules` mapping must restate `escalate_to`, since leaving it out would blank it. It need not restate the role's descriptions: a deployment describes only the conditions it adds, so the role's descriptions carry over a plain mapping too. `descriptions` must be a mapping; a `null` (a bare `descriptions:` key), a list or a string raises `DefinitionError` instead of replacing the role's descriptions
- Loosen audit redaction: set `audit_policy.capture_tool_input` to a true value the role does not have, or leave out a key the role's `redact_keys` lists. A plain `audit_policy` mapping replaces the role's, so it must keep them
- Increase execution limits beyond platform defaults. A `null` value counts as the platform default and is checked like any other value; a value that is not a finite, non-negative number (`NaN`, infinity, a negative value, a boolean) raises `DefinitionError`

Breaking any of these raises `DefinitionError`, naming the deployment, the field and the reason, and the runtime is not built. A policy field the deployment leaves out, or leaves empty, keeps the role's value.

### Merge directives

`permissions` takes a list (the subset the deployment keeps), `inherit`, `{inherit: true, add: [...], remove: [...]}` or `{override: [...]}`. A policy mapping (`escalation_rules`, `delegation_policy`, `memory_policy`, `audit_policy`) is either a plain mapping, which replaces the role's, or `{inherit: true, ...}`, which keeps the role's keys and overlays its own. Only `escalation_rules` takes `add`/`remove`, which edit its `conditions`.

A directive the loader does not recognise raises `DefinitionError`: `{remove: [...]}` without `inherit: true`, a mistyped key, `inherit: 'yes'`, `inherit` mixed with `override`, or `add`/`remove` on a policy mapping other than `escalation_rules`. Such a directive used to resolve to the role's full set, so a permission the deployment meant to remove was kept. The same rule applies to predefined roles and custom agents (`docs/platform/role.md`).

### `skills/`

Skills are behavioral prompt modules that shape how the agent reasons about domain-specific tasks — they encode client vocabulary, business rules, and interaction patterns. Skill content resolves from three sources, checked in this order:

1. **Inline Python content** — a custom agent built with `Agent(skill_contents={...})` (or `Agent.from_folder(path, skill_contents={...})`) supplies skill content directly, with no file read.
2. **The custom agent's own folder** — `Agent.from_folder(path)`'s own `skills/<name>.md`, for a custom agent that ships its own default skill content.
3. **The deployment** — `deployments/{client}/{role}/skills/<name>.md`. This is the **only** source a predefined platform role ever resolves skills from; a predefined role has no folder or inline source of its own.

A declared skill that resolves from none of the three sources fails loud (`FactoryError`). A custom agent may combine its own two sources — e.g. ship a folder default and let an inline override (source 1) replace one skill by name. The deployment source is exclusively a predefined-role mechanism: pairing a `client` deployment override with a folder- or inline-sourced agent (any `Agent`/`Agent.from_folder` locator) raises `DefinitionError` at resolve time, since a custom agent has no deployment tree to look one up in.

Both file sources are contained: a skill file must resolve, after `..` and symlinks, inside its own `skills/` folder and inside that folder's root (the importer root for source 2, the deployments root for source 3). A skill or role name with `..` in it, or a symlink leading out, is treated as not found. See `role.md`, "Importer folders stay inside their root".

---

## Permission invariant

> A deployment can only restrict or specialize. It can never elevate.

The predefined role defines the maximum capability surface. No deployment override can exceed it. The Capability Injector enforces this at injection time: if a deployment manifest requests a tool or permission not present in the predefined role's allowed surface, the injection fails and the runtime is not created.

---

## The harness merge algorithm

```
function build_runtime(client, role_type, user_identity):
  generic = load_folder("platform/roles/{role_type}/")
  override = load_folder("deployments/{client}/{role_type}/")  # may not exist

  if override is None:
    definition = generic
  else:
    definition = merge(generic, override)
    assert definition.permissions ⊆ generic.permissions  # invariant
    assert definition.autonomy_level ≤ generic.autonomy_level  # invariant
    assert generic.escalation_conditions ⊆ definition.escalation_conditions  # invariant
    assert definition.audit_redaction ⊇ generic.audit_redaction  # invariant

  return AgentFactory.build(definition, user_identity)
```

If no deployment override exists for a given client and role, the platform uses the predefined definition as-is. This allows gradual specialization — a client can start with the predefined role and add overrides incrementally. This is `resolve()`/`load_override()`'s own behavior when called directly (a library caller with no client of its own); `create_app`'s boot path is stricter whenever a client is named explicitly — see the `clients` bullet below.

---

## Example: ACME sales-agent

### `platform/roles/sales-agent/role.md` (predefined)
```
name: sales-agent
purpose: >
  Assist customers in placing orders through a conversational interface.
  Understand product requests in natural language, match them against the
  available catalog, confirm the order, and persist it.
scope: order-taking, catalog-lookup, order-confirmation
```

### `deployments/acme/sales-agent/role.md` (override)
```
extends: platform/roles/sales-agent
company: a regional beverage distributor
language: es-AR (Rioplatense Spanish)
domain: beer and beverage distribution — Argentina
vocabulary:
  - "la rubia" → BrandA
  - "cajón" → case of 24 units
  - "preventista" → field sales representative
  - "punto de venta" → retail client (kiosk, bar, restaurant)
purpose_extension: >
  Handle orders from registered retail clients (puntos de venta) via
  WhatsApp Business API. Interpret colloquial Argentine product names
  and quantities, match them against the ACME catalog using RAG, and
  persist confirmed orders to the DeW / App Preventas system.
```

---

## Serving: registering runtimes with `create_app`

An application registers what it serves when it builds the app (ADR-004). Each runtime id is the application's own choice, and it is opaque: nothing parses it for a role or a deployment.

```python
app = create_app(
    registry_factory=build_registry,
    roots=RootConfig(deployments_root=Path("deployments")),
    agents={
        "acme-sales": "sales-agent",  # a predefined role
        "triage-bot": Agent.from_folder("agents/triage-bot"),  # a custom agent
    },
    clients={"acme-sales": "acme"},  # deployments/acme/sales-agent/ narrows it
    grants={
        "acme-sales": ["read:catalog", "write:orders"],
        "triage-bot": ["read:catalog"],
    },
)
```

- **Every registered id is built at boot.** One entry that fails to resolve or equip fails the whole boot; no runtime is served while another is dropped.
- **An id** is 1-64 letters, digits, `_` or `-`, starting with a letter or digit.
- **`clients`** is valid only for a predefined role registered by name. It fails boot for an `Agent` entry, for an id `agents` does not register, without `agents`, and for a value that is not a client name (a `str` of letters, digits, `_` or `-`, starting with a letter or digit): a client names a subtractive override, and a silently ignored one would serve the agent without its narrowing. A `None` value, such as an unset environment variable, is not "no client"; leave the id out of `clients` instead. A client override needs an explicit `RootConfig(deployments_root=...)`. **A named client whose deployment override folder does not exist also fails boot** — `deployments/{client}/{role_type}/` must exist once `clients` names it; a typo'd or removed folder would otherwise silently serve the role WITHOUT its narrowing, the same widening risk a missing grant entry guards against below.
- **`grants`** is the explicit deploy-time grant, one list per registered id, and it needs `agents=` to key it against — like `clients`, it fails boot without `agents=`. Nothing is granted automatically: a registered id with no entry fails boot, and so does a bare string in place of a list or a `grants` id that `agents` does not register. Without `grants=`, `DEPLOY_GRANTS` is the source, keyed by the same ids. See `docs/architecture/permission-model.md`.
- **Channels look ids up.** `WHATSAPP_RUNTIME_ID` and every `ADAPTER_RUNTIMES` id must be a registered id, or boot fails naming it. `/v1/models` lists only the `ADAPTER_RUNTIMES` ids, never every registered one.

### Without `agents=`: `AGENT_REGISTRATIONS`

Without `agents=`, `create_app` registers the entries of the `AGENT_REGISTRATIONS` environment variable instead, and builds them through the same rules. It maps each runtime id to a predefined role, as `"{role}"` or `"{role}@{client}"`:

```bash
AGENT_REGISTRATIONS='{"acme-sales": "sales-agent@acme", "support": "sales-agent"}'
ADAPTER_RUNTIMES='["acme-sales", "support"]'
DEPLOY_GRANTS='{"acme-sales": ["read:catalog", "write:orders"], "support": ["read:catalog"]}'
```

- **A value is strict.** At most one `@`; the role and the client each match the id rule above. A malformed id or value fails boot, naming it and `AGENT_REGISTRATIONS`. `__` has no meaning anywhere: it is part of the name.
- **`"{role}@{client}"`** is that id's `clients` entry, so it needs an explicit `RootConfig(deployments_root=...)`. `"{role}"` alone means no deployment override.
- **Predefined roles, or a folder.** An environment variable cannot carry an `Agent` object; a value is a predefined-role name, or `"folder:<name>"` (below). Anything else is registered with `agents=`.
- **`agents=` wins.** When `create_app` gets `agents=`, `AGENT_REGISTRATIONS` is ignored, never merged.

### Serving an agent folder: `AGENTS_ROOT`

A value of the form `"folder:<name>"` registers the agent folder `<name>` under the directory `AGENTS_ROOT` names, for example a copy of a [reference agent](../../examples/agents/README.md):

```bash
AGENTS_ROOT=/srv/agents
AGENT_REGISTRATIONS='{"support": "folder:support-agent"}'
ADAPTER_RUNTIMES='["support"]'
DEPLOY_GRANTS='{"support": ["read:catalog"]}'
```

`AGENTS_ROOT` is the operator's setting and a registration value is not trusted, so every escape fails boot, naming the id and `AGENT_REGISTRATIONS`:

- **Unset or relative root.** A folder value with `AGENTS_ROOT` unset (the default) or not an absolute path fails closed. Without a folder value, `AGENTS_ROOT` is not read.
- **One folder name.** `<name>` is a single folder directly under the root, matching the runtime-id character rule. An absolute path, a `..` segment, a separator or an `@` fails. A folder value takes no `@{client}`: deployment overrides apply to predefined roles only.
- **No symlinks out.** The folder must exist, and once symlinks are followed it must still lie strictly inside the root. A file inside the folder that is a symlink out of it fails the load, as for any agent folder.
- **Siblings stay inside.** The root is the importer root, so a sibling `extends: ../operator-agent` inside it works, and one that leaves it fails.

The folder is held to the importer ceiling like any `Agent.from_folder`. A predefined-role name keeps working, with its deprecation warning.

### Execution limits and the timeout reply

The deployment sets each runtime's limits and the text a timed-out turn answers, keyed by the same ids as `grants`:

```python
app = create_app(
    registry_factory=build_registry,
    agents={"reports": Agent.from_folder("agents/reports")},
    grants={"reports": ["read:catalog"]},
    execution_limits={
        "reports": {"total_execution_timeout_s": 240, "tool_call_timeout_s": 60}
    },
    timeout_reply={"reports": "Esto está tardando más de lo esperado. Probá de nuevo."},
    tool_error_reply={
        "reports": "No pude completar esto porque una herramienta falló. Probá de nuevo."
    },
)
```

Without those arguments, `EXECUTION_LIMITS`, `TURN_TIMEOUT_REPLY` and `TOOL_ERROR_REPLY` are the source, with the same shape:

```bash
EXECUTION_LIMITS='{"reports": {"total_execution_timeout_s": 240, "tool_call_timeout_s": 60}}'
TURN_TIMEOUT_REPLY='{"reports": "Esto está tardando más de lo esperado. Probá de nuevo."}'
TOOL_ERROR_REPLY='{"reports": "No pude completar esto porque una herramienta falló. Probá de nuevo."}'
```

- **Only the deployment raises.** A value replaces the platform default (60 s per turn, 10 s per tool call, 20 tool calls) as that runtime's ceiling; the agent may tighten it, never exceed it.
- **The lease bounds it.** A turn must be shorter than 540 s: the 600 s outbox lease minus the 60 s `LEASE_MARGIN_S` for the reply send and the checkpointer. A turn that does not fit, a tool call longer than its turn (checked again once combined with the agent's own limits), an unknown key, or an id the boot does not build fails boot, naming the runtime. The margin also holds the checkpointer's read and save, so with a channel and a checkpointer `CHECKPOINTER_TIMEOUT_S` may be at most 20 s.
- **The reply is plain text**, at most 1000 characters, sent as given. A runtime without one answers the default English text.
- **Tool errors** *(coming in the next release)*. A tool that raises reaches the model as an error result; `max_tool_errors` (default 3, settable like the other limits) ends the turn with `tool_error_reply` once that many tool calls have raised or timed out. See [Policy: tool errors](policy.md#tool-errors).

See [Policy: execution limits](policy.md#execution-limits).

### Retrying failed messages and the failure reply

A channel message that fails in the deferred worker is retried only when the failure can go away on its own. Each retry runs the whole turn again (model calls, SQL, code execution), so a failure that repeats with the same input is not worth it.

- **Transient failures are retried** with backoff, up to `max_attempts` (default 5): provider rate limits (429), 5xx and timeouts, network and connection errors, database connection errors, `TimeoutError` and `ConnectionError`. A wrapper raised `from` one of these counts too.
- **Everything else is permanent** and runs once: an exception from a tool or the turn logic, a bad input, a security abort. (With tool errors returned to the model, what is left here is mostly bugs and aborts.)
- **The user is told once.** When a message fails for good, whether permanent or out of retries, the user receives a fallback reply through the same channel. The reply is committed with the terminal state and sent after it, so a crash in between loses the notice and never repeats it, and a failed send is audited, not retried. It is not sent when the row already holds a reply (a timed-out turn answers the timeout reply as a normal reply).
- **It is visible.** The terminal audit event `webhook_delivery_terminal_failure` carries `failure_class`, `permanent` and `fallback_reply`; `webhook_fallback_reply` records whether the notice was `delivered`. A permanent failure is logged (`webhook_worker.permanent_failure`) and counted in `outbox_permanent_failures_total{channel, exception, reason}`, with the exception **class name** only, never its message.

```python
from agents_system.services.retry_policy import OutboxRetryPolicy

app = create_app(
    ...,
    outbox_retry={
        "reports": OutboxRetryPolicy(
            max_attempts=3,
            fallback_reply="Algo salió mal con tu mensaje. Probá de nuevo.",
        ),
        # only these exceptions are retried; add include_default=True to keep the built-in list
        "billing": OutboxRetryPolicy.retrying(MyBackendUnavailable, max_attempts=4),
    },
)
```

Without an entry a runtime keeps the defaults (5 attempts, the built-in classifier, an English fallback). `is_transient` takes any predicate over the exception. The environment carries the two plain values, keyed by runtime id; a policy in `create_app` replaces them whole:

```bash
OUTBOX_MAX_ATTEMPTS='{"reports": 3}'
OUTBOX_FALLBACK_REPLY='{"reports": "Algo salió mal con tu mensaje. Probá de nuevo."}'
```

- **The reply is plain text**, at most 1000 characters, sent as given and never templated.
- **Boot fails** for a policy that names a runtime it does not build, or an invalid value, naming the runtime.
- **A crash is not covered.** A row whose worker died on its last attempt is closed at the next claim with the terminal audit event but no reply: the platform does not know the user's address there.

### Audio input on the OpenAI-compatible API

*Coming in the next release.* A caller can send voice as `input_audio` content parts (`{"type": "input_audio", "input_audio": {"data": "<base64>", "format": "wav"}}`) to `POST /v1/chat/completions`. `create_app(audio=...)` decides what the model receives for each part. Without it nothing changes: the parts reach the model exactly as sent.

```python
from agents_system.audio import AudioConfig, AudioLimits, OpenAICompatibleTranscriber

transcriber = OpenAICompatibleTranscriber(
    "https://stt.example.com/v1", "whisper-1", api_key_env="STT_API_KEY"
)
app = create_app(
    ...,
    audio=AudioConfig(mode="auto", transcriber=transcriber),
    # or per runtime id: audio={"reports": AudioConfig(...)}
)
```

A single `AudioConfig` applies to every runtime. A mapping applies to the runtime ids it names only, and an id this boot does not build refuses to boot. A wrong type fails in `create_app`.

- **Modes.** `auto` (default) sends native audio when the model is known to accept it and a transcript otherwise. `native` always sends native audio, `transcribe` always transcribes, and `off` answers every audio part with the fallback text.
- **Native versus transcript.** The model is known to accept audio when its LangChain profile says `audio_inputs: true` (`AgentRuntime.accepts_audio`). An unknown profile, which is common for OpenAI-compatible model ids, counts as "does not accept", so `auto` transcribes. `native_models` is a set of provider model ids (`AgentRuntime.model_id`) that `auto` treats as audio-capable whatever their profile says.
- **Limits.** `AudioLimits` holds the allowed MIME types, `max_bytes` (10 MiB by default) and `max_duration_s` (300 s by default). They run before any decoding or transcriber call. The size is estimated from the base64 length and then checked exactly. The duration is pre-checked for WAV only, from its header; for any other format the duration the transcriber reports is checked after the call. `format` maps to a MIME type (`wav`, `mp3`, `mp4`/`m4a`, `ogg`/`opus`, `webm`, `flac`); a format outside that table, or outside `allowed_mime_types`, is refused.
- **Fallback.** A part that cannot be processed (refused by a limit, no transcriber, a failed or empty transcription, an unexpected error) becomes `fallback_text`, never a 500. If the latest user message holds only audio and none of it could be processed, the API answers `fallback_text` as the assistant reply and runs no turn: no model cost, no admission slot, usage reported as zero, and the sender gets the text once.
- **Transcript template.** A transcript replaces the audio part as text, through `transcript_template` (default `[Voice message, transcribed automatically]: {text}`). Text in the transcript that looks like the template's prefix is removed, so speech cannot forge the marker. The transcript is untrusted user input, exactly like typed text: it gets no more trust than a user message.
- **Transcriber.** `OpenAICompatibleTranscriber` calls `/v1/audio/transcriptions` with its own `timeout_s`. The API key is named by environment variable (`api_key_env`), never held in the config.
- **Cache.** Clients resend the history on every request, so an in-process LRU keyed by the SHA-256 of the audio (`cache_size`, 128 by default, 0 disables it) avoids transcribing the same voice message again. It is per process: it is not shared between workers and is lost on restart.
- **Cost is not counted.** The speech-to-text call is not part of the response `usage`, which covers the model turn only. Counting it is a follow-up.
- **Body size.** `adapter_max_body_bytes` (`ADAPTER_MAX_BODY_BYTES`, 1 MiB by default) caps the request body, and base64 adds a third on top of the audio. Raise it to accept real audio, above `max_bytes` by that margin.
- **Privacy.** Raw audio is never persisted. Logs (`audio.resolved`, `adapter.audio_failed`) carry the MIME type, byte size, duration and failure class, never the audio or the transcript.

### Migrating from the old runtime ids

Before ADR-004, the Settings-driven boot read the role and the deployment out of the runtime id itself: `acme__sales-agent`, or `_generic__sales-agent` for no deployment. That scheme is gone. A runtime id is only a key, and a deployment still configured the old way fails boot, naming the unregistered id and pointing at `AGENT_REGISTRATIONS`. To migrate:

1. **Choose an id for each runtime.** Keeping the old string works only where it is a valid id: `acme__sales-agent` is one (now just a name), `_generic__sales-agent` is not (an id cannot start with `_`).
2. **Register it** in `AGENT_REGISTRATIONS`: what was `acme__sales-agent` becomes `"sales-agent@acme"`, what was `_generic__sales-agent` becomes `"sales-agent"`.
3. **Rename the id everywhere it is used**: `ADAPTER_RUNTIMES`, `WHATSAPP_RUNTIME_ID`, and every `DEPLOY_GRANTS` key. An old `DEPLOY_GRANTS` key is never matched to a renamed id: the runtime fails boot for lack of a grant.
4. **Update OpenAI-compatible clients** (e.g. Open WebUI): they send the id as `model`, and `/v1/models` now lists the new ids.

| Before | After |
|---|---|
| `ADAPTER_RUNTIMES='["_generic__sales-agent"]'` | `AGENT_REGISTRATIONS='{"sales": "sales-agent"}'` and `ADAPTER_RUNTIMES='["sales"]'` |
| `WHATSAPP_RUNTIME_ID=acme__sales-agent` | `AGENT_REGISTRATIONS='{"acme-sales": "sales-agent@acme"}'` and `WHATSAPP_RUNTIME_ID=acme-sales` |
| `DEPLOY_GRANTS='{"acme__sales-agent": [...]}'` | `DEPLOY_GRANTS='{"acme-sales": [...]}'` |

`MODEL_PRICES` needs no change: it is keyed by the provider model id, never by a runtime id. `agents_system.integration.openai_adapter.to_model_id` and `parse_model_id` are deleted with the scheme, with no replacement: code that imports them fails at import time. Register through `create_app(agents=...)` or `AGENT_REGISTRATIONS` instead.

---

## Memory scoping in deployments

The memory layer follows the same two-level scope:

| Scope | What it stores |
|---|---|
| `platform / {role_type}` | Predefined agent behavior learned over time across all deployments |
| `deployment / {client} / {role_type}` | Client-specific knowledge (catalog patterns, client preferences) |
| `deployment / {client} / {role_type} / {user_id}` | Individual user memory (order history, preferences, delivery notes) |

A deployment's memory is always isolated from other deployments. Cross-client memory access is never permitted.

---

## Cross-references

- Role definition schema: `docs/platform/role.md`
- Policy schema and enforcement: `docs/platform/policy.md`
- Capability injection and merge enforcement: `docs/platform/harness.md`
- Permission model and RBAC: `docs/architecture/permission-model.md`
- ACME delivery scope: `docs/delivery/acme-seller-ai.md`

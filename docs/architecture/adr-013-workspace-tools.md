# ADR-013 — Workspace tools: built-in file and command tools

**Status:** Proposed · **Date:** 2026-10-18 · **Amends:** ADR-003 (new wire names and tiers); ADR-005 §3 (the lease bound applies to channel turns only); ADR-010 §1 (a new capability) · **Issue:** none yet

## Summary

The kit ships an opt-in toolkit of five file tools:

- `read_file`, version 2;
- `write_file`;
- `edit_file`;
- `list_files`;
- `grep`.

A builder takes a workspace policy and returns their `ToolSpec`s. Nothing is registered unless the user registers it.

**Two scopes, and the tier follows the blast radius.**

- **The deployer's host root.** The tools are T3, because they touch the host's filesystem.
- **A confined per-subject workspace (ADR-012).** The tools are T2, because they touch only one user's own folder.

**Hardening.** Every access is checked on the file actually opened, not on a path string, which also closes a time-of-check gap in today's `read_file`.

**Commands.** `use_term` stays argv-only. A shell exists only inside ADR-012's box.

**Also decided here.** Web fetch is deferred, and the outbox-lease bound on turn length stops applying to turns that never pass through the outbox.

## Context

**What exists.** Two operator tools, `use_term` and `read_file`, built from one deployer `TerminalPolicy(root, allowed_commands, sandbox)` by `build_operator_tool_specs` (`src/agents_system/connectors/operator.py:141`, `:959`). Both are T3, with `always_revalidate`; `read_file` requires `read:files`, which `ReadFiles(Read)` escalates to T3 (`src/agents_system/permissions/builtins.py:69`).

**`read_file` today** (`build_file_reader_connector`, `operator.py:829-907`):

- **Bounds.** It resolves the path, checks `candidate.is_relative_to(root)` (`:857`), reads off the event loop (`:893`), caps the read at `max_output_bytes`, 8,192 by default (`:176`), and decodes with `errors="replace"` (`:903`).
- **Missing features.** No offset or line range, and no binary detection.
- **A time-of-check gap.** The check runs on the resolved path, but the file is opened later by path (`_read_bounded`, `:834-837`). A symlink swapped in between is followed.

**What is missing.**

- No tool writes, edits, lists or searches files.
- No tool fetches a URL, and nothing guards against server-side request forgery.
- Command tools run in a fresh temporary directory per call (`src/agents_system/connectors/command_tools.py:198`). Nothing persists between calls.
- Nothing is registered by default; the user registers every `ToolSpec`.

**Limits are sized for chat.** The platform defaults are 10 s per tool call, 60 s per turn and 20 tool calls (`src/agents_system/harness/loader.py:171-174`). A deployment may raise them (#278), but every turn must still fit the outbox lease:

- **The bound.** `total_execution_timeout_s + 60 < 600` (`check_turn_fits_lease`, `src/agents_system/execution_limits.py:64-75`).
- **Where it is checked.** `validate_execution_limits` and `check_effective_limits` apply it (`:111`, `:169-170`), and `AgentRuntime.__init__` runs both on every runtime (`src/agents_system/agent/graph.py:1366-1387`), including library and API runtimes that never touch the outbox.
- **The channel check already exists.** `create_app` checks the lease separately for every channel-bound runtime (`src/agents_system/main.py:1500`).

**Package layout.** Tools live under `connectors/` (`operator.py`, `command_tools.py`, `report_connector.py`). There is no `tools` package.

## Decision

### D1 — The toolkit

- **Where it lives.** A module `agents_system.connectors.workspace`, with `build_workspace_tool_specs(policy)` returning the five `ToolSpec`s, mirroring `build_operator_tool_specs`.
- **Nothing is auto-registered.**
- **`read_file` is shared.** Version 2 replaces the connector behind the operator `read_file`. Its new inputs are optional, so existing callers keep working.

| Tool | Inputs | Behavior |
|---|---|---|
| `read_file` v2 | `path`, `offset` (line, from 1), `limit` (lines) | Refuses binary files: a NUL byte in the first 8 KiB gives `binary_file`, with the size. Returns the lines, the line range, `size_bytes` and whether more follows. The byte cap stays. Strict UTF-8 is tried first; `errors="replace"` stays as the fallback, and the result is flagged |
| `write_file` | `path`, `content`, `create_dirs` (default false) | Writes atomically: a temporary file in the same directory, `fsync`, then `os.replace`. Size-capped. Refuses a directory or a non-regular target |
| `edit_file` | `path`, `old_string`, `new_string`, `replace_all` (default false) | Exact match only. Zero matches give `no_match`, and more than one without `replace_all` gives `ambiguous_match` with the count. UTF-8 only; refuses binary files. Written atomically; the result is size-capped |
| `list_files` | `path`, `pattern` (glob) | Bounded entries and depth. Returns name, type and size, and a truncation flag. Never follows a symlink out of the root |
| `grep` | `pattern` (Python regex), `path`, `glob`, `ignore_case` | Bounded matches, bytes and per-file size; skips binary files; long lines are truncated. The search runs in a child process killed at the tool timeout, so a catastrophic pattern costs one process and the timeout, never the event loop |

### D2 — Two scopes; the tier follows the blast radius

| Scope | Root | Read, list, grep | Write, edit | Who may hold it |
|---|---|---|---|---|
| Host root | The deployer's root, today's `TerminalPolicy.root` | `read:files` (T3, exists) | `write:files`, new: a `WriteFiles(Write)` escalated to T3, the way `ReadFiles` escalates | Trusted agents only: R4 bars T3 from `untrusted_input` (ADR-003) |
| Confined workspace | The subject's ADR-012 workspace, from the scope handle | `read:workspace`, new: a `Read` subclass escalated to T2 | `write:workspace`, new: a `Write` subclass at T2 | Any agent the deployment grants, `untrusted_input` included; see below |

- **The workspace tools are subject-scoped.** A turn with no subject is refused.
- **They execute nothing.** They read and write one user's own folder, like per-user memory (`read:user_memory` and `write:user_memory` are T0 and T2; `builtins.py:141`, `:149`). So R4 does not bar them, and their availability to `untrusted_input` agents does not depend on ADR-012's D2 decision: that decision governs code execution only.
- **Their output is data.** File contents returned from either scope enter the turn as untrusted data once #259 lands.
- **How grants cover them** (ADR-003 R3):
  - an escalated permission needs an explicit grant: `read:workspace`, `read:files` and `write:files`;
  - a same-tier `Write` family grant covers `write:workspace`, as it covers every T2 `write:*` today.

### D3 — In-process, hardened

- **Check the opened file, not the path.**
  - Resolve the path.
  - Open it with `O_NOFOLLOW | O_CLOEXEC`.
  - Re-check the real path of the opened descriptor (`/proc/self/fd/N` on Linux) against the root, and `fstat` that it is a regular file.
  - Read through that descriptor only.

  This closes the time-of-check gap, and `read_file` v1 gets the same fix.
- **Writes are checked the same way.** A write goes through a directory descriptor verified the same way, with `os.replace(..., src_dir_fd=, dst_dir_fd=)`. A component swapped mid-call cannot redirect it.
- **Concurrent writes.**
  - **In one process.** A per-path `asyncio` lock serializes write and edit calls.
  - **Across processes.** Workers write atomically, so the last writer wins without corruption.
  - **Lost edits.** `edit_file` re-checks the file's size and modification time before replacing it, and refuses with `conflict` if they changed.
- **Limits.** Every limit (bytes read, lines, write size, list entries, grep matches and bytes) is deployment-configurable, up to a hard cap in code.
- **No new dependency.** No ripgrep binary and no third-party regex engine.

### D4 — Commands

- **`use_term` is unchanged.** It stays argv-only, from an exact-name allowlist, inside the sandbox.
- **No shell on the host root.** There is no `bash -c` tool there.
- **A shell exists only inside ADR-012's box,** as `run_shell` on a confined workspace.

### D5 — Web fetch, deferred

- **What it will be.** A later phase adds an opt-in `web_fetch` tool with:
  - its own permission family;
  - a deployer egress allowlist of hosts;
  - an SSRF guard, which:
    - resolves the name once and connects only to that address;
    - refuses private, loopback, link-local and metadata ranges, including after every redirect;
    - limits redirects to http and https;
    - caps size and time;
  - output as an untrusted-data block.
- **It needs its own ADR item.** That item names the family and its tier.

> **Owner decision (open):** the tier of web fetch.
>
> - **T1.** A fetch is a read.
> - **T2.** A URL carries data out, so a fetch is also an exfiltration channel.
>
> **Recommendation:** T2, revalidated at call time like every T2 tool.

### D6 — Long-running work

- **Coding agents need higher limits** than the chat defaults: minutes per tool call, and turns of tens of minutes. The deployment raises them (#278).
- **The lease bound becomes a channel rule.**
  - **What stops.** `AgentRuntime` and `build_runtime` no longer apply `check_turn_fits_lease` to every runtime.
  - **What stays.** `create_app` keeps applying it to every runtime bound to a channel (`main.py:1500`).
  - **What library, CLI and adapter runtimes get instead.** A separate, deployment-configurable `max_turn_timeout_s` ceiling. It defaults to today's 540 s, so nothing changes until a deployment raises it.
- **The adapter.** HTTP clients and proxies time out long requests. A turn above a few minutes through the OpenAI-compatible adapter needs SSE streaming (#314) to stay connected; the docs say so.
- **The ADR-005 amendment.** This amends ADR-005 §3, whose execution limits assumed one bound for every turn.

### D7 — Evals

- **A new capability.** A `workspace` capability joins ADR-010's capability suite: the model reads a line range, edits one exact span, lists and searches, and reports a refusal. Its fixture agent uses a temporary root.
- **Mechanism cases.** Path escape, a symlink swapped between check and open, binary refusal, size caps, an ambiguous edit, and a catastrophic regex.
- **Live scenarios.** At least one per tool, each with a complete request (ADR-010 §1).
- **Optional reference agent.** A `coding-agent` in `examples/agents/` that extends `operator-agent` and equips the host-root tools, with composition scenarios.

## Consequences

- **Agents can now change files**, not only read them, under a T3 grant on the host and a T2 grant in a confined workspace.
- **`read_file` changes behavior in two ways:**
  - it refuses binary files instead of returning replacement characters;
  - it refuses a path whose opened file falls outside the root, even when a string check passed.
- **Longer turns are possible** for every runtime not bound to a channel. A channel turn keeps the lease bound.
- **New wire names** join ADR-003's registry: `write:files` (T3), `read:workspace` (T2) and `write:workspace` (T2).
- **Web fetch waits** for its own decision.

## Alternatives considered

- **A `bash -c` tool on the host root.** Rejected: one injected instruction would reach the host with the service's privileges. ADR-012's box is the only place a shell is acceptable.
- **Running file tools inside the sandbox.** Rejected for phase 1: in-process access with descriptor checks is faster and testable everywhere. The sandbox is for code the model writes, not for fixed operations the kit implements.
- **A ripgrep dependency for `grep`.** Rejected: the core gains no binary dependency, and a child Python process gives the same kill-on-timeout safety.
- **One permission for all file access.** Rejected: reading and writing differ in blast radius, and the scopes differ by orders of magnitude.

## Delivery

| Phase | Scope | Proves |
|---|---|---|
| 1 | The hardened access core and `read_file` v2, which fixes v1 | Mechanism cases; the developer-agent composition run (it equips `read_file`) |
| 2 | `write_file`, `edit_file` and `write:files` (T3) | Offline tests; capability scenarios |
| 3 | `list_files` and `grep` | Offline tests, including the catastrophic regex; capability scenarios |
| 4 | D6, the lease bound for channel turns only | Limit tests; the runtime and capability live runs |
| 5 | The workspace scope (`read:workspace`, `write:workspace`) over ADR-012 workspaces | Two-subject isolation tests; capability scenarios |
| Later | Web fetch (D5) | Its own ADR item |

The work items are in the [agent capabilities plan](../delivery/agent-capabilities-plan.md).

# Agent capabilities plan — CLI, sub-agents, swarms and basic tools

Status: proposed, 2026-10-18. Starts once the owner accepts the ADRs it builds on. Revised 2026-10-20: Wave 1 follows #317, the pull request that builds the CLI for #312.

This plan covers how four features get built: a CLI, sub-agents, swarms and basic tools. It sets their order, their slices, and what "done" means for each slice.

**The decisions live in five ADRs.** Each is Proposed until the owner accepts it:

| ADR | Decides |
|---|---|
| [ADR-015](../architecture/adr-015-command-line-interface.md) | The command-line interface |
| [ADR-013](../architecture/adr-013-workspace-tools.md) | The built-in file tools |
| [ADR-006](../architecture/adr-006-agent-delegation.md) | Sub-agents |
| [ADR-012](../architecture/adr-012-confined-code-execution.md) | Confined code execution and per-subject workspaces |
| [ADR-014](../architecture/adr-014-agent-swarms.md) | Swarms |

**Which document wins.**

- **The plan.** This document.
- **The contract.** Each work item's GitHub issue.
- **The rules.** The Definition of done in `AGENTS.md` and [engineering-workflow.md](engineering-workflow.md). Where this plan disagrees with them, they win and this plan is wrong.

## Principles

- **The issue is the spec.** Each work item below becomes one issue that states the problem, the acceptance criteria, the tests and the dependencies. Work starts only on an issue that meets the Definition of Ready.
- **Small slices.** An item is sized for about 100 tool calls and about 400 authored changed lines. This is a planning heuristic, not a cap. An item that is clearly larger is split before it starts, and one that runs over says why in its pull request.
- **Models by kind of work.** Implementation agents run on Sonnet. Design work runs on Opus: amending an ADR, or resolving a gap the issue did not foresee.
- **One issue, one branch, one pull request,** with `Closes #NN`. Branch names carry the issue number.
- **Security items get an independent review.** That covers sandbox, permission, taint and grant changes, as in Wave 1 of the [ADR-002 execution plan](adr-002-execution-plan.md).
- **Done follows AGENTS.md:**
  - offline checks (`ruff check .`, `ruff format --check .`, `mypy src/`, `pytest -q`);
  - the live modules its table requires, on the forced reference model;
  - docs in EN and ES, plus the features row, in the same pull request.

## Why this order

**The CLI goes first, for three reasons.**

- **It is independent and small.** It changes no runtime behavior.
- **`agents check` makes every later feature inspectable.** A delegate tool missing for lack of a grant, or a workspace tool denied for lack of a subject, shows up in one command instead of a silent denial (#310).
- **Migrations must move before new ones are written.** Waves 3 to 5 add migrations: delegation columns in audit and usage, ledger reservations. Moving the migrations into the package first (CLI-2) means those revisions are written once, in their final place.

**SSE streaming goes beside the CLI.** Both are ways to talk to an agent. SSE also keeps long adapter turns connected, which ADR-013 D6 allows.

**Workspace tools go before delegation.**

- **Children need work worth delegating.** File work is that work.
- **Nesting needs room.** A child's turn must fit inside its parent's tool call, inside the parent's turn. Under the 540 s lease bound that nesting is tight. The lease decoupling (WS-4) gives library, CLI and adapter runtimes room to nest.
- **Untrusted results need #259.** UD-1, untrusted blocks for tool output, lands in this wave because file contents and child replies both need it.

**Delegation and confined execution do not depend on each other.**

- **Delegation builds on what exists:** the ADR-011 subject and actor, untrusted blocks, and execution limits.
- **Confined execution needs new pieces:** sandbox hardening, a new store, and the owner's decision on the untrusted-input rule.
- **The order states priority only.** If two writers are free, Waves 3 and 4 can run in parallel.

**Swarms go last.**

- **They need delegation**, and an owner decision on their first use case.
- **They touch the riskiest parts:** concurrency in the tool loop, admission, pool sizing and budget overshoot.

**Web fetch goes later.** It needs its own ADR item, an SSRF guard and a tier decision.

## Current state, measured

Verified against the code on `main` at `98aa9e8`, not from memory. The CLI rows also say what #317, open, changes.

| Property | State | Where |
|---|---|---|
| CLI | **None on `main`.** No `[project.scripts]`, no `__main__.py`. #317 adds `agents` with `check`, `chat`, `serve`, `db upgrade` and `db current` | `pyproject.toml`; on #317, `src/agents_system/cli/` |
| Logging outside the server | **structlog's default, to stdout.** `setup_logging()` is called only by the served app. #317's CLI sends logs to stderr at ERROR; the library default is unchanged | `observability/logging.py:16`, `main.py:1852`; on #317, `cli/_common.py` |
| Migrations | **Repository root only, not in the wheel.** #317 moves them into the package | `alembic.ini:8`; `Dockerfile:39-40`; `docker-compose.prod.yml:66`; `evals/live_harness.py:564`; 12 test modules (`rg -l alembic tests` at `98aa9e8`); on #317, `src/agents_system/migrations/versions/` |
| Explaining a tool surface | **Partial.** Denials come back as `(name, reason)`, but an unknown tool raises. #317 adds `explain_denial` for registered tools | `harness/injector.py:155`, `:191` |
| Streaming | **None.** `stream: true` gets HTTP 400 | `integration/openai_adapter.py:258-259` (#314) |
| Delegation | **Declared only.** The policy and depth are parsed and never read | `agent/spec.py:281`; `harness/loader.py:178`; `agent/graph.py:113-114` |
| `spawn:*` | **A T2 family with three wire names and no consumer** | `permissions/builtins.py:49`, `:152-154` |
| Child permissions | **Contradictory docs** | `permission-model.md:85-94` vs. `delegation-policy.md:71-73` vs. #170 |
| Tool calls in one step | **Sequential.** One `AsyncSession` per step; `asyncio.gather` is forbidden | `agent/graph.py:617` |
| Turn admission | **10 turns per process** | `config.py:267`; `services/admission.py:50` |
| Pool sizing | **`pool_size + max_overflow >= max_concurrent_turns + 2`** | `config.py:514-522` |
| Usage ledger | **Written at turn end** | `_record_usage`, `agent/graph.py:1917` |
| Actor kinds | **A closed set of five, with no `agent`** | `subject.py:24-25` |
| Audit correlation | **`actor` and `subject` only**, with no agent or parent id | `audit/events.py:27-28` |
| Untrusted data | **The primitive exists.** Tool output is not yet wrapped (#259) | `agent/untrusted.py:43`, `:84` |
| Default limits | **10 s per tool call, 60 s per turn, 20 calls** | `harness/loader.py:171-174` |
| Lease bound | **Applied to every runtime**, library use included: a turn must be under 540 s | `execution_limits.py:26`, `:31`, `:64-75`; `agent/graph.py:1366-1387` |
| Channel lease check | **At boot, per channel-bound runtime** | `main.py:1500` |
| File tools | **`read_file` only.** T3, byte-capped, no offset, no binary detection, a check-then-open gap | `connectors/operator.py:829-907`, `:857`, `:834-837` |
| Command execution | **`use_term`: argv only, an allowlist, bwrap `--unshare-all --clearenv`, `prlimit`** | `connectors/operator.py:357`, `:386`, `:411`, `:440` |
| Command-tool directories | **A fresh temporary directory per call** | `connectors/command_tools.py:198` |
| Sandbox hardening | **Open:** a nested user namespace (#286); bind resolution, `/proc` and `/sys` (#244) | — |
| Write, edit, list, grep, web fetch | **None** | — |
| Per-subject workspaces | **None.** The subject data registry exists | `subject_data.py:42`, `:86` |
| Approval checkpoint | **None** | — |

## Owner decisions needed before work starts

Each ADR must be accepted before its wave starts. Within the ADRs, these decisions are open:

| # | Decision | ADR | Blocks | Options | Recommendation |
|---|---|---|---|---|---|
| 1 | Where a child's permissions come from | ADR-006 D3 | DEL-1 | A: child ⊆ parent's grants. B: child ceiling ∩ the deployment's grant for the child | **B.** Specialist children stay least-privileged; the parent never widens them |
| 2 | Which caps a child's spend counts against | ADR-006 D6 | DEL-4, SW-3 | A: the child's caps only. B: the root's caps cover the tree, plus each child's own | **B.** The cap a deployer reasons about is the root agent's |
| 3 | May an `untrusted_input` agent hold confined execution | ADR-012 D2 | CE-4 | A: keep C.11 absolute. B: allow the confined profile | **B.** No secrets, no network, only the current user's workspace, audited |
| 4 | An approval checkpoint for untrusted confined runs | ADR-012 D2, D6 | Only an optional later item | Require it, or not | **Not in phase 1.** Decide after CE-4 runs |
| 5 | The tier of web fetch | ADR-013 D5 | WF-1 | T1 or T2 | **T2.** A URL is an exfiltration channel |
| 6 | The swarm's first use case | ADR-014 D8 | SW-5, and the orchestrator's prompt rules | Parallel reports over `data-agent`; multi-source research; parallel file review | **Parallel reports over `data-agent`.** It runs on today's backends and is deterministic to grade |

## Live-test sets

`AGENTS.md` decides which live modules a change runs. Every behavior-changing item names its sets below, run with the reference model forced as `AGENTS.md` shows. A pull request reports pass rates per scenario.

| Set | `AGENTS.md` row | Modules |
|---|---|---|
| **RT** | "The runtime, the graph, the interceptor, the permission model, limits, audit or the sandbox" | `tests/test_mechanism_suite.py` (in `pytest -q`), every behavior capability scenario (`tests/test_live_eval_capabilities.py`), `tests/test_live_eval_guardrails.py` |
| **TOOL(x)** | "A tool's description or schema, or a connector" | `tests/test_live_eval_capabilities.py -k <x>`, plus the composition scenarios of every reference agent that declares the tool |
| **REF(a)** | "A reference agent's prompt, policy or manifest" | `tests/test_live_eval_composition.py -k <a>`, plus every agent `python scripts/agents_extending.py <a>` lists |
| **APP** | "A channel, the served app or conversation memory" | The composition scenarios through the harness, `tests/test_live_eval_phase1.py`, `tests/test_live_smoke.py` |
| **API** | "The `Agent` API, `extends`, skills or the importer" | `tests/test_live_eval_phase4.py` |
| **LOAD** | "Concurrency, the webhook worker, the outbox or connection pools" | `tests/test_live_load_phase3.py` |
| **EVAL** | "The eval runner or the capability suite" | `tests/test_live_eval_capabilities.py` on the reference model, `tests/test_live_eval_folder_target.py` |
| **Exempt** | Docs-only, tests-only, CI-only, or no row applies | None; the pull request body says why |

## Waves

| Wave | Goal | Items | ADR |
|---|---|---|---|
| 1 | Talk to, inspect and migrate an installed kit | CLI-1 to CLI-7, SSE-1 | ADR-015; #314 |
| 2 | Agents that read and change files on the host; long turns outside channels | UD-1, WS-1 to WS-5 | ADR-013; #259 |
| 3 | One agent delegates to another | DEL-1 to DEL-5 | ADR-006 |
| 4 | Confined code execution per end user | CE-1 to CE-5 | ADR-012; ADR-013 D2 |
| 5 | Bounded parallel fan-out | SW-1 to SW-5 | ADR-014 |
| Later | Web fetch | WF-1 | ADR-013 D5 |

**Sizes.**

| Size | Authored changed lines |
|---|---|
| S | Under 150 |
| M | About 150 to 400 |
| L | Over 400; split before starting |

**Docs.** Every item's docs are EN plus the ES twin under the matching `docs/*_es/` directory, and its row in `docs/platform/features.md` (EN + ES) labeled "coming in the next release".

### Wave 1 — CLI and streaming

#### CLI-1 — Merge #317

- **Status:** open. #317 is built; its live scenario has not run on a real model yet.
- **Issue:** #312, through #317. **Depends on:** ADR-015 accepted. **Size:** already built.
- **Scope:** review and merge #317. It delivers CLI-2, CLI-4 except `--json` and `--strict`, CLI-5 except tool calls on stderr, CLI-7, and part of CLI-3. The old local commit `ab823a7` is superseded and will not be pushed.
- **Gate:**
  - `tests/test_live_cli_chat.py` passes on the reference model, with the observed result in the PR body;
  - the PR body meets AGENTS.md's definition of done. That includes the live sets for what #317 touches beyond the CLI: APP, because the served app's reference registry moves to `connectors/reference_registry.py` and the live harness migrates through the new path, and RT, because the injector gains `explain_denial`.
- **Offline:** what #317 ships: `tests/test_cli.py` through `main([...])`, `tests/test_harness_injector.py`, `tests/test_cli_db_integration.py` in the `cli-db-migration` CI job, and the wheel smoke.
- **Live:** `tests/test_live_cli_chat.py`, plus APP and RT as above.
- **Docs:** shipped in #317 (see CLI-7).

#### CLI-2 — Migrations in the package; `agents db upgrade` and `agents db current`

- **Status:** delivered by #317; it lands with CLI-1.
- **Issue:** #312 (T2). **Depends on:** CLI-1. **Size:** M. The moved revisions are renames.
- **Scope:** ADR-015 D6. Move `alembic/` to `src/agents_system/migrations/`. Point the root `alembic.ini` at it. Add `db upgrade` and `db current`, with `--database-url`. Update `Dockerfile:39-40`, `docker-compose.prod.yml:66`, `evals/live_harness.py:564`, every test that names `alembic/`, and the EN and ES docs that do.
- **Accept:**
  - an installed wheel migrates an empty database;
  - `alembic upgrade head` from a clone still works;
  - the Docker image migrates;
  - without the `postgres` extra, the command exits 1 with the missing-extra message.
- **Offline:** unit tests for config building and flags; a Postgres integration test of `db upgrade` and `db current` from the packaged scripts.
- **Live:** APP, because the live harness migrates through the new path.
- **Docs:** `docs/platform/cli.md`, `docs/operations/deployment.md`, `docs/platform/audit.md`, `docs/platform/conversation-memory.md`.

#### CLI-3 — One public function explains a tool surface

- **Status:** partly delivered by #317. `injector.explain_denial` exists; "not in registry" in the harness is left.
- **Issue:** #310 (the function and its warning); #312 consumes it. **Depends on:** ADR-015 accepted, CLI-1. **Size:** M.
- **Scope:** ADR-015 D7. `explain_tool_surface(definition, registry, granted)` in the harness, built on #317's `explain_denial`, with one decision per declared tool:
  - each reason enumerated, "not in registry" included;
  - `resolve_tool_surface` reimplemented on top of it;
  - #310's warning uses the same reasons.
- **Accept:**
  - one implementation of the rules;
  - every reason covered by a test;
  - `resolve_tool_surface` behaves as before (it still raises at build for an unknown tool).
- **Offline:** table-driven tests per reason; the existing injector and Layer-1 tests stay green.
- **Live:** RT. Layer 1 is the build-time permission barrier.
- **Docs:** `docs/platform/library-usage.md` (the public function), `docs/platform/interceptor.md` (the denial reasons).

#### CLI-4 — `agents check`

- **Status:** delivered by #317, except `--json` and `--strict`, which move to CLI-6.
- **Issue:** #312 (T3). **Depends on:** CLI-1, CLI-3. **Size:** M.
- **Scope:** ADR-015 D7. Resolve a folder or a name, and print:
  - the `extends` chain;
  - permissions;
  - equipped and denied tools, with their reasons;
  - limits;
  - the memory policy.

  Flags: `--grant` and `--registry`; `--strict` and `--json` (`agents-system.check/v1`) with CLI-6. Exit codes: 0 when the report renders, denials included; 3 with `--strict` on any denial; 1 for an unresolved agent; 2 for a usage error, such as a missing agent argument.
- **Accept:** output for an equipped tool and for each denial reason; exit codes 0, 1 and 2 are tested (#317); exit code 3 and the JSON schema are tested with CLI-6.
- **Offline:** unit tests through `main([...])`; the wheel smoke runs `agents check` on a copy of the reference `sales-agent`.
- **Live:** Exempt. It is a read-only command over CLI-3, and no row applies.
- **Docs:** `docs/platform/cli.md`.

#### CLI-5 — `agents chat`

- **Status:** delivered by #317, except tool calls on stderr, which move to CLI-6.
- **Issue:** #312 (T4). **Depends on:** CLI-1. **Size:** M.
- **Scope:** ADR-015 D8.
  - **The loop:** an interactive loop that keeps the full history, shows tool calls on stderr and prints the reply's text. #317 shows the tool calls on stdout.
  - **Flags:** `--provider`, `--model`, `--grant` and `--registry`.
  - **The model:** `--provider`, then the agent's declared model, then `ADAPTER_PROVIDER`.
  - **The reply's text:** LangChain's `AIMessage.text`. The adapter's `_extract_assistant_text` stays where it is.
- **Accept:** a scripted model's history is kept across turns, tool calls included; the reply is printed as text.
- **Offline:** a scripted model; `exit`, `quit` and end-of-file.
- **Live:** `tests/test_live_cli_chat.py`, where `agents chat` answers one turn that needs a tool on the reference model. It runs as CLI-1's gate.
- **Docs:** `docs/platform/cli.md` (#317). The "Command line" row of the live-coverage matrix is left for CLI-6.

#### CLI-6 — The CLI follow-up

- **Status:** not started.
- **Issue:** new. **Depends on:** CLI-1. **Size:** M.
- **Scope:** what #317 leaves of ADR-015.
  - `agents ask` (D9): one stateless turn; the reply on stdout; the same flags as `chat`; exit 4 when the turn ends on tool errors or a timeout (D2).
  - `--json` for `check` and `ask` (D3), with the schemas `agents-system.check/v1` and `agents-system.ask/v1`. The `ask` document holds the reply, the tool calls, the usage and how the turn ended, in `ended`.
  - `check --strict` (D2, D7): exit 3 on any denied declared tool.
  - `--env-file` (D5). `chat`'s direct read of `.env` goes through the same precedence order.
  - Tool calls and their results on stderr in `chat` (D8).
  - Golden help tests, and subprocess tests of `agents`, `agents-system` and `python -m agents_system` (D11).
- **Accept:**
  - `ask` exits 0 when `ended` is `answered` or `limit_reached`, 4 when it is `tool_errors` or `timed_out`, and 1 on a runtime error, with one test per ending;
  - both JSON documents validate against their schemas;
  - `check --strict` exits 3 on a denial, and plain `check` still exits 0;
  - `--env-file` replaces the implicit `.env`, and no output prints a secret;
  - `chat`'s stdout carries no tool call;
  - the three entry points give the same exit codes and the same stdout and stderr split, 3, 4 and 130 included.
- **Offline:** a scripted model; schema tests; golden help texts; subprocess tests of the three entry points.
- **Live:**
  - an `ask` scenario: one turn that needs a tool, on the reference model;
  - a re-run of `tests/test_live_cli_chat.py`, because `chat`'s output streams change. The test reads tool calls from stdout today, so it moves to stderr too.
- **Docs:** `docs/platform/cli.md` EN + ES: the exit codes, `ask` with a section on calling an agent from a harness, `--json`, `--strict` and `--env-file`. The "Command line" row in `docs/platform/features.md` EN + ES. The "Command line" row of the live-coverage matrix in `docs/platform/live-eval.md` EN + ES.

#### CLI-7 — CLI docs and the wheel smoke

- **Status:** delivered by #317, except the live-coverage row, which moves to CLI-6.
  - **Delivered:**
    - the wheel smoke runs `agents --help`, `agents-system --help` and `agents check` on a copy of the reference `sales-agent` from outside the repository, and checks that the wheel carries every migration;
    - with `SMOKE_DATABASE_URL` set, the smoke also runs `agents db upgrade` and `agents db current` on a throwaway database;
    - the `cli-db-migration` CI job runs `python -m agents_system db upgrade` on an empty database from outside the checkout;
    - the README names the commands;
    - `docs/platform/cli.md` exists in EN and ES;
    - the "Command line" features row is added and the "Migrations" row updated, in EN and ES;
    - `docs/platform/library-usage.md` points to the CLI, in EN and ES.
  - **Left:**
    - the "Command line" row of the live-coverage matrix in `docs/platform/live-eval.md`;
    - the CLI page's sections for what CLI-6 adds.

    Both move to CLI-6. No CI job runs the wheel smoke; it stays a release-gate script.
- **Issue:** #312 (T5). **Depends on:** CLI-2, CLI-4. **Size:** S.
- **Scope:** `scripts/smoke-installed-wheel.sh` runs `agents --help` and `agents check` on a reference agent from outside the repository. The README quickstart names the commands.
- **Accept:** the smoke passes from a built wheel.
- **Offline:** the smoke script.
- **Live:** Exempt (docs and CI).
- **Docs:** README, `docs/platform/cli.md`, the features row "Command line".

#### SSE-1 — Stream chat completions over SSE

- **Issue:** #314. **Depends on:** none. **Size:** M.
- **Scope:** as #314 states: a turn, then a stream of chunks; keep-alive comments; usage when asked; an error event and then `[DONE]`.
- **Accept:** #314's criteria.
- **Offline:** the `openai` client with `stream=True`, and a plain SSE reader; a delayed model to test keep-alive.
- **Live:** APP. #314's live check: the same question, streamed and not, gives equivalent answers.
- **Docs:** `docs/platform/channel.md` (the OpenAI-compatible API), the features row.

### Wave 2 — Workspace tools on the host root, and long turns

#### UD-1 — Untrusted-data blocks for tool output

- **Issue:** #259 (the tool-output part; media transcripts stay in the issue). **Depends on:** none. **Size:** M.
- **Scope:** #259's quarantine pattern, with per-tool size caps. A tool's output enters the turn as an untrusted-data block with source `tool:<name>`, rendered with the existing boundary (`agent/untrusted.py:84`). Whether every tool is wrapped, or only the ones that opt in, is for the issue to decide, for example through a `ToolSpec` field.
- **Accept:** a planted instruction in a wrapped tool's output stays inside a block; the cap holds; tools that are not wrapped are unchanged.
- **Offline:** rendering and cap tests; a mechanism case with planted text.
- **Live:** RT, and the "Untrusted-input resistance" capability scenarios.
- **Docs:** `docs/platform/end-user-scope.md` (untrusted data), `docs/platform/tool.md`.

#### WS-1 — Hardened file access and `read_file` v2

- **Issue:** new. **Depends on:** ADR-013 accepted. **Size:** M.
- **Scope:**
  - ADR-013 D3's access core: open with `O_NOFOLLOW`, re-check the descriptor's real path, `fstat`.
  - `read_file` v2: `offset` and `limit` in lines, binary refusal, `size_bytes`, the byte cap kept.
  - The operator `read_file` moves onto it, which fixes v1's check-then-open gap.
- **Accept:** a symlink swapped between check and open is refused; binary files are refused; v1's calls (`path` only) still work.
- **Offline:** mechanism cases for path escape, the swap, a binary file and the caps.
- **Live:** RT (the sandbox and permission surface), TOOL(`read_file`), and REF(`developer_agent`) (it equips `read_file`; needs `bwrap`).
- **Docs:** a new `docs/platform/workspace-tools.md`; `docs/platform/tool.md`; the features row "Operator tools".

#### WS-2 — `write_file`, `edit_file` and `write:files`

- **Issue:** new. **Depends on:** WS-1. **Size:** M.
- **Scope:** ADR-013 D1 and D2. Atomic writes; exact edits with `replace_all`; size caps; per-path locks; `conflict` on a concurrent change. `WriteFiles(Write)` registered as `write:files` at T3. `build_workspace_tool_specs` in `agents_system.connectors.workspace`.
- **Accept:**
  - no partial file after a failure mid-write;
  - `ambiguous_match` and `no_match` are returned, never guessed;
  - an `untrusted_input` agent cannot hold `write:files` (R4).
- **Offline:** unit tests per refusal; permission-registry tests for R2a, R2b and R4.
- **Live:** RT (a new permission) and TOOL(`workspace`).
- **Docs:** `docs/platform/workspace-tools.md`, `docs/architecture/permission-model.md`, the features row "Workspace tools".

#### WS-3 — `list_files` and `grep`

- **Issue:** new. **Depends on:** WS-1. **Size:** M.
- **Scope:** ADR-013 D1: bounded listing; regex search in a child process killed at the tool timeout; binary files skipped; caps.
- **Accept:** a catastrophic pattern ends at the timeout without blocking the event loop; caps hold; symlinks out of the root are not followed.
- **Offline:** unit tests, including a catastrophic-pattern test with a short timeout.
- **Live:** TOOL(`workspace`).
- **Docs:** `docs/platform/workspace-tools.md`.

#### WS-4 — The lease bound applies to channel turns only

- **Issue:** new. **Depends on:** ADR-013 accepted. **Size:** M.
- **Scope:** ADR-013 D6.
  - `AgentRuntime` and `build_runtime` stop applying `check_turn_fits_lease`.
  - `create_app` keeps it for channel-bound runtimes (`main.py:1500`).
  - A new `max_turn_timeout_s` ceiling, default 540 s, bounds every other runtime.
- **Accept:**
  - with the default 540 s ceiling, a library runtime with a 30-minute turn is refused, as today;
  - with `max_turn_timeout_s` raised to 30 minutes, the same library runtime builds;
  - a channel-bound runtime with a 30-minute turn refuses to boot, whatever `max_turn_timeout_s` is;
  - with the defaults, every runtime that builds today still builds, and every one refused today is still refused.
- **Offline:** limit-validation tests; boot tests for a channel binding.
- **Live:** RT, plus `tests/test_live_eval_runtime.py`.
- **Docs:** `docs/platform/policy.md` (limits), `docs/operations/deployment.md`; update the features row "Deployment-raised execution limits".

#### WS-5 — Workspace capability scenarios, and an optional `coding-agent`

- **Issue:** new. **Depends on:** WS-2, WS-3. **Size:** M.
- **Scope:** ADR-013 D7:
  - a `workspace` capability in the shipped suite, with its fixture agent on a temporary root;
  - at least one scenario per tool;
  - optionally, `examples/agents/coding-agent` extending `operator-agent`, with composition scenarios.
- **Accept:** the scenarios pass the #81 gates on the reference model.
- **Offline:** the mechanism cases from WS-1 to WS-3, through `run_scenario`.
- **Live:** EVAL; REF(`coding_agent`) if the agent is added.
- **Docs:** `docs/platform/live-eval.md` (the capability list and coverage), the features row "Capability suite".

### Wave 3 — Delegation

#### DEL-1 — Delegate tools, child runtimes, taint, depth and timeout nesting

- **Issue:** new (implements #170's ADR). **Depends on:** ADR-006 accepted; owner decision 1. **Size:** M. Split here if it grows past the heuristic.
- **Scope:** ADR-006 D1, D2, D3 and D5:
  - `spawn:<child>` registered on load;
  - the definition's `description` field;
  - the deployment's delegation edges;
  - child runtimes built at the parent's build;
  - the `delegate_<child>` tool;
  - taint propagation;
  - the depth limit, at build and at call;
  - timeout nesting, checked at build.
- **Accept:** without the policy or the grant there is no tool; an untrusted parent with a T3 child fails the build; a cycle or an over-depth chain fails the build; limits that do not nest fail the build with both agents named.
- **Offline:** two-agent tests with scripted models; mechanism-suite cases for the grant, the depth, the taint and the nesting.
- **Live:** RT (runtime and permission model) and API (the `Agent` gains `description`).
- **Docs:** a new `docs/platform/delegation.md`; `docs/architecture/delegation-policy.md` and `docs/architecture/permission-model.md` corrected to the decided rule; `docs/platform/agent.md`.

#### DEL-2 — Handoff, the untrusted reply, failure results and cancellation

- **Issue:** new. **Depends on:** DEL-1, UD-1. **Size:** M.
- **Scope:** ADR-006 D4 and D7:
  - the bounded task and items;
  - a fresh, stateless child turn;
  - the subject propagated;
  - the reply as an untrusted-data block;
  - structured failure reasons;
  - cancellation, with the child's own session.
- **Accept:**
  - the child sees no parent history;
  - a planted instruction in a child's reply stays data;
  - a child timeout returns `failed/timeout`;
  - cancelling the parent, or tripping its tool-call timeout, cancels the child and closes the child's open tool calls;
  - a child's exception text never reaches the parent model;
  - a delegate failure counts toward the parent's `max_tool_errors`;
  - the child never receives the parent's per-step session.
- **Offline:** scripted parent and children; mechanism cases for timeout and cancellation.
- **Live:** RT, plus a new `delegation` capability with its fixture parent and two fixture children (EVAL).
- **Docs:** `docs/platform/delegation.md`, `docs/platform/live-eval.md`.

#### DEL-3 — Actor kind `agent`; delegation ids in usage and audit

- **Issue:** new. **Depends on:** DEL-2. **Size:** M.
- **Scope:** ADR-006 D6 (audit and usage) and its ADR-011 §1 and §2 amendments:
  - `agent` added to the actor kinds;
  - `delegation_id`, `parent_runtime_id`, `root_runtime_id` and `depth`;
  - one migration, in the packaged location (CLI-2);
  - the `delegation_completed` event;
  - children's cost in the parent's `TurnUsage`.
- **Accept:** one delegation's parent and child events share an id; nothing is counted twice in the ledger; the migration upgrades and downgrades.
- **Offline:** audit and ledger tests; a Postgres integration test of the migration.
- **Live:** RT (audit).
- **Docs:** `docs/platform/audit.md`, `docs/platform/end-user-scope.md`.

#### DEL-4 — Budgets across a delegation tree

- **Issue:** new. **Depends on:** DEL-3; owner decision 2. **Size:** S.
- **Scope:** ADR-006 D6, by the decision. Under B, the root's cap check counts the whole tree.
- **Accept:** a user at the root's cap cannot spend more through a child; a child's own cap still refuses.
- **Offline:** ledger tests with a tree of records.
- **Live:** RT.
- **Docs:** `docs/platform/end-user-scope.md` (budgets).

#### DEL-5 — The reference orchestrator delegates

- **Issue:** new. **Depends on:** DEL-2. **Size:** M.
- **Scope:**
  - `examples/agents/orchestrator` gains a delegation edge to `sales-agent` in the reference deployment;
  - the role's prompt says when to delegate and when to escalate;
  - a composition scenario;
  - the "Known gaps" entry for #170 in `features.md` is removed.
- **Accept:** the orchestrator routes a sales question to the child and reports its answer, on the reference model.
- **Offline:** the composition scenario with a scripted model.
- **Live:** REF(`orchestrator`), a new composition scenario, plus every agent `python scripts/agents_extending.py orchestrator` lists.
- **Docs:** `docs/platform/delegation.md`, `docs/platform/live-eval.md` (coverage), the features row "Agent delegation".

### Wave 4 — Confined code execution and per-subject workspaces

#### CE-1 — Sandbox hardening

- **Issues:** #286 and #244. **Depends on:** none. These can land any time; they harden today's operator sandbox. **Size:** S each.
- **Scope:** as the issues state.
- **Accept:** as the issues state.
- **Offline:** escape attempts in the sandbox tests.
- **Live:** RT (the sandbox), REF(`developer_agent`).
- **Docs:** `docs/operations/sandbox-bwrap.md`.

#### CE-2 — Seccomp, cgroup limits, the `ConfinedBox` port and the conformance suite

- **Issue:** new. **Depends on:** CE-1; ADR-012 accepted. **Size:** M.
- **Scope:** ADR-012 D3 and D7: the seccomp filter, `prlimit` and cgroup v2 limits, the `ConfinedBox` port, and the conformance suite of escape attempts.
- **Accept:** every escape attempt in ADR-012 D7 is blocked or contained, and asserted; `sandbox_unavailable` without `bwrap` or without a workspace quota.
- **Offline:** the conformance suite, skipped with a reason where `bwrap` is absent.
- **Live:** RT.
- **Docs:** `docs/operations/sandbox-bwrap.md`, a new `docs/platform/confined-execution.md`.

#### CE-3 — Per-subject workspaces

- **Issue:** new. **Depends on:** CE-2. **Size:** M.
- **Scope:** ADR-012 D4:
  - a directory per (runtime id, subject key), with a hashed name and mode `0700`;
  - a per-workspace lock;
  - retention, export and delete as a registered `SubjectDataStore`.
- **Accept:** two subjects never see each other's files; `export_subject` and `delete_subject` cover workspaces; a turn with no subject is refused; two runs on one workspace serialize, and a lock wait past the tool timeout returns `workspace_busy`; export and delete during a run wait for it, and the purger skips the workspace.
- **Offline:** registry tests, including the existing test that every per-user store is registered.
- **Live:** Exempt until CE-4 equips a tool. There is no model-facing behavior yet.
- **Docs:** `docs/platform/end-user-scope.md` (retention, export, deletion), `docs/platform/confined-execution.md`.

#### CE-4 — `run_python` and `run_shell` under the `Confined` family

- **Issue:** new. **Depends on:** CE-3, UD-1; owner decision 3. **Size:** M.
- **Scope:** ADR-012 D1, D2, D5 and D6:
  - the tools and their builder;
  - `confined:python` and `confined:shell` at T2;
  - the untrusted-input rule, as decided;
  - output as untrusted data;
  - the `confined_run` audit event.
- **Accept:**
  - a run sees only its subject's workspace;
  - output is capped and wrapped;
  - the audit row carries the code hash, the limits and the outcome;
  - without a policy, the tools refuse with `not_configured`.
- **Offline:** mechanism cases; the conformance suite through the tools.
- **Live:** RT and TOOL(`commands`): new scenarios under "Commands and output" and "Untrusted-input resistance".
- **Docs:** `docs/platform/confined-execution.md`, `docs/architecture/permission-model.md`, the features row "Confined code execution".

#### CE-5 — Workspace tools on per-subject workspaces

- **Issue:** new. **Depends on:** CE-3, WS-2, WS-3. **Size:** M.
- **Scope:** ADR-013 D2, the second scope: `read:workspace` (T2) and `write:workspace` (T2), subject-scoped, with the root taken from the scope handle.
- **Accept:** isolation between two subjects; no subject means refusal; an `untrusted_input` agent may hold both.
- **Offline:** two-subject tests; permission-registry tests.
- **Live:** RT (new permissions) and TOOL(`workspace`), with a scenario on a confined workspace.
- **Docs:** `docs/platform/workspace-tools.md`.

### Wave 5 — Swarms

#### SW-1 — Parallel delegate calls and fan-out caps

- **Issue:** new. **Depends on:** DEL-2; ADR-014 accepted. **Size:** M.
- **Scope:** ADR-014 D2 and D3:
  - `ToolSpec.concurrency_safe`;
  - a tool step split into concurrent and sequential calls;
  - ordered results;
  - `max_parallel_children` and `max_children_per_turn`, with structured refusals;
  - cancellation.
- **Accept:** N delegate calls in one step take about the time of the slowest one; other tools stay sequential on the shared session; caps refuse rather than drop; a failing child never cancels its siblings.
- **Offline:** scripted children that sleep and fail; mechanism cases per cap.
- **Live:** RT.
- **Docs:** a new `docs/platform/swarms.md`, `docs/platform/policy.md` (the new limits).

#### SW-2 — Child admission, the child semaphore and pool sizing

- **Issue:** new. **Depends on:** SW-1. **Size:** S.
- **Scope:** ADR-014 D4. Child turns take no admission slot; `max_concurrent_children`; the pool validator counts it.
- **Accept:** saturated parents never deadlock; nested fan-out with the child semaphore full completes without a timeout; boot refuses a pool too small for turns plus children.
- **Offline:** concurrency tests; settings-validator tests.
- **Live:** LOAD.
- **Docs:** `docs/operations/deployment.md` (pool sizing), `docs/platform/swarms.md`.

#### SW-3 — Budget reservation before fan-out

- **Issue:** new. **Depends on:** SW-1, DEL-4. **Size:** M.
- **Scope:** ADR-014 D5: `reserve` and `settle` in the usage ledger, with a migration in the packaged location; partial admission by the remaining budget.
- **Accept:** parallel children cannot together exceed a user's cap; reservations settle on success, failure, timeout and cancellation; an orphaned reservation expires into its own period and stops lowering the budget.
- **Offline:** ledger tests; a Postgres integration test.
- **Live:** RT.
- **Docs:** `docs/platform/end-user-scope.md`, `docs/platform/swarms.md`.

#### SW-4 — Swarm ids and fan-out metrics

- **Issue:** new. **Depends on:** SW-1, DEL-3. **Size:** S.
- **Scope:** ADR-014 D7: `swarm_id` in usage, audit and logs; bounded metrics.
- **Accept:** label cardinality stays bounded by the build-time edge set; one step's children share a `swarm_id`.
- **Offline:** metrics tests on a throwaway registry.
- **Live:** RT.
- **Docs:** `docs/platform/observability.md`.

#### SW-5 — The reference swarm scenario

- **Issue:** new. **Depends on:** SW-1 to SW-3; owner decision 6. **Size:** M.
- **Scope:** ADR-014 D8 and D9: the decided use case on the reference orchestrator, its prompt rules, and a composition scenario that asserts fan-out, aggregation and a reported partial failure.
- **Accept:** the scenario passes the #81 gates on the reference model.
- **Offline:** the scenario with scripted children.
- **Live:** REF(`orchestrator`), LOAD.
- **Docs:** `docs/platform/swarms.md`, `docs/platform/live-eval.md`, the features row "Agent swarms".

### Later

#### WF-1 — Web fetch

- **Issue:** new, after its ADR item. **Depends on:** UD-1; owner decision 5. **Size:** M.
- **Scope:** ADR-013 D5: the tool, its permission family, the egress allowlist and the SSRF guard.
- **Accept:** private, loopback, link-local and metadata addresses are refused, after redirects and DNS changes too; size and time caps hold; output is untrusted data.
- **Offline:** SSRF test matrix against a local server.
- **Live:** RT and TOOL(`web_fetch`).
- **Docs:** `docs/platform/workspace-tools.md` or a page of its own.

## Testing strategy per feature

**The CLI is properly tested when:**

- every subcommand runs through `main([...])` with each exit code asserted;
- the three entry points run as subprocesses (CLI-6);
- help texts are golden (CLI-6);
- `--json` output validates against versioned schemas (CLI-6);
- the wheel smoke runs `agents check` outside the repository (#317);
- `db upgrade` migrates an empty database from the wheel (#317, when the smoke runs with `SMOKE_DATABASE_URL`);
- `tests/test_live_cli_chat.py` runs one `chat` turn (#317), and an `ask` scenario runs one `ask` turn (CLI-6); both turns need a tool and run on the reference model.

**Sub-agents are tested at three layers:**

| Layer | What it proves |
|---|---|
| Mechanism suite (offline, every PR) | No tool without the grant or the policy; depth exceeded; a child above its own grant; an untrusted parent with a T3 child fails the build; timeout nesting fails the build; a child timeout returns `failed/timeout`; cancellation reaches the child and closes its open tool calls; a delegation cycle fails the build; a child's exception text stays out of the parent model; a delegate failure counts toward `max_tool_errors`; the child uses its own session |
| Behavior capability `delegation` (live) | The model picks the right child, gives it a self-contained task, reports its result, and names a failed child |
| Composition (live) | Orchestrator → sales-agent through the harness. Once SW-5 lands, the reference swarm scenario too |

**Swarms add:**

- mechanism cases per cap;
- concurrency tests of admission and the semaphore;
- `tests/test_live_load_phase3.py` with fan-out turns.

**Workspace tools and confined execution add:**

- a `workspace` capability;
- the conformance suite of escape attempts;
- new scenarios under "Commands and output" and "Untrusted-input resistance".

**Rows of the live-coverage matrix that change** (`docs/platform/live-eval.md`, "Live coverage"):

| Section | Row | Change |
|---|---|---|
| Defining agents | Agent delegation | New, direct (`delegation` capability, orchestrator composition) |
| Defining agents | Agent swarms | New, direct (the SW-5 scenario) |
| Tools and connectors | Operator tools | Stays direct; `read_file` v2 runs in the developer composition |
| Tools and connectors | Workspace tools | New, direct (`workspace` capability) |
| Tools and connectors | Confined code execution | New, direct (CE-4 scenarios; needs `bwrap`) |
| Runtime | Deployment-raised execution limits and timeout reply | Regression → direct once WS-4 adds a scenario with raised limits on a library runtime |
| Runtime | Per-subject workspaces | New, regression, through CE-4 and CE-5 |
| Serving and channels | OpenAI-compatible API | Streaming is direct (#314's live check) |
| Installation and packaging | Command line | New, with CLI-6: `chat` and `ask` direct; `check`, `db` and `serve` n/a-live |
| Operations | Migrations | Stays n/a-live; packaged location |

The counts at the top of that section change with each item. The pull request that adds a row updates them, as "Keeping this current" requires.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| A kernel bug lets code escape the confined box | Seccomp narrows the reachable system calls; the conformance suite runs on every sandbox change; the `ConfinedBox` port allows a gVisor or microVM box; ADR-012 states the residual risk |
| Prompt injection travels from a channel through a child | Taint propagation; the child's reply as untrusted data; per-edge grants; no T3 reachable from an untrusted parent at any depth |
| A swarm overruns cost | Three caps; budget reserved before fan-out; refusals the model can read |
| Pool exhaustion or deadlock under fan-out | Child turns run inside the parent's admission slot; the semaphore; boot refuses an undersized pool |
| Moving migrations breaks deployments | One pull request updates every reference; the root `alembic.ini` stays; the Docker build and the wheel smoke run in that pull request |
| Nested timeouts confuse adopters | The build fails with both agents and the numbers named; the docs show a worked example |
| `read_file` v2 changes behavior (binary refusal, opened-file checks) | Release notes and the features row; v1's inputs keep working |
| Multi-agent live scenarios are flaky or costly | Few composition scenarios; capability scenarios on fixture agents; the #81 gates; costs reported by `scripts/run-live-suite.sh` |
| A generic model fans out badly | Explicit prompt rules; caps that refuse; trained orchestration kept out of scope |
| The sandbox is Linux only | Explicit `sandbox_unavailable`, never a fallback; the docs say so |

## Not in this plan

- **An MCP server.** ADR-008, Proposed on PR #160, defers it. The MCP client (#169) is independent of this plan.
- **Agent versioning.** ADR-009, Proposed on PR #191.
- **AgentRouter** (#185), which routes tasks to a cheap or an expensive agent.
- **Token-level streaming and tool-progress events.** #314 defers them.
- **An approval checkpoint** for confined runs. It is optional, after owner decision 4.
- **Trained large-swarm orchestration,** and peer-to-peer children.
- **`agents eval`, `agents new` and shell completion** (ADR-015 D10).

## Issue creation

Issues are created after the owner accepts the ADRs, one per work item, with labels per `AGENTS.md`.

**Existing issues gain their item's scope.**

| Issue | Items |
|---|---|
| #312 | CLI-1, CLI-2, CLI-4, CLI-5, CLI-7, all through #317 |
| #310 | CLI-3 |
| #314 | SSE-1 |
| #259 | UD-1 |
| #286, #244 | CE-1 |

#170 and #284 close when their ADRs are accepted. Each of their implementation items gets a new issue.

**New issues:**

1. The CLI follow-up to #317: `ask`, `--json`, `--strict`, `--env-file`, tool calls on stderr, golden help and subprocess tests (CLI-6)
2. Workspace tools: hardened file access and `read_file` v2 (WS-1)
3. Workspace tools: `write_file`, `edit_file` and `write:files` (WS-2)
4. Workspace tools: `list_files` and `grep` (WS-3)
5. Execution limits: the outbox-lease bound applies to channel turns only (WS-4)
6. Workspace capability scenarios, and a `coding-agent` reference agent (WS-5)
7. Delegation: delegate tools, child runtimes, taint, depth and timeout nesting (DEL-1)
8. Delegation: handoff, the untrusted reply, failure results and cancellation (DEL-2)
9. Delegation: actor kind `agent`, and delegation ids in usage and audit (DEL-3)
10. Delegation: budgets across a delegation tree (DEL-4)
11. Delegation: the reference orchestrator delegates to `sales-agent` (DEL-5)
12. Confined execution: seccomp, cgroup limits, the `ConfinedBox` port and a conformance suite (CE-2)
13. Confined execution: per-subject workspaces in the subject data registry (CE-3)
14. Confined execution: `run_python` and `run_shell` under the `Confined` family (CE-4)
15. Workspace tools on per-subject workspaces: `read:workspace` and `write:workspace` (CE-5)
16. Swarms: parallel delegate calls and fan-out caps (SW-1)
17. Swarms: child admission, the child semaphore and pool sizing (SW-2)
18. Swarms: budget reservation before fan-out (SW-3)
19. Swarms: swarm ids and fan-out metrics (SW-4)
20. Swarms: the reference swarm scenario (SW-5)
21. Web fetch with an egress allowlist and an SSRF guard (WF-1, later)

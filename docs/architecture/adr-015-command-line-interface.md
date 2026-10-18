# ADR-015 — The command-line interface

**Status:** Proposed · **Date:** 2026-10-18 · **Amends:** ADR-004 D7 · **Issue:** #312

## Summary

The package installs a command, `agents`, with `agents-system` as an alias and `python -m agents_system` as a third way in.

**Subcommands.**

- In #312: `check`, `chat`, `serve`, `db upgrade` and `db current`.
- New here: `ask`, a one-shot command any harness with a shell can call.
- Deferred: `eval`, `new` and shell completion.

**Shape.** It is stdlib `argparse` with lazily imported subcommands, so the core gains no dependency.

**The contract.**

- **Exit codes** are stable and tested.
- **stdout** carries results only; `--json` gives versioned schemas.
- **Logs** go to stderr, at WARNING by default.
- **Configuration** has one precedence order, and the CLI never prints a secret.

**What moves into the package.** The migrations move into the package, so an installed wheel can migrate its database.

**What `check` uses.** `check` explains a tool surface through one public function, which #310's warning shares.

## Context

**Today the package installs no command** (#312):

- **Serving** needs `uvicorn agents_system.main:app`.
- **Migrating** needs a clone: `alembic/` sits at the repository root, and the wheel ships `src/agents_system` plus `platform/` (`pyproject.toml:90`, `:97-98`). Revision `007`, the checkpointer, is required before boot.
- **Inspecting an agent** needs Python. Nothing shows what an agent resolves to, which is how #310 went unnoticed.
- **Talking to an agent** needs a chat loop.

**T1 exists, unpushed.** Commit `ab823a7`, on the `feat/312-cli` branch:

- **Entry points.** `agents` and `agents-system` in `[project.scripts]`, both `agents_system.cli:main`, plus `python -m agents_system`.
- **Dispatch.** A lazy `COMMANDS` registry, where each subcommand module defines `run(argv, *, prog) -> int` (`src/agents_system/cli/__init__.py:30-35` on that branch).
- **`agents serve`.** Runs through a uvicorn factory import string.
- **Errors.** `MissingExtraError` returns 1, and a bare `agents` prints help and returns 2.

**What T1 lacks.**

- an exit-code contract;
- `--json`;
- logging configuration.

**Logging today.**

- `setup_logging()` (`src/agents_system/observability/logging.py:16`) is called only from `main.py` (`:1852`).
- Without it, structlog's default configuration prints to stdout.
- A library or CLI run therefore writes log lines into the output a user or a harness reads. The exploration counted about 16 such lines in front of the Quickstart's answer.

**Configuration today.** `ProviderSettings` and `Settings` both read `.env` from the working directory implicitly (`src/agents_system/config.py:73`, `:123`). pydantic-settings ranks init arguments above environment variables, and environment variables above the dotenv file.

**Migrations are referenced from many places:**

- `alembic.ini` (`script_location`, line 8);
- the `Dockerfile` (lines 39-40);
- `docker-compose.prod.yml` (line 66, `alembic upgrade head`);
- the live harness (`_run_migrations(database_url, *, repo_root)`, `src/agents_system/evals/live_harness.py:564`);
- 12 test modules (`rg -l alembic tests`);
- docs in EN and ES (`docs/operations/deployment.md`, `docs/platform/audit.md`, `docs/platform/conversation-memory.md`, `docs/platform/features.md`, ADR-005, and their twins).

**`check` cannot reuse the injector as it is.**

- **What it returns.** `resolve_tool_surface` returns `(name, reason)` denials (`src/agents_system/harness/injector.py:155`).
- **What it raises.** An unknown tool raises `InjectionError` instead (`injector.py:191`).
- **Who needs the reasons.** `check` needs every reason, "not in registry" included, and so does #310's warning.

**Reusable pieces.**

- `_extract_assistant_text` (`src/agents_system/integration/openai_adapter.py:191`) turns content blocks into text.
- SSE streaming for the adapter is #314, open.

**ADR-004 D7** chose "`examples/demo/app.py`, not a packaged entry point". A packaged CLI amends that choice; the demo itself stays.

## Decision

### D1 — Command and dispatch

- **Three ways in.** `agents` and `agents-system` as entry points, plus `python -m agents_system`.
- **No new dependency.** Stdlib `argparse` only.
- **The `COMMANDS` registry.** Each subcommand is a module with `run(argv, *, prog) -> int`, imported only when chosen, so `agents --help` loads no optional package.
- **Missing extras.** A subcommand that needs an extra raises the existing `MissingExtraError`.

### D2 — Stable exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | A runtime error, or a missing extra |
| 2 | A usage error: an argparse error, an unknown command, or no command |
| 3 | `check` found problems: the agent does not resolve, or a declared tool is denied |

- **Where they are documented.** In `docs/platform/cli.md`.
- **How they are tested.** Through `main([...])` and through a subprocess.
- **The contract.** A new code is a minor change; changing the meaning of an existing code is a breaking change.

### D3 — Output

- **stdout carries results only:** the check report, the reply, the revision. Everything else goes to stderr.
- **`--json`** gives one JSON document per invocation, with a versioned schema name:
  - `"schema": "agents-system.check/v1"` for `check`;
  - `"schema": "agents-system.ask/v1"` for `ask`.

  A schema adds fields compatibly; a breaking change bumps the version.
- **Human text is the default.**

### D4 — Logging

- **The CLI configures structlog itself:** to stderr, at WARNING by default. `-v` gives INFO and `-vv` DEBUG.
- **`agents serve`** keeps the served app's own `setup_logging()`.
- **Library defaults are untouched.** Whether the library itself should stop printing to stdout is #310's question, not this ADR's.

### D5 — Configuration precedence

- **The order.** Flags, then environment variables, then the file named by `--env-file`, then `.env` in the working directory, then code defaults.
- **`--env-file` replaces the implicit `.env`.** It does not stack on top of it.
- **Inside the package, this is pydantic-settings' existing order.** The CLI passes flags as init arguments and `--env-file` as the dotenv file.
- **No secrets in output.** The CLI never prints a secret: not in help defaults, errors, `check` output or `--json`. Values from settings marked secret are shown as `set` or `unset`.

### D6 — Migrations ship in the package

- **The move.** Revisions move to `agents_system/migrations/` (`src/agents_system/migrations/`), so the wheel ships them under its existing `packages` rule.
- **`agents db upgrade` and `agents db current`.**
  - They wrap the Alembic API with a programmatic config that points at the packaged scripts.
  - `--database-url` overrides the configured URL.
  - Both need the `postgres` extra.
- **Contributors are unaffected.** The repository's root `alembic.ini` keeps `alembic upgrade head` working: its `script_location` points at the new directory.
- **What must follow the move, in the same change:**
  - `alembic.ini` (`script_location`);
  - `Dockerfile:39-40`;
  - `docker-compose.prod.yml:66` (it may switch to `agents db upgrade`);
  - `evals/live_harness.py:564`;
  - every test that names `alembic/`;
  - the EN and ES docs listed in the Context.

### D7 — `check`

- **What it reports.** `agents check <agent>` resolves a folder path, or a predefined or reference name, and prints:
  - the `extends` chain;
  - the declared permissions;
  - each declared tool, as equipped or as denied with its reason;
  - the execution limits;
  - the memory policy.
- **Flags.**
  - `--grant PERM`, repeatable, simulates the caller's grant.
  - `--registry module:attr` loads the user's `ToolRegistry`, or a factory that returns one.
- **One public explain function.** The reasons come from `explain_tool_surface(definition, registry, granted)` in the harness:
  - it returns one decision per declared tool;
  - its reasons include "not in registry", returned instead of raised;
  - `resolve_tool_surface` uses it, and so does #310's warning;
  - there is no second implementation of the rules.
- **Exit code.** It exits 3 on any denial or an unresolved agent (D2), so it can gate CI.

### D8 — `chat`

- **The model.** `agents chat <agent>` uses the agent's declared model, unless `--model` or `--provider` overrides it. The defaults follow `ProviderSettings`.
- **The loop.** It keeps the full turn history, tool calls included, and shows each tool call and result on stderr.
- **The reply.** It prints the reply's text to stdout, reusing the adapter's content-block-to-text logic, which moves to a shared module.
- **Flags.** `--grant` and `--registry`.
- **Exiting.** `exit` or Ctrl-D quits.

### D9 — `ask`

- **What it does.** `agents ask <agent> "<message>" [--json]` runs one stateless turn and exits.
- **Who it is for.** Any harness that can run a shell command (Pi, OpenCode, Claude Code) can call an agent this way, with no server and no MCP.
- **Plain output.** The reply text.
- **`--json` output** (`agents-system.ask/v1`):
  - the reply;
  - each tool call, with its name and status;
  - the turn's usage;
  - how the turn ended: `answered`, `limit_reached`, `tool_errors` or `timed_out`.
- **Flags.** It takes the same `--model`, `--provider`, `--grant` and `--registry` flags as `chat`.
- **Exit code.** It exits 0 whenever the turn produced a reply, including a controlled limit reply, and 1 on a runtime error.

### D10 — Deferred

- **`agents eval <scenarios>`** and **`agents new <name>`** are deferred, as #312 already says.
- **Shell completion** is deferred too, because stdlib `argparse` has none and a completion package would be a new dependency.

### D11 — Testing

- **Unit tests** through `main([...])`, per subcommand: parsing, each exit code, and `--json` against its schema.
- **Subprocess tests** of `agents`, `agents-system` and `python -m agents_system`.
- **Golden help texts,** so an accidental flag change fails a test.
- **The wheel smoke** (`scripts/smoke-installed-wheel.sh`) runs `agents --help` and `agents check` on a reference agent from outside the repository, and `agents db upgrade` against an empty database in the integration job.
- **Live scenarios** for `chat` and `ask`: one turn that needs a tool, on the reference model.
- **Platforms.** Nothing in the CLI is shell-specific, so it should work on macOS and Windows, but only Linux is tested, and the docs say so.

### D12 — Re-check T1 before it is pushed

- **What to check.** T1 (`ab823a7`) is re-checked against D2 to D4 before its pull request.
- **What it already meets.** Its exit codes 1 and 2.
- **What it needs.** The stderr logging of D4 and the stdout discipline of D3, which land in the same pull request.

## Consequences

- **An installed wheel is self-sufficient.** It can serve, migrate, inspect and chat without a clone.
- **One explanation of tool surfaces** serves `check`, #310 and the logs.
- **The migrations' location changes for contributors.** `alembic upgrade head` keeps working, but paths in docs, the Dockerfile and tests change in one pull request.
- **Harnesses get a stable, scriptable interface:** exit codes, and versioned JSON.
- **ADR-004 D7's "not a packaged entry point" no longer holds.** The demo stays a plain script.

## Alternatives considered

- **Click or Typer.** Rejected: a core dependency for a few subcommands. `argparse` covers them.
- **Leaving migrations at the repository root and shipping them as package data.** Rejected: two locations to keep in sync. One packaged location, with a root `alembic.ini` pointing at it, is simpler.
- **`check` re-implementing the injector's rules.** Rejected: the two would drift, and #310 asks for one source of reasons.
- **Logs on stdout with a `--quiet` flag.** Rejected: a harness parsing stdout would break whenever a log line was added.

## Delivery

The phases are #312's tasks, plus `ask` and the T1 re-check:

| Phase | Scope |
|---|---|
| T1 + D12 | The skeleton, `serve`, then the exit codes, logging and stdout discipline |
| T2 | Migrations in the package; `db upgrade` and `db current` |
| T3 | `explain_tool_surface`, shared with #310; `agents check` |
| T4 | `agents chat`, and its live scenario |
| New | `agents ask`, with `--json`, and its live scenario |
| T5 | Docs EN + ES, and the wheel smoke |

The work items are in the [agent capabilities plan](../delivery/agent-capabilities-plan.md).

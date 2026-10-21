# ADR-015 — The command-line interface

**Status:** Proposed · **Date:** 2026-10-18 · **Amends:** ADR-004 D7; ADR-005 §4 (the migration path) · **Issue:** #312

## Summary

The package installs a command, `agents`, with `agents-system` as an alias and `python -m agents_system` as a third way in.

**Subcommands.**

- In #312, built by #317: `check`, `chat`, `serve`, `db upgrade` and `db current`.
- New here: `ask`, a one-shot command any harness with a shell can call. It arrives in a follow-up to #317.
- Deferred: `eval`, `new` and shell completion.

**Shape.** It is stdlib `argparse`. Each subcommand imports its optional dependencies only when it runs, so the core gains no dependency.

**The contract.**

- **Exit codes** are stable and tested.
- **stdout** carries results only. `--json` gives versioned schemas, and arrives in the follow-up.
- **Logs** go to stderr, at ERROR by default.
- **Configuration** has one precedence order, and the CLI never prints a secret.

**What moves into the package.** The migrations move into the package, so an installed wheel can migrate its database.

**What `check` uses.** `check` explains a tool surface through one public function, which #310's warning shares.

**How it is delivered.** #317 builds most of it. One follow-up pull request adds the rest: `ask`, `--json`, `--strict`, `--env-file`, tool calls on stderr and the remaining tests (D12).

## Context

**On `main`, the package installs no command** (#312):

- **Serving** needs `uvicorn agents_system.main:app`.
- **Migrating** needs a clone: `alembic/` sits at the repository root, and the wheel ships `src/agents_system` plus `platform/` (`pyproject.toml:90`, `:97-98`). Revision `007`, the checkpointer, is required before boot.
- **Inspecting an agent** needs Python. Nothing shows what an agent resolves to, which is how #310 went unnoticed.
- **Talking to an agent** needs a chat loop.

**#317 builds most of this ADR.** It is the pull request for #312:

- **Entry points.** `agents` and `agents-system` in `[project.scripts]`, both `agents_system.cli:main`, plus `python -m agents_system`.
- **Subcommands.** `check`, `chat`, `serve`, `db upgrade` and `db current`, one module each under `src/agents_system/cli/`.
- **Migrations.** They move to `src/agents_system/migrations/versions/`, and the root `alembic.ini` points there.
- **Harness additions.** `injector.explain_denial` and `loader.extends_chain`.
- **Tests.** Unit tests through `main`, smoke tests of `agents check` and `db upgrade`, and a CI job, `cli-db-migration`, that runs the migrations. A live scenario for `chat`, `tests/test_live_cli_chat.py`, exists but has not run against a real model yet.

**What #317 lacks against this ADR.**

- `--json` and its versioned schemas (D3);
- `agents ask` (D9);
- `--env-file` (D5);
- `check --strict` (D2, D7);
- tool calls on stderr in `chat` (D8): #317 prints them to stdout;
- "not in registry" as a harness reason (D7): #317 computes it in `cli/check.py`;
- golden `--help` tests, and subprocess tests of the three entry points (D11).

**An earlier start is superseded.** The local commit `ab823a7` began this ADR's first phase. #317 replaces it, and it will not be pushed.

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
- 12 test modules (`rg -l alembic tests`, measured at `98aa9e8`);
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
- **One module per subcommand.** `cli/__init__.py` imports the subcommand modules (`chat`, `check`, `db` and `serve`) at startup. Each exposes `add_parser(subparsers)` and `run(args, out) -> int`. A new subcommand is one more module in that list.
- **Optional dependencies load late.** Each module imports its optional dependencies only inside `run`, so `agents --help` loads no optional package.
- **Missing extras.** A subcommand that needs an extra raises the existing `MissingExtraError`.

### D2 — Stable exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | A runtime error, a missing extra, or an agent that does not resolve |
| 2 | A usage error |
| 3 | `check --strict` found a denied declared tool |
| 4 | `ask`'s turn ended without an answer, on tool errors or a timeout |
| 130 | Interrupted (Ctrl-C) |

- **How `main` maps them.**
  - **1:** it catches `CLIError` and `MissingExtraError` and prints the reason on stderr, as one line with no traceback.
  - **2:** an argparse error, an unknown command, or no command.
  - **4:** `ask` returns it when its turn ends on tool errors or a timeout (D9).
  - **130:** it catches `KeyboardInterrupt`.
- **Why `check` exits 0 with denials by default.** A tool left without a grant is often deliberate: the deployment or the library caller grants it. So the report shows the denial without failing. `--strict` turns any denied declared tool into exit 3, which gives CI a gate.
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
- **Delivery.** The decision is unchanged. The follow-up delivers it (plan item CLI-6), not #317.

### D4 — Logging

- **The CLI configures structlog itself:** to stderr, at ERROR by default. The top-level `-v/--verbose` flag shows everything, at DEBUG (`cli/_common.py:setup_logging`).
- **Why ERROR, not WARNING.** At WARNING, stderr would repeat the denials `check` already reports on stdout.
- **`agents serve`** keeps the served app's own `setup_logging()`.
- **Library defaults are untouched.** Whether the library itself should stop printing to stdout is #310's question, not this ADR's.

### D5 — Configuration precedence

- **The order.** Flags, then environment variables, then the file named by `--env-file`, then `.env` in the working directory, then code defaults.
- **`--env-file` replaces the implicit `.env`.** It does not stack on top of it.
- **Inside the package, this is pydantic-settings' existing order.** The CLI passes flags as init arguments and `--env-file` as the dotenv file.
- **No secrets in output.** The CLI never prints a secret: not in help defaults, errors, `check` output or `--json`. Values from settings marked secret are shown as `set` or `unset`.
- **Delivery.** The decision is unchanged, and the follow-up delivers it. #317's `chat` reads `.env` from the working directory directly, with `dotenv_values(".env")`, to find `ADAPTER_PROVIDER`. The follow-up routes that read through this order, so `--env-file` replaces it too.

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
- **Delivery.** #317 delivers the move and both commands. `docker-compose.prod.yml` keeps `alembic upgrade head`, which works through the root `alembic.ini`.

### D7 — `check`

- **What it reports.** `agents check <agent>` resolves a folder path, or a predefined or reference name, and prints:
  - the `extends` chain, from `loader.extends_chain`;
  - the declared permissions;
  - each declared tool, as equipped or as denied with its reason;
  - the execution limits;
  - the memory policy.
- **Flags.**
  - `--grant PERM`, repeatable, simulates the caller's grant.
  - `--registry module:attr` loads the user's `ToolRegistry`, or a factory that returns one.
  - `--strict` exits 3 on any denied declared tool (D2). It arrives in the follow-up.
  - `--json` (D3) arrives in the follow-up.
- **The goal: one harness function gives every reason.**
  - It returns one decision per declared tool.
  - Its reasons include "not in registry", returned instead of raised.
  - `resolve_tool_surface` uses it, and so does #310's warning.
  - There is no second implementation of the rules.
- **What #317 builds.**
  - `injector.explain_denial(spec, definition, granted)` explains a registered tool. It takes the decision from the injector's own `_deny_reason`, then says whether each missing permission is not declared by the agent or not granted by the caller.
  - "Not in registry" is computed in `cli/check.py`, outside the harness.
- **What is left.** Plan item CLI-3, with #310, moves "not in registry" into the harness, so one function explains every declared tool, registered or not.
- **Exit code.**
  - 0 when the report renders, denied tools included;
  - 3 with `--strict`, on any denied declared tool;
  - 1 when the agent does not resolve, or when `--registry` or a `--grant` cannot be loaded;
  - 2 on a usage error, such as a missing agent argument (D2).

### D8 — `chat`

- **The model.** `agents chat <agent>` picks its model in this order:
  1. `--provider`, with `--model` for a model id other than the provider's default;
  2. the agent's declared model, whose id `--model` replaces;
  3. `ADAPTER_PROVIDER`, from the environment or from `.env` (D5).

  With none of them, it exits 1 and says so.
- **The loop.** It keeps the full turn history, tool calls included.
- **Tool calls and results go to stderr,** so stdout carries the replies. #317 prints them to stdout, beside the replies; the follow-up moves them.
- **The reply.** It prints the reply's text to stdout, never its raw content blocks. #317 reads it from LangChain's `AIMessage.text`, so the adapter's `_extract_assistant_text` stays where it is.
- **Flags.** `--provider`, `--model`, `--grant` and `--registry`.
- **Exiting.** `exit`, `quit` or Ctrl-D quits.

### D9 — `ask`

- **What it does.** `agents ask <agent> "<message>" [--json]` runs one stateless turn and exits.
- **Who it is for.** Any harness that can run a shell command (Pi, OpenCode, Claude Code) can call an agent this way, with no server and no MCP.
- **Plain output.** The reply text.
- **`--json` output** (`agents-system.ask/v1`):
  - the reply;
  - each tool call, with its name and status;
  - the turn's usage;
  - how the turn ended, in `ended`: `answered`, `limit_reached`, `tool_errors` or `timed_out`.
- **Flags.** It takes the same `--model`, `--provider`, `--grant` and `--registry` flags as `chat`.
- **Exit code.** Every ending prints a reply, because the runtime ends limit trips, tool errors and timeouts with a controlled reply. The exit code tells them apart:
  - 0 when `ended` is `answered` or `limit_reached`;
  - 4 when `ended` is `tool_errors` or `timed_out`;
  - 1 on a runtime error.
- **Why 4 for tool errors and timeouts.** A harness that only runs a shell command reads the exit code, not `--json`. A failing tool or a timeout is something it may retry or report, so exit 0 would hide it. A limit reply is the agent stopping inside the bounds its definition sets, so it stays 0. Adding code 4 is a minor change under D2's contract.
- **Delivery.** The decision is unchanged, and the follow-up delivers it (plan item CLI-6).

### D10 — Deferred

- **`agents eval <scenarios>`** and **`agents new <name>`** are deferred, as #312 already says.
- **Shell completion** is deferred too, because stdlib `argparse` has none and a completion package would be a new dependency.

### D11 — Testing

- **What #317 tests.**
  - **Unit tests through `main([...])`** (`tests/test_cli.py`): parsing, exit codes 0, 1 and 2, each subcommand, and a missing extra run in a subprocess.
  - **Harness tests** of `explain_denial` (`tests/test_harness_injector.py`).
  - **The wheel smoke** (`scripts/smoke-installed-wheel.sh`), from outside the repository: `agents --help`, `agents-system --help`, and `agents check` on a copy of the reference `sales-agent`. It also checks that the wheel carries every migration. With `SMOKE_DATABASE_URL` set, it runs `agents db upgrade` and `agents db current` against a throwaway database.
  - **The `cli-db-migration` CI job** runs `tests/test_cli_db_integration.py`: `python -m agents_system db upgrade` on an empty Postgres database, from outside the checkout.
  - **A live scenario for `chat`** (`tests/test_live_cli_chat.py`): one turn that needs a tool, on the reference model.
- **What moves to the follow-up.**
  - **Golden help texts,** so an accidental flag change fails a test.
  - **Subprocess tests** of `agents`, `agents-system` and `python -m agents_system`, with the same exit codes and the same split between stdout and stderr.
  - **Tests of the exit codes #317 does not cover:** 3, 4 and 130, with one `ask` test per ending.
  - **`--json`** against its schema.
  - **A live scenario for `ask`:** one turn that needs a tool, on the reference model.
- **Platforms.** Nothing in the CLI is shell-specific, so it should work on macOS and Windows, but only Linux is tested, and the docs say so.

### D12 — Delivery through #317 and one follow-up

- **#317 delivers** D1, D2 without `--strict` and code 4, D4, D6 and D10, and part of D7, D8 and D11.
- **One follow-up pull request delivers** (plan item CLI-6):
  - D3, `--json` and its schemas;
  - D2's `--strict`;
  - D5, `--env-file` and the precedence order;
  - D8's tool calls on stderr;
  - D9, `agents ask`, with D2's code 4;
  - D11's golden help tests and subprocess tests.
- **CLI-3, with #310,** delivers D7's harness reason: "not in registry" moves from `cli/check.py` into the harness.
- **`ab823a7` is superseded** by #317 and will not be pushed.

## Consequences

- **An installed wheel is self-sufficient.** It can serve, migrate, inspect and chat without a clone.
- **One explanation of tool surfaces** serves `check`, #310 and the logs, once CLI-3 moves "not in registry" into the harness.
- **The migrations' location changes for contributors.** `alembic upgrade head` keeps working, but paths in docs, the Dockerfile and tests change in one pull request, #317.
- **Harnesses get a stable, scriptable interface:** exit codes now, and versioned JSON with the follow-up.
- **`check` informs by default and gates on request.** A plain run exits 0 with denials; CI adds `--strict`.
- **ADR-004 D7's "not a packaged entry point" no longer holds.** The demo stays a plain script.

## Alternatives considered

- **Click or Typer.** Rejected: a core dependency for a few subcommands. `argparse` covers them.
- **Leaving migrations at the repository root and shipping them as package data.** Rejected: two locations to keep in sync. One packaged location, with a root `alembic.ini` pointing at it, is simpler.
- **`check` re-implementing the injector's rules.** Rejected: the two would drift, and #310 asks for one source of reasons.
- **Logs on stdout with a `--quiet` flag.** Rejected: a harness parsing stdout would break whenever a log line was added.
- **`check` exiting 3 on any denial by default.** Rejected: a tool left without a grant is often deliberate, so a healthy agent would fail. `--strict` gives CI that gate when it wants one.
- **WARNING as the default log level.** Rejected: stderr would repeat the denials `check` already reports on stdout. ERROR is the default, and `-v` shows everything.

## Delivery

#312 is delivered by #317, then CLI-3 and one follow-up pull request:

| Delivered by | Scope | Plan items |
|---|---|---|
| #317, for #312 | The entry points and dispatch (D1); exit codes 0, 1, 2 and 130 (D2); logging (D4); migrations in the package, with `db upgrade` and `db current` (D6); `check` with `explain_denial` (D7); `chat` and its live scenario (D8); docs EN + ES, the wheel smoke and the CI migration job | CLI-1, CLI-2, CLI-4, CLI-5, CLI-7 |
| CLI-3, with #310 | "Not in registry" as a harness reason, shared with #310's warning (D7) | CLI-3 |
| The follow-up, a new issue | `ask`, its exit code 4 and its live scenario (D9); `--json` (D3); `--strict` (D2, D7); `--env-file` (D5); tool calls on stderr (D8); golden help and subprocess tests (D11) | CLI-6 |

The work items are in the [agent capabilities plan](../delivery/agent-capabilities-plan.md).

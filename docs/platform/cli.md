# The `agents` command

*Coming in the next release.* Installing `agents-system` installs a command-line tool, `agents`, so you do not need to know a module path or write Python to run the platform.

```bash
agents --help
agents --version
agents serve --agents-root ./agents --port 8000
```

## Two names

The package installs the same command twice: `agents` and `agents-system`. Use `agents`. The alias exists because another package in the same environment may also install an `agents` command, and then one of them wins; `agents-system` always reaches this one. `python -m agents_system` runs it as well.

## Light by design

The CLI is built on the standard library's `argparse`, so the core install gains no dependency. Each subcommand is loaded only when you run it: `agents --help` and `import agents_system` import none of the optional packages. A subcommand whose extra is not installed stops with the usual message that names the extra (for example `agents-system[server]`) and a non-zero exit code, with no traceback. See [Extras](library-usage.md#extras).

## `agents serve`

Runs the served app (HTTP API, the OpenAI-compatible adapter and the channels) with uvicorn. It needs the `server` extra and launches exactly what `uvicorn agents_system.main:app` launched before, built by `agents_system.server:get_application`.

```bash
agents serve [--agents-root DIR] [--host HOST] [--port PORT]
             [--workers N] [--reload] [--log-level LEVEL]
```

| Flag | Default | Meaning |
|---|---|---|
| `--agents-root DIR` | unset | The directory that holds the agent folders. Sets `AGENTS_ROOT` for the process (see below). It must exist; a relative path is made absolute. |
| `--host HOST` | `127.0.0.1` | Bind address. Use `0.0.0.0` to accept outside connections. |
| `--port PORT` | `8000` | Bind port. |
| `--workers N` | one process | Number of worker processes. At least 1. |
| `--reload` | off | Restart when source files change. For development; uvicorn ignores `--workers` while reloading. |
| `--log-level LEVEL` | `info` | One of `critical`, `error`, `warning`, `info`, `debug`, `trace`. |

`--agents-root` does not add a new configuration path. The app reads `AGENTS_ROOT` from its settings, and the flag sets that variable before uvicorn starts, so reload supervisors and workers inherit it. Everything else, such as `AGENT_REGISTRATIONS` (`folder:<name>` entries resolve under the root), `REGISTRY_FACTORY`, `DATABASE_URL` and the channel settings, is still read from the environment or `.env`, as in [Deployment](deployment.md).

```bash
# Development
agents serve --agents-root ./agents --reload

# Production
agents serve --agents-root /srv/agents --host 0.0.0.0 --workers 4
```

The app is always passed to uvicorn as an import string (an app factory), which is what `--workers` and `--reload` require.

## Coming next

These subcommands are tracked in #312 and are not available yet:

- `agents check <agent>`: what an agent resolves to, which tools are equipped and which are denied, and why.
- `agents chat <agent>`: an interactive conversation in the terminal.
- `agents db upgrade` (and `agents db current`): apply the migrations from an installed wheel.

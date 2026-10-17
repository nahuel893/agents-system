"""The ``agents`` command (also installed as ``agents-system``).

``main`` parses only the command name. Each subcommand lives in its own
module, listed in ``COMMANDS``, and is imported when it is chosen, so
``import agents_system`` and ``agents --help`` load none of the optional
packages a subcommand needs. A subcommand module defines::

    def run(argv: list[str], *, prog: str) -> int: ...

and builds its own ``argparse`` parser from ``argv`` (``prog`` is the
``agents <command>`` string to show in usage). A subcommand that needs an
extra which is not installed raises ``MissingExtraError``; ``main`` prints its
message and returns a non-zero exit code, with no traceback.

To add a subcommand, add its module and one row to ``COMMANDS``.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from collections.abc import Mapping

from agents_system.extras import MissingExtraError

__all__ = ["COMMANDS", "main"]

#: Subcommand name -> (module that implements it, one-line help).
COMMANDS: Mapping[str, tuple[str, str]] = {
    "serve": (
        "agents_system.cli.serve",
        "run the served app (needs the 'server' extra)",
    ),
}


def _version() -> str:
    import agents_system

    return agents_system.__version__


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agents",
        description="Build, inspect and serve AI agents with agents-system.",
        epilog="Run 'agents <command> --help' for the options of a command.",
    )
    parser.add_argument(
        "--version", action="version", version=f"agents-system {_version()}"
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>")
    for name, (_module, summary) in COMMANDS.items():
        commands.add_parser(name, help=summary, add_help=False)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = sys.argv[1:] if argv is None else list(argv)
    parser = _build_parser()
    # The command is the first word; everything after it belongs to the
    # subcommand's own parser, options included.
    split = next((i for i, word in enumerate(args) if not word.startswith("-")), None)
    if split is None:
        parser.parse_args(args)  # --help and --version exit; anything else errors
        parser.print_help()
        return 2
    command, rest = args[split], args[split + 1 :]
    parser.parse_args(args[: split + 1])  # --help, --version, unknown command
    module = importlib.import_module(COMMANDS[command][0])
    try:
        code: int = module.run(rest, prog=f"agents {command}")
    except MissingExtraError as exc:
        print(f"agents: error: {exc}", file=sys.stderr)
        return 1
    return code

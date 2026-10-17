"""``agents serve``: run the served app with uvicorn.

The app is built by ``agents_system.server:get_application`` and reads its
settings from the environment (``AGENTS_ROOT``, ``AGENT_REGISTRATIONS``,
``REGISTRY_FACTORY``, ...), as it does under ``uvicorn agents_system.main:app``.
``--agents-root`` sets ``AGENTS_ROOT`` for this process, which the reload
supervisor and the workers inherit.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys

from agents_system.extras import raise_missing_extra

#: The app factory, as an import string: ``--workers`` and ``--reload`` need
#: uvicorn to import the app itself, so every launch uses this one form.
APP = "agents_system.server:get_application"

LOG_LEVELS = ("critical", "error", "warning", "info", "debug", "trace")


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog, description="Run the served app with uvicorn."
    )
    parser.add_argument(
        "--agents-root",
        metavar="DIR",
        help="directory holding the agent folders (sets AGENTS_ROOT)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="bind address")
    parser.add_argument("--port", type=int, default=8000, help="bind port")
    parser.add_argument("--workers", type=_positive, help="number of worker processes")
    parser.add_argument(
        "--reload", action="store_true", help="restart when source files change"
    )
    parser.add_argument(
        "--log-level", choices=LOG_LEVELS, default="info", help="uvicorn log level"
    )
    return parser


def run(argv: list[str], *, prog: str = "agents serve") -> int:
    args = _parser(prog).parse_args(argv)

    try:
        import uvicorn
    except ImportError as exc:
        raise_missing_extra("server", "'agents serve'", exc)

    if args.agents_root is not None:
        root = pathlib.Path(args.agents_root).expanduser().resolve()
        if not root.is_dir():
            print(
                f"agents: error: agents root {str(root)!r} is not a directory",
                file=sys.stderr,
            )
            return 2
        os.environ["AGENTS_ROOT"] = str(root)

    uvicorn.run(
        APP,
        factory=True,
        host=args.host,
        port=args.port,
        workers=args.workers,
        reload=args.reload,
        log_level=args.log_level,
    )
    return 0

"""The ``agents`` command: parsing, ``serve`` and the entry points (#312).

``uvicorn.run`` is always monkeypatched: no test starts a server.
"""

from __future__ import annotations

import builtins
import os
import pathlib
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from typing import Any

import pytest

import agents_system
from agents_system.cli import main

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def uvicorn_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, dict[str, Any]]]:
    import uvicorn

    calls: list[tuple[Any, dict[str, Any]]] = []
    monkeypatch.setattr(
        uvicorn, "run", lambda app, **kwargs: calls.append((app, kwargs))
    )
    monkeypatch.delenv("AGENTS_ROOT", raising=False)
    return calls


def test_help_lists_serve(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert "serve" in out
    assert "usage: agents" in out


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert agents_system.__version__ in capsys.readouterr().out


def test_no_command_prints_help_and_fails(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) != 0
    assert "serve" in capsys.readouterr().out


def test_unknown_command_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["nope"])
    assert exit_info.value.code == 2


def test_serve_defaults(uvicorn_calls: list[tuple[Any, dict[str, Any]]]) -> None:
    assert main(["serve"]) == 0
    [(app, kwargs)] = uvicorn_calls
    assert app == "agents_system.server:get_application"
    assert kwargs == {
        "factory": True,
        "host": "127.0.0.1",
        "port": 8000,
        "workers": None,
        "reload": False,
        "log_level": "info",
    }
    assert "AGENTS_ROOT" not in os.environ


def test_serve_every_flag(
    uvicorn_calls: list[tuple[Any, dict[str, Any]]], tmp_path: pathlib.Path
) -> None:
    assert (
        main(
            [
                "serve",
                "--agents-root",
                str(tmp_path),
                "--host",
                "0.0.0.0",
                "--port",
                "9001",
                "--workers",
                "4",
                "--reload",
                "--log-level",
                "debug",
            ]
        )
        == 0
    )
    [(app, kwargs)] = uvicorn_calls
    assert app == "agents_system.server:get_application"
    assert kwargs == {
        "factory": True,
        "host": "0.0.0.0",
        "port": 9001,
        "workers": 4,
        "reload": True,
        "log_level": "debug",
    }


def test_serve_agents_root_reaches_the_app_setting(
    uvicorn_calls: list[tuple[Any, dict[str, Any]]],
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agents_system.config import Settings

    monkeypatch.chdir(tmp_path)
    (tmp_path / "agents").mkdir()
    assert main(["serve", "--agents-root", "agents"]) == 0
    # Relative input becomes absolute: the app refuses a relative root.
    assert os.environ["AGENTS_ROOT"] == str(tmp_path / "agents")
    assert Settings().agents_root == str(tmp_path / "agents")  # type: ignore[call-arg]
    monkeypatch.delenv("AGENTS_ROOT")


def test_serve_rejects_a_missing_agents_root(
    uvicorn_calls: list[tuple[Any, dict[str, Any]]],
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["serve", "--agents-root", str(tmp_path / "absent")]) != 0
    assert "agents root" in capsys.readouterr().err
    assert uvicorn_calls == []


def test_serve_rejects_bad_workers() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["serve", "--workers", "0"])
    assert exit_info.value.code == 2


def test_serve_without_the_server_extra(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real_import = builtins.__import__

    def blocked(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "uvicorn" or name.startswith("uvicorn."):
            raise ModuleNotFoundError("No module named 'uvicorn'", name="uvicorn")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    monkeypatch.delitem(sys.modules, "uvicorn", raising=False)
    assert main(["serve"]) != 0
    err = capsys.readouterr().err
    assert "'server' extra" in err
    assert "agents-system[server]" in err
    assert "Traceback" not in err


def test_python_dash_m_runs_the_cli() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "agents_system", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "serve" in result.stdout


def test_help_stays_light() -> None:
    probe = (
        "import sys\n"
        "from agents_system.cli import main\n"
        "try:\n"
        "    main(['--help'])\n"
        "except SystemExit:\n"
        "    pass\n"
        "heavy = [m for m in ('fastapi', 'uvicorn', 'agents_system.main',"
        " 'agents_system.server') if m in sys.modules]\n"
        "assert not heavy, heavy\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_both_script_names_are_declared() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["scripts"] == {
        "agents": "agents_system.cli:main",
        "agents-system": "agents_system.cli:main",
    }


def _unused() -> Iterator[None]:  # pragma: no cover
    yield


def test_serve_help_shows_its_own_options(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["serve", "--help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert "usage: agents serve" in out
    assert "--agents-root" in out

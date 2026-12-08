"""Software and repository state recorded with every experiment."""

from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMMAND_TIMEOUT_S = 10


def _run(command: list[str]) -> str | None:
    try:
        result = subprocess.run(
            command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_S, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def sumo_version() -> str | None:
    from simulation.run_simulation import _sumo_binary

    try:
        output = _run([_sumo_binary(False), "--version"])
    except FileNotFoundError:
        return None
    return output.splitlines()[0] if output else None


def git_state() -> dict[str, Any]:
    commit = _run(["git", "rev-parse", "HEAD"])
    status = _run(["git", "status", "--porcelain"])
    return {
        "commit": commit,
        # None when git is unavailable; generated outputs are git-ignored and
        # do not make the tree dirty.
        "dirty": None if status is None else bool(status),
    }


def collect() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "sumo": sumo_version(),
        "git": git_state(),
    }

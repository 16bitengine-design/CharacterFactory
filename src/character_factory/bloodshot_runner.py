"""Run and verify a Bloodshot film project from a Bloodshot source checkout.

This adapter deliberately operates on a user-supplied Bloodshot film project.
It does not pretend that a GLB actor has been imported unless the film itself
loads and uses that asset and a separate interoperability fixture validates it.
"""
from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path
from typing import Sequence


def resolve_launcher(checkout: Path, launcher: str | None = None) -> Path:
    """Resolve Bloodshot's repository launcher for the current platform."""
    if launcher:
        candidate = Path(launcher)
        if not candidate.is_absolute():
            candidate = checkout / candidate
    else:
        relative = Path("scripts/bloodshot.cmd" if platform.system() == "Windows" else "scripts/bloodshot")
        candidate = checkout / relative
    if not candidate.is_file():
        raise FileNotFoundError(f"Bloodshot launcher not found: {candidate}")
    return candidate.resolve()


def build_verify_command(launcher: Path, film: str) -> list[str]:
    return [str(launcher), "verify", film]


def build_render_command(launcher: Path, film: str, output: Path) -> list[str]:
    return [str(launcher), "render", film, str(output.resolve())]


def probe_version(launcher: Path) -> str:
    """Return the reported version, or an explicit unknown marker."""
    try:
        result = subprocess.run(
            [str(launcher), "--version"], check=False, capture_output=True,
            text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if result.returncode != 0:
        return "unknown"
    version = (result.stdout or result.stderr).strip()
    return version.splitlines()[0] if version else "unknown"


def run_project(checkout: Path, film: str, output: Path,
                launcher: str | None = None) -> int:
    """Verify a Bloodshot film, render it, and require the output file."""
    checkout = checkout.resolve()
    if not checkout.is_dir():
        raise FileNotFoundError(f"Bloodshot checkout directory not found: {checkout}")
    if not film or not film.strip():
        raise ValueError("Bloodshot film name must not be empty.")
    executable = resolve_launcher(checkout, launcher)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    verified = subprocess.run(build_verify_command(executable, film), cwd=checkout, check=False)
    if verified.returncode != 0:
        return verified.returncode

    rendered = subprocess.run(build_render_command(executable, film, output), cwd=checkout, check=False)
    if rendered.returncode != 0:
        return rendered.returncode
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"Bloodshot returned success but did not create a non-empty output: {output}")
    return 0

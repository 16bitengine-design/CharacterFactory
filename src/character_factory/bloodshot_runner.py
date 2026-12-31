"""Run and verify a Bloodshot film project from a Bloodshot source checkout.

This adapter operates on a user-supplied Bloodshot film project. It does not
claim that a Blender actor was imported; that requires a separate fixture.
"""
from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path


def resolve_launcher(checkout: Path, launcher: str | None = None) -> Path:
    """Resolve Bloodshot's repository launcher for the current platform."""
    candidate = Path(launcher) if launcher else Path(
        "scripts/bloodshot.cmd" if platform.system() == "Windows" else "scripts/bloodshot"
    )
    if not candidate.is_absolute():
        candidate = checkout / candidate
    if not candidate.is_file():
        raise FileNotFoundError(f"Bloodshot launcher not found: {candidate}")
    return candidate.resolve()


def _launcher_prefix(launcher: Path) -> list[str]:
    """Use cmd.exe explicitly for Windows batch launchers."""
    if platform.system() == "Windows" and launcher.suffix.lower() in {".cmd", ".bat"}:
        return [os.environ.get("COMSPEC", "cmd.exe"), "/c", str(launcher)]
    return [str(launcher)]


def build_verify_command(launcher: Path, film: str) -> list[str]:
    return [*_launcher_prefix(launcher), "verify", film]


def build_render_command(launcher: Path, film: str, output: Path) -> list[str]:
    return [*_launcher_prefix(launcher), "render", film, str(output.resolve())]


def run_project(checkout: Path, film: str, output: Path,
                launcher: str | None = None) -> int:
    """Verify a Bloodshot film, render it, and require a non-empty output."""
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

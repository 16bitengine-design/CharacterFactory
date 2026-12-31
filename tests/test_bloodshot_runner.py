from pathlib import Path

import pytest

from character_factory.bloodshot_runner import (
    build_render_command, build_verify_command, probe_version, resolve_launcher,
)


def test_resolves_linux_launcher(tmp_path: Path):
    checkout = tmp_path / "bloodshot"
    launcher = checkout / "scripts" / "bloodshot"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("#!/bin/sh\n", encoding="utf-8")
    assert resolve_launcher(checkout) == launcher.resolve()


def test_missing_launcher_is_reported(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="launcher not found"):
        resolve_launcher(tmp_path)


def test_verify_command_uses_film_name(tmp_path: Path):
    assert build_verify_command(tmp_path / "bloodshot", "copper_relay") == [
        str(tmp_path / "bloodshot"), "verify", "copper_relay"
    ]


def test_render_command_uses_absolute_output(tmp_path: Path):
    command = build_render_command(tmp_path / "bloodshot", "copper_relay", tmp_path / "out.mp4")
    assert command[:3] == [str(tmp_path / "bloodshot"), "render", "copper_relay"]
    assert Path(command[3]).is_absolute()


def test_unknown_version_when_launcher_does_not_report_one(tmp_path: Path):
    launcher = tmp_path / "bloodshot"
    launcher.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
    assert probe_version(launcher) == "unknown"

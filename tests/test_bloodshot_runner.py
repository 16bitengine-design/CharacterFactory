from pathlib import Path
from types import SimpleNamespace

import pytest

from character_factory import bloodshot_runner as runner


def make_checkout(tmp_path: Path) -> Path:
    checkout = tmp_path / "bloodshot"
    launcher = checkout / "scripts" / "bloodshot"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("#!/bin/sh\n", encoding="utf-8")
    return checkout


def test_resolves_linux_launcher(tmp_path: Path):
    checkout = make_checkout(tmp_path)
    assert runner.resolve_launcher(checkout) == (checkout / "scripts" / "bloodshot").resolve()


def test_missing_launcher_is_reported(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="launcher not found"):
        runner.resolve_launcher(tmp_path)


def test_verify_command_uses_film_name(tmp_path: Path):
    assert runner.build_verify_command(tmp_path / "bloodshot", "copper_relay") == [
        str(tmp_path / "bloodshot"), "verify", "copper_relay"
    ]


def test_render_command_uses_absolute_output(tmp_path: Path):
    command = runner.build_render_command(tmp_path / "bloodshot", "copper_relay", tmp_path / "out.mp4")
    assert command[:3] == [str(tmp_path / "bloodshot"), "render", "copper_relay"]
    assert Path(command[3]).is_absolute()


def test_windows_batch_launcher_uses_cmd_exe(tmp_path: Path, monkeypatch):
    launcher = tmp_path / "bloodshot.cmd"
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    command = runner.build_verify_command(launcher, "film")
    assert command == ["cmd.exe", "/c", str(launcher), "verify", "film"]


def test_run_project_verifies_then_renders_and_checks_output(tmp_path: Path, monkeypatch):
    checkout = make_checkout(tmp_path)
    output = tmp_path / "build" / "film.mp4"
    calls = []

    def fake_run(command, cwd, check):
        calls.append(command)
        if command[1] == "render":
            Path(command[3]).write_bytes(b"movie")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    assert runner.run_project(checkout, "film", output) == 0
    assert [call[1] for call in calls] == ["verify", "render"]
    assert output.read_bytes() == b"movie"


def test_failed_verification_prevents_render(tmp_path: Path, monkeypatch):
    checkout = make_checkout(tmp_path)
    calls = []

    def fake_run(command, cwd, check):
        calls.append(command)
        return SimpleNamespace(returncode=3)

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    assert runner.run_project(checkout, "film", tmp_path / "out.mp4") == 3
    assert len(calls) == 1
    assert calls[0][1] == "verify"


def test_success_without_output_is_rejected(tmp_path: Path, monkeypatch):
    checkout = make_checkout(tmp_path)
    monkeypatch.setattr(
        runner.subprocess, "run",
        lambda command, cwd, check: SimpleNamespace(returncode=0),
    )
    with pytest.raises(RuntimeError, match="did not create a non-empty output"):
        runner.run_project(checkout, "film", tmp_path / "out.mp4")

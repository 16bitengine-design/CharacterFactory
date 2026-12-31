from pathlib import Path

import pytest

from character_factory.blender_runner import build_command


def test_build_command_uses_blender_background_and_script(tmp_path: Path, monkeypatch):
    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    script = tmp_path / "export_character.py"
    spec = tmp_path / "spec.json"
    output = tmp_path / "out"
    command = build_command(str(executable), script, spec, output)
    assert command[:3] == [str(executable), "--background", "--python"]
    assert command[3] == str(script)
    assert command[4] == "--"
    assert "--spec" in command
    assert "--output-dir" in command


def test_missing_blender_is_reported(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        build_command("definitely-not-a-real-blender-binary", tmp_path / "script.py", tmp_path / "spec.json", tmp_path)

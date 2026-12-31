from pathlib import Path

import pytest

from character_factory.rig_builder import build_rig_command


def test_build_rig_command_includes_spec_and_output(tmp_path, monkeypatch):
    monkeypatch.setattr("character_factory.rig_builder.shutil.which", lambda name: "/fake/blender")
    spec = tmp_path / "rig.json"
    output = tmp_path / "actor.blend"
    spec.write_text("{}", encoding="utf-8")
    command = build_rig_command("/usr/bin/blender", Path("/repo/blender/build_rig.py"),
                                spec, output, "BodyMesh", "ActorRig")
    assert command[:4] == ["/fake/blender", "--background", "--python", "/repo/blender/build_rig.py"]
    assert "--spec" in command and str(spec.resolve()) in command
    assert "--output" in command and str(output.resolve()) in command
    assert "--mesh-name" in command and "BodyMesh" in command
    assert "--armature-name" in command and "ActorRig" in command


def test_build_rig_command_requires_blender(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_rig_command("definitely-not-a-blender-binary", Path("build_rig.py"),
                          tmp_path / "rig.json", tmp_path / "actor.blend")


def test_runner_rejects_invalid_spec_before_launch(tmp_path, monkeypatch):
    import json
    from character_factory.rig_builder import run_rig_build

    spec = tmp_path / "invalid.json"
    spec.write_text(json.dumps({"anatomy_type": "quadruped", "bones": []}), encoding="utf-8")
    def unexpected_run(*args, **kwargs):
        raise AssertionError("Blender must not launch for an invalid rig specification")
    monkeypatch.setattr("character_factory.rig_builder.subprocess.run", unexpected_run)
    with pytest.raises(ValueError, match="non-empty bones list"):
        run_rig_build(spec, tmp_path / "out.blend", blender="/usr/bin/blender")

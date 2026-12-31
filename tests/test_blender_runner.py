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


def test_rig_builder_can_opt_in_to_spatial_weights(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    command = build_rig_command(
        str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
        tmp_path / "actor.blend", "Body", "ActorRig",
        generate_weights=True, max_influences=3, falloff_power=2.5,
        max_distance=1.2,
    )
    assert "--generate-weights" in command
    assert command[command.index("--max-influences") + 1] == "3"
    assert command[command.index("--falloff-power") + 1] == "2.5"
    assert command[command.index("--max-distance") + 1] == "1.2"


def test_rig_builder_keeps_weight_generation_off_by_default(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    command = build_rig_command(
        str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
        tmp_path / "actor.blend",
    )
    assert "--generate-weights" not in command


def test_rig_builder_passes_reconstruction_glb_to_blender(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    glb = tmp_path / "reconstructed.glb"
    glb.write_bytes(b"glTF")
    command = build_rig_command(
        str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
        tmp_path / "actor.blend", input_glb=glb,
    )
    assert command[command.index("--input-glb") + 1] == str(glb.resolve())


def test_rig_builder_passes_existing_blend_scene_to_blender(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    scene = tmp_path / "scene.blend"
    scene.write_bytes(b"BLENDER")
    command = build_rig_command(
        str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
        tmp_path / "actor.blend", input_blend=scene,
    )
    assert command[command.index("--input-blend") + 1] == str(scene.resolve())


def test_rig_builder_passes_bone_allowlist_to_blender(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    command = build_rig_command(
        str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
        tmp_path / "actor.blend", generate_weights=True,
        allowed_bones=["head", "jaw"],
    )
    assert command[command.index("--allowed-bones") + 1] == "head,jaw"


def test_rig_builder_rejects_empty_bone_allowlist(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="allowed_bones"):
        build_rig_command(
            str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
            tmp_path / "actor.blend", allowed_bones=[],
        )


def test_blender_rig_script_is_valid_python():
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "blender" / "build_rig.py"
    compile(script.read_text(encoding="utf-8"), str(script), "exec")


def test_rig_builder_passes_mesh_part_manifest(tmp_path: Path):
    from character_factory.rig_builder import build_rig_command

    executable = tmp_path / "blender"
    executable.write_text("", encoding="utf-8")
    config = tmp_path / "parts.json"
    config.write_text('{"meshes":[{"name":"Body","mode":"weighted"}]}', encoding="utf-8")
    command = build_rig_command(
        str(executable), tmp_path / "build_rig.py", tmp_path / "rig.json",
        tmp_path / "actor.blend", mesh_config=config,
    )
    assert command[command.index("--mesh-config") + 1] == str(config.resolve())


def test_run_rig_build_rejects_mesh_config_without_source(tmp_path: Path):
    import json
    from character_factory.rig_builder import run_rig_build

    spec = tmp_path / "rig.json"
    spec.write_text(json.dumps({
        "anatomy_type": "quadruped",
        "bones": [{"name": "root", "parent": None, "head": [0, 0, 0], "tail": [0, 0, 1]}],
    }), encoding="utf-8")
    config = tmp_path / "parts.json"
    config.write_text('{"meshes":[{"name":"Body","mode":"weighted"}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="requires --input-glb"):
        run_rig_build(spec, tmp_path / "actor.blend", blender="blender", mesh_config=config)

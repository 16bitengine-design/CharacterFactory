import json
import struct

import pytest

from character_factory.rig_export import run_rigged_glb_export, RigExportError


def _skinned_glb():
    document = {
        "asset": {"version": "2.0"},
        "nodes": [{"name": "ActorMesh", "mesh": 0, "skin": 0}, {"name": "Root"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "JOINTS_0": 1, "WEIGHTS_0": 2}}]}],
        "skins": [{"joints": [1]}],
        "buffers": [{"byteLength": 0}]
    }
    payload = json.dumps(document, separators=(",", ":")).encode("utf-8")
    payload += b" " * ((4 - len(payload) % 4) % 4)
    total = 12 + 8 + len(payload)
    return struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(payload), 0x4E4F534A) + payload


def test_rigged_export_runner_verifies_skin_bindings(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    blend.write_bytes(b"blend")
    output = tmp_path / "actor.glb"

    class Completed:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(command, **kwargs):
        assert "--background" in command
        output.write_bytes(_skinned_glb())
        output.with_suffix(".export-report.json").write_text(json.dumps({
            "status": "passed", "armature": "Rig", "weighted_meshes": ["Body"]
        }), encoding="utf-8")
        return Completed()

    monkeypatch.setattr("character_factory.rig_export.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.rig_export.subprocess.run", fake_run)
    result = run_rigged_glb_export(blend, output, blender="blender")
    assert result["status"] == "structural_skin_export_passed_needs_deformation_review"
    assert result["inspection"]["features"]["weighted_mesh_primitives"] == 1


def test_rigged_export_runner_rejects_blender_failure(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    blend.write_bytes(b"blend")

    class Failed:
        returncode = 1
        stdout = "export failed"
        stderr = ""

    monkeypatch.setattr("character_factory.rig_export.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.rig_export.subprocess.run", lambda *args, **kwargs: Failed())
    with pytest.raises(RigExportError, match="export failed"):
        run_rigged_glb_export(blend, tmp_path / "actor.glb", blender="blender")


def test_rigged_export_runner_requires_existing_blend(tmp_path):
    with pytest.raises(FileNotFoundError, match="Blender project"):
        run_rigged_glb_export(tmp_path / "missing.blend", tmp_path / "actor.glb")

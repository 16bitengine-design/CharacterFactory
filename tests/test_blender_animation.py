from pathlib import Path
import json

import pytest

from character_factory.blender_animation import (
    BlenderAnimationError,
    build_animation_validation_command,
    run_animation_validation,
    validate_animation_report,
)


def test_command_opens_blend_in_background(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    blend.write_bytes(b"blend")
    script = tmp_path / "validate.py"
    script.write_text("# fixture", encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_animation.shutil.which", lambda name: "/fake/blender")
    command = build_animation_validation_command("blender", blend, script, tmp_path / "report.json")
    assert command[:3] == ["/fake/blender", "--background", str(blend.resolve())]
    assert command[-3:] == ["--", "--report", str((tmp_path / "report.json").resolve())]


def test_command_requires_existing_blend(tmp_path, monkeypatch):
    monkeypatch.setattr("character_factory.blender_animation.shutil.which", lambda name: "/fake/blender")
    with pytest.raises(FileNotFoundError, match="project not found"):
        build_animation_validation_command("blender", tmp_path / "missing.blend", Path("script.py"), tmp_path / "r.json")


def test_report_requires_real_action_curves_and_keyframes():
    report = {
        "schema_version": "1.0", "status": "passed",
        "actions": [{"name": "Walk", "status": "passed", "fcurve_count": 3, "keyframe_count": 24,
                     "evaluation": {"status": "passed", "owner_count": 1,
                                    "max_transform_delta": 0.3, "moving_channels": ["bone:upper"],
                                    "deforming_meshes": [{"mesh": "Body", "deformed": True}],
                                    "max_mesh_vertex_displacement": 0.12}}],
        "scope": ["curve inspection only"],
    }
    result = validate_animation_report(report)
    assert result["action_count"] == 1
    assert result["actions"][0]["name"] == "Walk"
    assert result["actions"][0]["evaluation"]["deforming_meshes"][0]["deformed"] is True


@pytest.mark.parametrize("action", [
    {"name": "Walk", "status": "passed", "fcurve_count": 0, "keyframe_count": 24},
    {"name": "Walk", "status": "passed", "fcurve_count": 2, "keyframe_count": 1},
    {"name": "Walk", "status": "failed", "fcurve_count": 2, "keyframe_count": 12},
])
def test_report_rejects_invalid_action(action):
    with pytest.raises(BlenderAnimationError):
        validate_animation_report({"schema_version": "1.0", "status": "passed", "actions": [action]})


def test_runner_rejects_success_without_report(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    blend.write_bytes(b"blend")
    script = Path(__file__).resolve().parents[1] / "blender" / "validate_animation.py"
    monkeypatch.setattr("character_factory.blender_animation.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.blender_animation.subprocess.run",
                        lambda *a, **k: type("P", (), {"returncode": 0})())
    with pytest.raises(BlenderAnimationError, match="did not create"):
        run_animation_validation(blend, tmp_path / "missing.json")

def test_report_rejects_assigned_action_with_no_evaluated_movement():
    action = {"name": "Idle", "status": "passed", "fcurve_count": 3, "keyframe_count": 12,
              "evaluation": {"status": "passed", "owner_count": 1,
                             "max_transform_delta": 0.0, "moving_channels": []}}
    with pytest.raises(BlenderAnimationError, match="no measurable transform change"):
        validate_animation_report({"schema_version": "1.0", "status": "passed", "actions": [action]})


def test_report_allows_unassigned_library_clip_with_structural_evidence():
    action = {"name": "LibraryWalk", "status": "passed", "fcurve_count": 3, "keyframe_count": 12,
              "evaluation": {"status": "not_evaluated_no_active_owner", "owner_count": 0,
                             "max_transform_delta": None, "moving_channels": []}}
    assert validate_animation_report({"schema_version": "1.0", "status": "passed",
                                      "actions": [action]})["status"] == "passed"




def test_animation_report_preserves_frame_range_for_motion_manifest_checks():
    action = {"name": "Walk", "status": "passed", "frame_start": 1.0, "frame_end": 25.0,
              "fcurve_count": 3, "keyframe_count": 12,
              "evaluation": {"status": "not_evaluated_no_active_owner", "owner_count": 0,
                             "max_transform_delta": None, "moving_channels": []}}
    result = validate_animation_report({"schema_version": "1.0", "status": "passed", "actions": [action]})
    assert result["actions"][0]["frame_start"] == 1.0
    assert result["actions"][0]["frame_end"] == 25.0

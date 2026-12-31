from pathlib import Path
import json

import pytest

from character_factory.blender_smoke_test import build_rig_smoke_test_command, run_rig_smoke_test


def test_smoke_test_command_uses_background_blender(tmp_path, monkeypatch):
    monkeypatch.setattr("character_factory.blender_smoke_test.shutil.which", lambda name: "/fake/blender")
    command = build_rig_smoke_test_command("blender", Path("blender/smoke_test_rig_builder.py"), tmp_path / "report.json")
    assert command[:3] == ["/fake/blender", "--background", "--python"]
    assert "--report" in command
    assert str((tmp_path / "report.json").resolve()) in command


def test_smoke_test_command_requires_blender():
    with pytest.raises(FileNotFoundError):
        build_rig_smoke_test_command("not-a-blender-executable", Path("smoke.py"), Path("report.json"))


def test_runner_rejects_success_without_report(tmp_path, monkeypatch):
    monkeypatch.setattr("character_factory.blender_smoke_test.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.blender_smoke_test.subprocess.run", lambda *a, **k: type("P", (), {"returncode": 0})())
    with pytest.raises(RuntimeError, match="did not create"):
        run_rig_smoke_test(tmp_path / "missing.json")


def test_runner_rejects_incomplete_report(tmp_path, monkeypatch):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"status": "passed", "checks": {}}), encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_smoke_test.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.blender_smoke_test.subprocess.run", lambda *a, **k: type("P", (), {"returncode": 0})())
    with pytest.raises(RuntimeError, match="missing passing runtime checks"):
        run_rig_smoke_test(report)


def test_runner_accepts_complete_multibone_roundtrip_report(tmp_path, monkeypatch):
    report = tmp_path / "report.json"
    required = {
        "weighted_body_has_armature_modifier",
        "weighted_body_vertices_have_normalized_weights",
        "lower_and_upper_bones_both_influence_body",
        "lower_bone_pose_deforms_body",
        "upper_bone_pose_deforms_body",
        "rigid_eye_is_bone_parented",
        "rigid_eye_has_no_armature_modifier",
        "rigid_eye_moves_under_pose",
        "glb_export_created_nonempty_file",
        "glb_roundtrip_restored_armature",
        "glb_roundtrip_restored_skinned_body",
        "glb_roundtrip_preserved_bone_names",
        "glb_roundtrip_preserved_vertex_groups",
        "action_curves_have_keyframes",
        "action_evaluates_pose_change",
        "action_evaluates_skinned_mesh_deformation",
        "action_loop_endpoints_are_continuous",
        "configured_foot_contact_has_no_sliding",
        "facial_bone_and_shape_key_controls_deform_geometry",
        "facial_expressions_and_visemes_deform_geometry",
        "facial_controls_restore_neutral_state",
        "facial_custom_property_controls_drive_geometry",
        "phoneme_timeline_creates_blender_actions",
        "explicit_anatomy_specific_motion_actions_created",
        "applied_lipsync_action_animates_facial_geometry",
        "dialogue_audio_attached_to_blender_timeline",
        "dialogue_audio_hash_mismatch_is_rejected",
    }
    report.write_text(json.dumps({
        "status": "passed",
        "checks": {name: True for name in required},
    }), encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_smoke_test.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.blender_smoke_test.subprocess.run", lambda *a, **k: type("P", (), {"returncode": 0})())
    assert run_rig_smoke_test(report) == 0


def test_runner_rejects_failed_roundtrip_check(tmp_path, monkeypatch):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({
        "status": "passed",
        "checks": {"glb_roundtrip_restored_skinned_body": False},
    }), encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_smoke_test.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.blender_smoke_test.subprocess.run", lambda *a, **k: type("P", (), {"returncode": 0})())
    with pytest.raises(RuntimeError, match="missing passing runtime checks"):
        run_rig_smoke_test(report)

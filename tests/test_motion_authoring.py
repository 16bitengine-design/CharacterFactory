import json
import pytest

from character_factory.motion_authoring import (
    MotionAuthoringError, validate_motion_authoring, run_motion_authoring,
)


def _manifest():
    return {
        "schema_version": "1.0", "character_id": "actor-01",
        "anatomy_type": "quadruped",
        "clips": [{
            "id": "ear-alert", "action_name": "EarAlert", "category": "expression",
            "loop": False,
            "frames": [
                {"frame": 1, "bones": {"ear.L": {"rotation_euler": [0, 0, 0]}}},
                {"frame": 8, "bones": {"ear.L": {"rotation_euler": [0, 0, 0.35]}}},
                {"frame": 16, "bones": {"ear.L": {"rotation_euler": [0, 0, 0]}}},
            ],
        }],
    }


def test_validates_explicit_anatomy_neutral_motion_keyframes():
    result = validate_motion_authoring(_manifest(), "actor-01")
    assert result["clip_count"] == 1
    assert result["clips"][0]["bone_names"] == ["ear.L"]
    assert result["clips"][0]["frame_end"] == 16.0


def test_rejects_unknown_bone_transform_channel():
    data = _manifest()
    data["clips"][0]["frames"][0]["bones"]["ear.L"] = {"scale_xyz": [1, 1, 1]}
    with pytest.raises(MotionAuthoringError, match="invalid 'scale_xyz'"):
        validate_motion_authoring(data)


def test_rejects_non_finite_transform_values():
    data = _manifest()
    data["clips"][0]["frames"][1]["bones"]["ear.L"]["rotation_euler"] = [0, float("nan"), 0]
    with pytest.raises(MotionAuthoringError, match="finite"):
        validate_motion_authoring(data)


def test_rejects_non_increasing_frames():
    data = _manifest()
    data["clips"][0]["frames"][1]["frame"] = 1
    with pytest.raises(MotionAuthoringError, match="strictly increasing"):
        validate_motion_authoring(data)


def test_rejects_loop_with_mismatched_endpoint_pose():
    data = _manifest()
    data["clips"][0]["loop"] = True
    data["clips"][0]["frames"][-1]["bones"]["ear.L"]["rotation_euler"] = [0, 0, 0.2]
    with pytest.raises(MotionAuthoringError, match="loop endpoint values differ"):
        validate_motion_authoring(data)


def test_accepts_loop_with_matching_endpoint_pose():
    data = _manifest()
    data["clips"][0]["loop"] = True
    data["clips"][0]["frames"][-1]["bones"]["ear.L"]["rotation_euler"] = [0, 0, 0]
    result = validate_motion_authoring(data)
    assert result["clips"][0]["loop"] is True


def test_rejects_character_identity_mismatch():
    with pytest.raises(MotionAuthoringError, match="does not match"):
        validate_motion_authoring(_manifest(), "other")


def test_run_motion_authoring_checks_blender_outputs(tmp_path, monkeypatch):
    blend = tmp_path / "source.blend"
    blend.write_bytes(b"blend")
    manifest = tmp_path / "motion.json"
    manifest.write_text(json.dumps(_manifest()), encoding="utf-8")
    output = tmp_path / "out.blend"
    report = tmp_path / "report.json"

    monkeypatch.setattr("character_factory.motion_authoring.shutil.which", lambda name: "/fake/blender")
    def fake_run(command, check=False):
        output.write_bytes(b"new blend")
        report.write_text(json.dumps({
            "status": "passed", "character_id": "actor-01", "anatomy_type": "quadruped",
            "created_action_count": 1, "actions": [{"action_name": "EarAlert",
                "frame_start": 1.0, "frame_end": 16.0, "fcurve_count": 3, "keyframe_count": 9}]
        }), encoding="utf-8")
        class Completed:
            returncode = 0
        return Completed()
    monkeypatch.setattr("character_factory.motion_authoring.subprocess.run", fake_run)
    result = run_motion_authoring(blend, manifest, output, report)
    assert result["status"] == "passed"
    assert result["clip_count"] == 1


def test_run_motion_authoring_fails_when_blender_omits_action(tmp_path, monkeypatch):
    blend = tmp_path / "source.blend"
    blend.write_bytes(b"blend")
    manifest = tmp_path / "motion.json"
    manifest.write_text(json.dumps(_manifest()), encoding="utf-8")
    output = tmp_path / "out.blend"
    report = tmp_path / "report.json"
    monkeypatch.setattr("character_factory.motion_authoring.shutil.which", lambda name: "/fake/blender")
    def fake_run(command, check=False):
        output.write_bytes(b"new blend")
        report.write_text(json.dumps({
            "status": "passed", "character_id": "actor-01", "anatomy_type": "quadruped",
            "created_action_count": 0, "actions": []
        }), encoding="utf-8")
        class Completed:
            returncode = 0
        return Completed()
    monkeypatch.setattr("character_factory.motion_authoring.subprocess.run", fake_run)
    with pytest.raises(MotionAuthoringError, match="every declared"):
        run_motion_authoring(blend, manifest, output, report)

import json
import struct
import zipfile

import pytest

from character_factory.actor_package import (
    ActorPackageError, REQUIRED_CHECKS, REQUIRED_ROLES, assemble_actor_package,
)


def _glb(path):
    document = {
        "asset": {"version": "2.0"},
        "nodes": [{"name": "Root"}, {"name": "Actor", "mesh": 0, "skin": 0}],
        "meshes": [{"primitives": [{
            "attributes": {"POSITION": 0, "JOINTS_0": 1, "WEIGHTS_0": 2},
            "targets": [{}],
        }]}],
        "materials": [{"name": "ActorMaterial"}],
        "skins": [{"joints": [0]}],
        "animations": [{"channels": [{"sampler": 0, "target": {"node": 1, "path": "translation"}}]}],
    }
    encoded = json.dumps(document, separators=(",", ":")).encode()
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total = 20 + len(encoded)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, total)
                     + struct.pack("<II", len(encoded), 0x4E4F534A) + encoded)


def _fixture(tmp_path):
    root = tmp_path / "actor"
    root.mkdir()
    files = {}
    for role in REQUIRED_ROLES:
        name = role + ".dat"
        (root / name).write_text(role, encoding="utf-8")
        files[role] = name
    _glb(root / files["glb_export"])
    facial = {
        "schema_version": "1.0", "character_id": "actor-01",
        "anatomy": {"family": "quadruped"},
        "features": [{"id": "jaw", "type": "jaw"}, {"id": "eyes", "type": "eye"}],
        "controls": [
            {"id": "jaw-open", "feature_id": "jaw", "target_type": "bone", "target": "Jaw", "min": 0, "max": 1, "neutral": 0},
            {"id": "eye-wide", "feature_id": "eyes", "target_type": "shape_key", "target": "EyeWide", "min": 0, "max": 1, "neutral": 0}
        ],
        "expressions": [{"id": "alert", "pose": {"jaw-open": 0.2, "eye-wide": 1}}],
        "visemes": {"closed": {"jaw-open": 0}, "open": {"jaw-open": 1}, "wide": {"jaw-open": 0.7}, "rounded": {"jaw-open": 0.4}, "teeth": {"jaw-open": 0.15}},
        "phoneme_map": {"M": "closed", "AA": "open", "IY": "wide", "UW": "rounded", "F": "teeth"},
        "symmetry": {"control_pairs": []}
    }
    (root / files["facial_rig"]).write_text(json.dumps(facial), encoding="utf-8")
    facial_runtime = {
        "schema_version": "1.0", "status": "passed", "character_id": "actor-01",
        "anatomy_family": "quadruped",
        "controls": [{"control_id": "jaw-open", "geometry_changed": True},
                     {"control_id": "eye-wide", "geometry_changed": True}],
        "poses": [
            {"group": "expressions", "id": "alert", "geometry_changed": True},
            {"group": "visemes", "id": "closed", "geometry_changed": False, "neutral_equivalent": True},
            {"group": "visemes", "id": "open", "geometry_changed": True},
            {"group": "visemes", "id": "wide", "geometry_changed": True},
            {"group": "visemes", "id": "rounded", "geometry_changed": True},
            {"group": "visemes", "id": "teeth", "geometry_changed": True},
        ],
        "neutral_state_restored": True,
    }
    (root / files["facial_runtime_report"]).write_text(json.dumps(facial_runtime), encoding="utf-8")
    motion_library = {
        "schema_version": "1.0",
        "character_id": "actor-01",
        "anatomy_families": ["quadruped"],
        "retarget_profiles": [],
        "clips": [
            {"id": "walk", "action_name": "Walk", "category": "locomotion", "frame_start": 1, "frame_end": 25, "fps": 24, "keyframe_count": 8, "loop": {"enabled": True, "seamless_verified": True}, "root_motion": {"enabled": False}},
            {"id": "signal", "action_name": "Signal", "category": "gesture", "frame_start": 1, "frame_end": 20, "fps": 24, "keyframe_count": 6, "loop": {"enabled": False}, "root_motion": {"enabled": False}},
            {"id": "alert", "action_name": "Alert", "category": "expression", "frame_start": 1, "frame_end": 16, "fps": 24, "keyframe_count": 5, "loop": {"enabled": False}, "root_motion": {"enabled": False}},
            {"id": "greet", "action_name": "Greet", "category": "interaction", "frame_start": 1, "frame_end": 32, "fps": 24, "keyframe_count": 7, "loop": {"enabled": False}, "root_motion": {"enabled": False}},
        ],
    }
    (root / files["motion_library"]).write_text(json.dumps(motion_library), encoding="utf-8")
    evidence = root / "evidence.json"
    evidence.write_text('{"fixture":"passed"}', encoding="utf-8")
    files["evidence"] = "evidence.json"
    manifest = {
        "schema_version": "1.0", "character_id": "actor-01",
        "display_name": "Test Actor", "anatomy": {"type": "quadruped"},
        "source_design": {"kind": "reference"}, "capabilities": {
            "body_animation": True, "facial_animation": True, "speech_lipsync": True
        }, "assets": {}, "validation": {"status": "passed"},
        "package_files": [
            {"role": role, "path": name, "license": "CC0-1.0", "source": "test fixture"}
            for role, name in files.items()
        ],
    }
    manifest_path = root / "character.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report = {
        "character_id": "actor-01",
        "review": {"status": "approved", "reviewer": "QA fixture", "reviewed_at": "2026-12-31T00:00:00Z"},
        "checks": [{"id": check, "status": "passed", "evidence": ["facial_runtime_report.dat" if check in {"facial_expressions", "viseme_coverage"} else "evidence.json"]} for check in REQUIRED_CHECKS],
    }
    report_path = root / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    return manifest_path, report_path


def test_assembles_complete_evidence_gated_actor_package(tmp_path):
    manifest, report = _fixture(tmp_path)
    output = tmp_path / "actor.zip"
    result = assemble_actor_package(manifest, report, output)
    assert result["status"] == "accepted_reusable_actor"
    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
        assert "character.json" in names
        assert "validation/report.json" in names
        assert "package-manifest.json" in names
        assert "assets/evidence.json" in names
        package_manifest = json.loads(archive.read("package-manifest.json"))
        assert package_manifest["package_status"] == "accepted_reusable_actor"
        assert package_manifest["acceptance"]["motion_library"]["clip_count"] == 4
        assert package_manifest["acceptance"]["facial_rig"]["viseme_count"] == 5
        assert package_manifest["acceptance"]["facial_runtime"]["neutral_state_restored"] is True


def test_rejects_unapproved_human_review(tmp_path):
    manifest, report = _fixture(tmp_path)
    data = json.loads(report.read_text())
    data["review"]["status"] = "needs_review"
    report.write_text(json.dumps(data))
    with pytest.raises(ActorPackageError, match="human review"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_missing_required_actor_test(tmp_path):
    manifest, report = _fixture(tmp_path)
    data = json.loads(report.read_text())
    data["checks"] = [item for item in data["checks"] if item["id"] != "audio_lipsync"]
    report.write_text(json.dumps(data))
    with pytest.raises(ActorPackageError, match="missing checks"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_missing_asset_role(tmp_path):
    manifest, report = _fixture(tmp_path)
    data = json.loads(manifest.read_text())
    data["package_files"] = [item for item in data["package_files"] if item["role"] != "facial_rig"]
    manifest.write_text(json.dumps(data))
    with pytest.raises(ActorPackageError, match="required asset roles"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_traversal_in_asset_path(tmp_path):
    manifest, report = _fixture(tmp_path)
    data = json.loads(manifest.read_text())
    data["package_files"][0]["path"] = "../outside"
    manifest.write_text(json.dumps(data))
    with pytest.raises(ActorPackageError, match="safe package-relative"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_symlinked_asset(tmp_path):
    manifest, report = _fixture(tmp_path)
    root = manifest.parent
    target = tmp_path / "outside.txt"
    target.write_text("external", encoding="utf-8")
    link = root / "linked-asset.dat"
    link.symlink_to(target)
    data = json.loads(manifest.read_text())
    data["package_files"][0]["path"] = link.name
    manifest.write_text(json.dumps(data))
    with pytest.raises(ActorPackageError, match="symlinks"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")

def test_rejects_facial_runtime_report_with_missing_geometry_evidence(tmp_path):
    manifest, report = _fixture(tmp_path)
    runtime_path = manifest.parent / "facial_runtime_report.dat"
    runtime = json.loads(runtime_path.read_text())
    runtime["controls"][0]["geometry_changed"] = False
    runtime_path.write_text(json.dumps(runtime))
    with pytest.raises(ActorPackageError, match="Every facial control"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_facial_runtime_report_identity_mismatch(tmp_path):
    manifest, report = _fixture(tmp_path)
    runtime_path = manifest.parent / "facial_runtime_report.dat"
    runtime = json.loads(runtime_path.read_text())
    runtime["character_id"] = "other-actor"
    runtime_path.write_text(json.dumps(runtime))
    with pytest.raises(ActorPackageError, match="match the actor identity"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_facial_rig_without_phoneme_mapping(tmp_path):
    manifest, report = _fixture(tmp_path)
    facial_path = manifest.parent / "facial_rig.dat"
    facial = json.loads(facial_path.read_text())
    facial.pop("phoneme_map", None)
    facial_path.write_text(json.dumps(facial))
    with pytest.raises(ActorPackageError, match="phoneme_map"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")


def test_rejects_incomplete_facial_runtime_pose_coverage(tmp_path):
    manifest, report = _fixture(tmp_path)
    runtime_path = manifest.parent / "facial_runtime_report.dat"
    runtime = json.loads(runtime_path.read_text())
    runtime["poses"] = [item for item in runtime["poses"] if item["id"] != "rounded"]
    runtime_path.write_text(json.dumps(runtime))
    with pytest.raises(ActorPackageError, match="coverage does not match"):
        assemble_actor_package(manifest, report, tmp_path / "bad.zip")

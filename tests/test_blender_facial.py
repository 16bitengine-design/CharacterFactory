import json
from pathlib import Path

import pytest

from character_factory.blender_facial import (
    BlenderFacialRigError, validate_facial_report, run_facial_validation,
)


def _report():
    return {
        "schema_version": "1.0", "status": "passed", "character_id": "avian-01",
        "anatomy_family": "avian", "neutral_state_restored": True,
        "controls": [{"control_id": "beak", "geometry_changed": True}],
        "poses": [{"group": "visemes", "id": "closed", "geometry_changed": False, "neutral_equivalent": True}],
        "scope": ["runtime evidence"],
    }


def test_validates_blender_facial_evidence():
    result = validate_facial_report(_report())
    assert result["status"] == "passed"
    assert result["control_count"] == 1
    assert result["pose_count"] == 1


def test_rejects_control_without_geometry_change():
    report = _report()
    report["controls"][0]["geometry_changed"] = False
    with pytest.raises(BlenderFacialRigError, match="no measurable geometry"):
        validate_facial_report(report)


def test_accepts_neutral_equivalent_closed_viseme():
    assert validate_facial_report(_report())["pose_count"] == 1


def test_rejects_failed_neutral_restoration():
    report = _report()
    report["neutral_state_restored"] = False
    with pytest.raises(BlenderFacialRigError, match="restore"):
        validate_facial_report(report)


def test_runner_rejects_missing_blend(tmp_path, monkeypatch):
    monkeypatch.setattr("character_factory.blender_facial.shutil.which", lambda name: "/fake/blender")
    with pytest.raises(FileNotFoundError, match="project not found"):
        run_facial_validation(tmp_path / "missing.blend", tmp_path / "face.json", tmp_path / "report.json")


def test_runner_rejects_missing_manifest(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    blend.write_bytes(b"blend")
    monkeypatch.setattr("character_factory.blender_facial.shutil.which", lambda name: "/fake/blender")
    with pytest.raises(FileNotFoundError, match="manifest not found"):
        run_facial_validation(blend, tmp_path / "missing.json", tmp_path / "report.json")

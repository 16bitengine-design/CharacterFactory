import copy

import pytest

from character_factory.facial_rig import FacialRigError, validate_facial_rig


def _manifest():
    return {
        "schema_version": "1.0",
        "character_id": "avian-01",
        "anatomy": {"family": "avian", "articulation": ["beak", "jaw_hinge"]},
        "features": [
            {"id": "beak-upper", "type": "beak"},
            {"id": "beak-lower", "type": "beak"},
            {"id": "eyes", "type": "eye"},
        ],
        "controls": [
            {"id": "beak-open", "feature_id": "beak-lower", "target_type": "bone", "target": "BeakLower", "min": 0, "max": 1, "neutral": 0},
            {"id": "eye-squint", "feature_id": "eyes", "target_type": "shape_key", "target": "EyeSquint", "min": 0, "max": 1, "neutral": 0},
        ],
        "expressions": [
            {"id": "alert", "pose": {"beak-open": 0.2, "eye-squint": 0}},
            {"id": "suspicious", "pose": {"beak-open": 0, "eye-squint": 0.8}},
        ],
        "visemes": {
            "closed": {"beak-open": 0},
            "open": {"beak-open": 1},
            "wide": {"beak-open": 0.6},
            "rounded": {"beak-open": 0.35},
            "teeth": {"beak-open": 0.15},
        },
        "symmetry": {"control_pairs": []},
    }


def test_validates_anatomy_neutral_beak_rig():
    result = validate_facial_rig(_manifest(), "avian-01")
    assert result["anatomy_family"] == "avian"
    assert result["control_count"] == 2
    assert result["viseme_count"] == 5


def test_rejects_missing_viseme_coverage():
    data = _manifest()
    del data["visemes"]["rounded"]
    with pytest.raises(FacialRigError, match="viseme coverage"):
        validate_facial_rig(data)


def test_rejects_control_referencing_unknown_feature():
    data = _manifest()
    data["controls"][0]["feature_id"] = "imaginary"
    with pytest.raises(FacialRigError, match="feature_id"):
        validate_facial_rig(data)


def test_rejects_pose_outside_control_range():
    data = _manifest()
    data["visemes"]["open"]["beak-open"] = 2
    with pytest.raises(FacialRigError, match="outside"):
        validate_facial_rig(data)


def test_rejects_duplicate_control_ids():
    data = _manifest()
    data["controls"][1]["id"] = data["controls"][0]["id"]
    with pytest.raises(FacialRigError, match="unique"):
        validate_facial_rig(data)


def test_rejects_character_identity_mismatch():
    with pytest.raises(FacialRigError, match="does not match"):
        validate_facial_rig(_manifest(), "another-actor")


def test_rejects_invalid_symmetry_pair():
    data = _manifest()
    data["symmetry"]["control_pairs"] = [["beak-open", "missing"]]
    with pytest.raises(FacialRigError, match="symmetry pair"):
        validate_facial_rig(data)

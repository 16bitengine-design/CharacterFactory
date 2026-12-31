import json

import pytest

from character_factory.motion_library import MotionLibraryError, validate_motion_library


def _library():
    return {
        "schema_version": "1.0",
        "character_id": "actor-01",
        "anatomy_families": ["quadruped", "mechanical"],
        "clips": [
            {"id": "walk", "action_name": "Walk", "category": "locomotion", "frame_start": 1, "frame_end": 25, "fps": 24, "keyframe_count": 12, "loop": {"enabled": True, "seamless_verified": True}, "root_motion": {"enabled": True, "mode": "in_place"}, "anatomy_families": ["quadruped"]},
            {"id": "wave", "action_name": "Signal", "category": "gesture", "frame_start": 1, "frame_end": 20, "fps": 24, "keyframe_count": 8, "loop": {"enabled": False}, "root_motion": {"enabled": False}},
            {"id": "alert", "action_name": "Alert", "category": "expression", "frame_start": 1, "frame_end": 16, "fps": 24, "keyframe_count": 6, "loop": {"enabled": False}, "root_motion": {"enabled": False}},
            {"id": "greet", "action_name": "Greet", "category": "interaction", "frame_start": 1, "frame_end": 32, "fps": 24, "keyframe_count": 10, "loop": {"enabled": False}, "root_motion": {"enabled": False}},
        ],
        "retarget_profiles": [{"id": "quad-to-mech", "source_anatomy": "quadruped", "target_anatomy": "mechanical", "mapping_asset": "retarget/quad-mech.json"}],
    }


def test_validates_motion_library_and_reports_coverage():
    result = validate_motion_library(_library(), "actor-01")
    assert result["clip_count"] == 4
    assert result["category_coverage"] == ["expression", "gesture", "interaction", "locomotion"]
    assert result["retarget_profile_count"] == 1
    assert result["clips"][0]["duration_seconds"] == 1.0


def test_rejects_unverified_loop():
    data = _library()
    data["clips"][0]["loop"]["seamless_verified"] = False
    with pytest.raises(MotionLibraryError, match="seamless loop"):
        validate_motion_library(data)


def test_rejects_missing_category_coverage():
    data = _library()
    data["clips"] = data["clips"][:-1]
    with pytest.raises(MotionLibraryError, match="category coverage"):
        validate_motion_library(data)


def test_rejects_duplicate_action_names():
    data = _library()
    data["clips"][1]["action_name"] = "Walk"
    with pytest.raises(MotionLibraryError, match="unique"):
        validate_motion_library(data)


def test_rejects_invalid_retarget_anatomy():
    data = _library()
    data["retarget_profiles"][0]["target_anatomy"] = "human_only"
    with pytest.raises(MotionLibraryError, match="distinct supported anatomy"):
        validate_motion_library(data)


def test_rejects_character_identity_mismatch():
    with pytest.raises(MotionLibraryError, match="does not match"):
        validate_motion_library(_library(), "another-actor")

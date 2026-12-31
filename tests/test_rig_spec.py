import pytest

from character_factory.rig_spec import validate_rig_spec


def minimal_rig():
    return {
        "anatomy_type": "quadruped",
        "bones": [
            {"name": "root", "parent": None, "head": [0, 0, 0], "tail": [0, 0, 1], "deform": False},
            {"name": "spine", "parent": "root", "head": [0, 0, 1], "tail": [0, 0, 2]},
            {"name": "tail_01", "parent": "spine", "head": [0, 0, 1.5], "tail": [0, -1, 1.5]},
        ],
    }


def test_validates_non_humanoid_rig_hierarchy():
    result = validate_rig_spec(minimal_rig())
    assert result["anatomy_type"] == "quadruped"
    assert [bone["name"] for bone in result["bones"]] == ["root", "spine", "tail_01"]


def test_rejects_missing_parent():
    spec = minimal_rig()
    spec["bones"][1]["parent"] = "missing"
    with pytest.raises(ValueError, match="missing parent"):
        validate_rig_spec(spec)


def test_rejects_parent_cycle():
    spec = minimal_rig()
    spec["bones"][1]["parent"] = "tail_01"
    spec["bones"][2]["parent"] = "spine"
    with pytest.raises(ValueError, match="exactly one root"):
        validate_rig_spec(spec)


def test_rejects_zero_length_bone():
    spec = minimal_rig()
    spec["bones"][1]["tail"] = spec["bones"][1]["head"]
    with pytest.raises(ValueError, match="non-zero length"):
        validate_rig_spec(spec)


def test_rejects_duplicate_names():
    spec = minimal_rig()
    spec["bones"][2]["name"] = "spine"
    with pytest.raises(ValueError, match="Duplicate bone name"):
        validate_rig_spec(spec)


def test_rejects_unknown_anatomy():
    spec = minimal_rig()
    spec["anatomy_type"] = "unknown"
    with pytest.raises(ValueError, match="Unknown anatomy profile"):
        validate_rig_spec(spec)

import pytest

from character_factory.mesh_parts import validate_mesh_parts_config


def test_validates_weighted_and_rigid_mesh_parts():
    result = validate_mesh_parts_config({
        "schema_version": "1.0",
        "meshes": [
            {"name": "Body", "mode": "weighted", "allowed_bones": ["spine", "head"]},
            {"name": "Eye", "mode": "rigid", "attach_bone": "head"},
        ],
    })
    assert result["meshes"][0]["allowed_bones"] == ["spine", "head"]
    assert result["meshes"][1]["attach_bone"] == "head"


@pytest.mark.parametrize("parts", [
    [],
    [{"name": "Body", "mode": "guess"}],
    [{"name": "Body", "mode": "rigid"}],
    [{"name": "Body", "mode": "weighted", "allowed_bones": []}],
    [{"name": "Body", "mode": "weighted", "allowed_bones": ["head", "head"]}],
    [{"name": "Eye", "mode": "rigid", "attach_bone": "head", "allowed_bones": ["head"]}],
    [{"name": "Body", "mode": "weighted"}, {"name": "Body", "mode": "rigid", "attach_bone": "head"}],
])
def test_rejects_invalid_mesh_part_policies(parts):
    with pytest.raises(ValueError):
        validate_mesh_parts_config({"meshes": parts})


def test_rejects_non_object_config():
    with pytest.raises(ValueError, match="JSON object"):
        validate_mesh_parts_config([])

import pytest

from character_factory.skinning import nearest_segment_weights, point_segment_distance


BONES = [
    {"name": "spine", "head": (0, 0, 0), "tail": (0, 0, 2), "deform": True},
    {"name": "tail", "head": (0, 0, 0), "tail": (0, -2, 0), "deform": True},
    {"name": "root", "head": (0, 0, -1), "tail": (0, 0, 0), "deform": False},
]


def test_point_segment_distance_uses_closest_point():
    assert point_segment_distance((1, 0, 1), (0, 0, 0), (0, 0, 2)) == pytest.approx(1)


def test_weights_are_normalized_and_exclude_non_deform_bones():
    result = nearest_segment_weights((0.1, 0, 0.8), BONES)
    assert set(result) == {"spine", "tail"}
    assert sum(result.values()) == pytest.approx(1.0)


def test_exact_bone_overlap_gets_full_weight():
    result = nearest_segment_weights((0, 0, 1), BONES)
    assert result == {"spine": 1.0}


def test_max_influences_is_respected():
    result = nearest_segment_weights((0.5, 0.5, 0.5), BONES, max_influences=1)
    assert len(result) == 1
    assert sum(result.values()) == pytest.approx(1.0)


def test_max_distance_can_leave_vertex_unweighted():
    assert nearest_segment_weights((50, 50, 50), BONES, max_distance=0.1) == {}


def test_rejects_invalid_parameters_and_empty_deform_bones():
    with pytest.raises(ValueError, match="max_influences"):
        nearest_segment_weights((0, 0, 0), BONES, max_influences=0)
    with pytest.raises(ValueError, match="no deform bones"):
        nearest_segment_weights((0, 0, 0), [{"name": "root", "head": (0,0,0), "tail": (0,0,1), "deform": False}])


def test_allowed_bones_prevent_cross_region_influences():
    result = nearest_segment_weights(
        (0.2, 0, 0.8), BONES, allowed_bones=["tail"]
    )
    assert result == {"tail": 1.0}


def test_allowed_bones_reject_unknown_names():
    with pytest.raises(ValueError, match="Unknown allowed bone"):
        nearest_segment_weights((0, 0, 0), BONES, allowed_bones=["ear"])


def test_allowed_bones_reject_non_deform_bones():
    with pytest.raises(ValueError, match="Unknown allowed bone"):
        nearest_segment_weights((0, 0, 0), BONES, allowed_bones=["root"])


def test_allowed_bones_cannot_be_empty():
    with pytest.raises(ValueError, match="allowed_bones"):
        nearest_segment_weights((0, 0, 0), BONES, allowed_bones=[])

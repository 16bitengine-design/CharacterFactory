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
    with pytest.raises(ValueError, match="not deform bones"):
        nearest_segment_weights((0, 0, 0), BONES, allowed_bones=["root"])


def test_allowed_bones_cannot_be_empty():
    with pytest.raises(ValueError, match="allowed_bones"):
        nearest_segment_weights((0, 0, 0), BONES, allowed_bones=[])


def test_smooth_vertex_weights_reduces_edge_noise_and_preserves_normalization():
    from character_factory.skinning import smooth_vertex_weights

    source = [
        {"left": 1.0},
        {"right": 1.0},
        {"right": 1.0},
    ]
    result = smooth_vertex_weights(source, [[1], [0, 2], [1]], iterations=1, factor=0.5)
    assert result[0]["left"] == pytest.approx(0.75)
    assert result[0]["right"] == pytest.approx(0.25)
    assert all(sum(row.values()) == pytest.approx(1.0) for row in result)


def test_smoothing_respects_influence_limit_and_disconnected_vertices():
    from character_factory.skinning import smooth_vertex_weights

    source = [{"a": 0.5, "b": 0.3, "c": 0.2}, {}, {"z": 1.0}]
    result = smooth_vertex_weights(source, [[1, 2], [], [0]], iterations=2, factor=0.5, max_influences=2)
    assert len(result[0]) <= 2
    assert result[1] == {}
    assert result[2] == {"z": 1.0}
    assert sum(result[0].values()) == pytest.approx(1.0)


def test_smoothing_rejects_invalid_graph_and_weights():
    from character_factory.skinning import smooth_vertex_weights

    with pytest.raises(ValueError, match="same vertex count"):
        smooth_vertex_weights([{"a": 1.0}], [])
    with pytest.raises(ValueError, match="adjacency"):
        smooth_vertex_weights([{"a": 1.0}], [[1]])
    with pytest.raises(ValueError, match="sum to one"):
        smooth_vertex_weights([{"a": 0.2}], [[]])

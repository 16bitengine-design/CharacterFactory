import json

import pytest

from character_factory.semantic_analysis import (
    SemanticAnalysisError,
    available_vision_providers,
    validate_provider_result,
    check_cross_view_consistency,
    assert_semantics_ready,
)


def test_provider_registry_is_safe_when_no_plugins_are_installed():
    assert isinstance(available_vision_providers(), list)


def test_validates_observations_and_source_attribution():
    result = validate_provider_result({"observations": [{
        "feature": "body shape", "value": "elongated torso",
        "evidence_type": "observed", "confidence": 0.92,
        "source_reference_ids": ["ref-0001"], "scope": "identity_invariant", "uncertainty": "tail partly occluded"
    }]}, {"ref-0001"})
    assert result["observations"][0]["evidence_type"] == "observed"
    assert result["observations"][0]["confidence"] == 0.92
    assert result["observations"][0]["scope"] == "identity_invariant"


@pytest.mark.parametrize("item", [
    {"feature": "shape", "value": "x", "evidence_type": "guess", "confidence": .5, "source_reference_ids": ["ref-0001"]},
    {"feature": "shape", "value": "x", "evidence_type": "observed", "confidence": 1.2, "source_reference_ids": ["ref-0001"]},
    {"feature": "shape", "value": "x", "evidence_type": "observed", "confidence": .5, "source_reference_ids": ["ref-9999"]},
    {"feature": "shape", "value": "x", "evidence_type": "unknown", "confidence": .1, "source_reference_ids": ["ref-0001"], "scope": "identity_invariant"},
    {"feature": "shape", "value": "x", "evidence_type": "observed", "confidence": .5, "source_reference_ids": ["ref-0001"], "scope": "invalid"},
    {"feature": "shape", "value": "x", "evidence_type": "observed", "confidence": .5, "source_reference_ids": [123], "scope": "identity_invariant"},
])
def test_rejects_invalid_or_unattributed_claims(item):
    with pytest.raises(SemanticAnalysisError):
        validate_provider_result({"observations": [item]}, {"ref-0001"})


def test_rejects_non_object_result():
    with pytest.raises(SemanticAnalysisError):
        validate_provider_result([], {"ref-0001"})



def test_cross_view_consistency_flags_only_identity_invariant_conflicts():
    observations = [
        {"feature": "eye count", "value": "two", "scope": "identity_invariant", "evidence_type": "observed", "source_reference_ids": ["ref-0001"]},
        {"feature": "eye count", "value": "one visible", "scope": "identity_invariant", "evidence_type": "observed", "source_reference_ids": ["ref-0002"]},
        {"feature": "visible markings", "value": "left side stripe", "scope": "view_dependent", "evidence_type": "observed", "source_reference_ids": ["ref-0001"]},
        {"feature": "visible markings", "value": "right side stripe", "scope": "view_dependent", "evidence_type": "observed", "source_reference_ids": ["ref-0002"]},
    ]
    report = check_cross_view_consistency(observations)
    assert report["conflict_count"] == 1
    assert report["conflicts"][0]["feature"] == "eye count"


def test_reconstruction_gate_rejects_unresolved_conflicts():
    with pytest.raises(SemanticAnalysisError, match="resolve cross-view"):
        assert_semantics_ready({"semantic_analysis": {
            "status": "needs_review",
            "consistency": {"conflicts": [{"feature": "eye count"}]}
        }})


def test_reconstruction_gate_accepts_consistent_analysis():
    assert_semantics_ready({"semantic_analysis": {
        "status": "completed",
        "consistency": {"conflicts": []}
    }})

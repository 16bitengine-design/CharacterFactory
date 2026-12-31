import json

import pytest

from character_factory.semantic_analysis import (
    SemanticAnalysisError,
    available_vision_providers,
    validate_provider_result,
)


def test_provider_registry_is_safe_when_no_plugins_are_installed():
    assert isinstance(available_vision_providers(), list)


def test_validates_observations_and_source_attribution():
    result = validate_provider_result({"observations": [{
        "feature": "body shape", "value": "elongated torso",
        "evidence_type": "observed", "confidence": 0.92,
        "source_reference_ids": ["ref-0001"], "uncertainty": "tail partly occluded"
    }]}, {"ref-0001"})
    assert result["observations"][0]["evidence_type"] == "observed"
    assert result["observations"][0]["confidence"] == 0.92


@pytest.mark.parametrize("item", [
    {"feature": "shape", "value": "x", "evidence_type": "guess", "confidence": .5, "source_reference_ids": ["ref-0001"]},
    {"feature": "shape", "value": "x", "evidence_type": "observed", "confidence": 1.2, "source_reference_ids": ["ref-0001"]},
    {"feature": "shape", "value": "x", "evidence_type": "observed", "confidence": .5, "source_reference_ids": ["ref-9999"]},
    {"feature": "shape", "value": "x", "evidence_type": "unknown", "confidence": .1, "source_reference_ids": ["ref-0001"]},
])
def test_rejects_invalid_or_unattributed_claims(item):
    with pytest.raises(SemanticAnalysisError):
        validate_provider_result({"observations": [item]}, {"ref-0001"})


def test_rejects_non_object_result():
    with pytest.raises(SemanticAnalysisError):
        validate_provider_result([], {"ref-0001"})

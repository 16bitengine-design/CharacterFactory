"""Provider-neutral semantic analysis contract for character references.

Providers are installed as Python entry points in the
`character_factory.vision_providers` group. This module validates their
claims before they are written into a reference brief.
"""
from __future__ import annotations

import json
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Protocol


class SemanticAnalysisError(ValueError):
    """A provider is missing or returned an unsafe/invalid result."""


class VisionProvider(Protocol):
    name: str

    def analyze(self, brief: dict[str, Any]) -> dict[str, Any]:
        """Return observations in the schema documented below."""


def available_vision_providers() -> list[str]:
    """Return installed provider names without importing or running them."""
    return sorted(point.name for point in entry_points(group="character_factory.vision_providers"))


def _load_provider(name: str) -> VisionProvider:
    matches = [point for point in entry_points(group="character_factory.vision_providers") if point.name == name]
    if not matches:
        choices = ", ".join(available_vision_providers()) or "none installed"
        raise SemanticAnalysisError(f"Vision provider '{name}' is not installed. Available providers: {choices}.")
    provider = matches[0].load()()
    if not callable(getattr(provider, "analyze", None)):
        raise SemanticAnalysisError(f"Vision provider '{name}' does not implement analyze(brief).")
    return provider


def validate_provider_result(result: Any, reference_ids: set[str]) -> dict[str, Any]:
    """Validate observations, attribution, confidence and uncertainty."""
    if not isinstance(result, dict) or not isinstance(result.get("observations"), list):
        raise SemanticAnalysisError("Provider result must be an object containing an observations array.")
    validated = []
    for index, item in enumerate(result["observations"]):
        if not isinstance(item, dict):
            raise SemanticAnalysisError(f"Observation {index} must be an object.")
        feature, value = item.get("feature"), item.get("value")
        evidence = item.get("evidence_type")
        confidence = item.get("confidence")
        sources = item.get("source_reference_ids")
        scope = item.get("scope")
        if not isinstance(feature, str) or not feature.strip() or not isinstance(value, str) or not value.strip():
            raise SemanticAnalysisError(f"Observation {index} requires non-empty feature and value strings.")
        if evidence not in {"observed", "inferred", "unknown"}:
            raise SemanticAnalysisError(f"Observation {index} evidence_type must be observed, inferred or unknown.")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            raise SemanticAnalysisError(f"Observation {index} confidence must be between 0 and 1.")
        if scope not in {"identity_invariant", "view_dependent"}:
            raise SemanticAnalysisError(f"Observation {index} scope must be identity_invariant or view_dependent.")
        if not isinstance(sources, list) or not sources or any(not isinstance(source, str) or source not in reference_ids for source in sources):
            raise SemanticAnalysisError(f"Observation {index} must cite one or more known source_reference_ids.")
        if evidence == "unknown" and float(confidence) != 0:
            raise SemanticAnalysisError(f"Observation {index}: unknown evidence must have zero confidence.")
        validated.append({
            "feature": feature.strip(),
            "value": value.strip(),
            "evidence_type": evidence,
            "confidence": float(confidence),
            "source_reference_ids": list(dict.fromkeys(sources)),
            "scope": scope,
            "uncertainty": str(item.get("uncertainty", "")).strip(),
        })
    return {"observations": validated}



def check_cross_view_consistency(observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Flag disagreements in features explicitly declared identity-invariant.

    View-dependent features (for example visible markings or apparent limb
    overlap) are intentionally not compared across camera views.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    for observation in observations:
        if observation["scope"] == "identity_invariant" and observation["evidence_type"] != "unknown":
            grouped.setdefault(observation["feature"].casefold(), []).append(observation)
    conflicts = []
    for feature, items in grouped.items():
        values: dict[str, list[dict[str, Any]]] = {}
        for item in items:
            values.setdefault(" ".join(item["value"].casefold().split()), []).append(item)
        if len(values) > 1:
            conflicts.append({
                "feature": feature,
                "alternatives": [
                    {
                        "value": entries[0]["value"],
                        "source_reference_ids": sorted({source for entry in entries for source in entry["source_reference_ids"]}),
                    }
                    for entries in values.values()
                ],
                "resolution": "human_or_provider_review_required",
            })
    return {
        "status": "conflicts_found" if conflicts else "consistent",
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "policy": "Only provider-declared identity_invariant features are compared. View-dependent features are not treated as contradictions.",
    }


def assert_semantics_ready(brief: dict[str, Any]) -> None:
    """Prevent unresolved identity conflicts from entering reconstruction."""
    analysis = brief.get("semantic_analysis", {})
    if analysis.get("status") != "completed" or analysis.get("consistency", {}).get("conflicts"):
        raise SemanticAnalysisError("Semantic analysis is not ready for reconstruction: resolve cross-view identity conflicts first.")


def run_semantic_analysis(brief_path: str | Path, provider_name: str) -> dict[str, Any]:
    """Run one installed provider and persist only schema-validated results."""
    path = Path(brief_path)
    try:
        brief = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SemanticAnalysisError(f"Cannot read reference brief: {exc}") from exc
    if not isinstance(brief, dict) or not isinstance(brief.get("references"), list):
        raise SemanticAnalysisError("Reference brief must contain a references array.")
    brief["workspace"] = str(Path(brief.get("workspace", path.parent)).resolve())
    reference_ids = {
        item.get("reference_id") for item in brief["references"]
        if isinstance(item, dict) and isinstance(item.get("reference_id"), str)
    }
    provider = _load_provider(provider_name)
    result = provider.analyze(brief)
    validated = validate_provider_result(result, reference_ids)
    consistency = check_cross_view_consistency(validated["observations"])
    brief["semantic_analysis"] = {
        "status": "completed" if not consistency["conflicts"] else "needs_review",
        "consistency": consistency,
        "provider": provider_name,
        "observations": validated["observations"],
        "observation_count": len(validated["observations"]),
        "evidence_policy": "Every observation is attributed to supplied references; inferred and unknown features remain explicitly distinguished.",
    }
    brief["analysis_status"] = "semantic_analysis_complete" if not consistency["conflicts"] else "needs_review"
    for reference in brief["references"]:
        reference["semantic_observations"] = [
            observation for observation in validated["observations"]
            if reference["reference_id"] in observation["source_reference_ids"]
        ]
        reference["semantic_status"] = "analyzed" if reference["semantic_observations"] else "no_observations"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
    return brief

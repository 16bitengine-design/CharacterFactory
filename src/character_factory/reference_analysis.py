"""Evidence-preserving inventory of supplied character reference images.

This module does not perform semantic vision. It turns intake records into a
stable, machine-readable brief for a future pluggable provider.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ReferenceAnalysisError(ValueError):
    """Reference brief could not be built safely."""


def build_reference_brief(
    intake_report: str | Path,
    workspace: str | Path,
    character_id: str,
    output: str | Path,
    view_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a technical inventory; view labels must be explicitly supplied."""
    if not isinstance(character_id, str) or not character_id.strip():
        raise ReferenceAnalysisError("character_id must be a non-empty string.")
    if view_map is not None and (
        not isinstance(view_map, dict)
        or any(not isinstance(k, str) or not isinstance(v, str) or not v.strip() for k, v in view_map.items())
    ):
        raise ReferenceAnalysisError("view_map must map source-name strings to non-empty label strings.")

    report_path = Path(intake_report)
    workspace_path = Path(workspace).resolve()
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ReferenceAnalysisError(f"Intake report not found: {report_path}") from exc
    except json.JSONDecodeError as exc:
        raise ReferenceAnalysisError(f"Intake report is not valid JSON: {exc}") from exc
    if not isinstance(report, dict) or not isinstance(report.get("files"), list):
        raise ReferenceAnalysisError("Intake report must contain a files array.")

    views: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for record in report["files"]:
        if not isinstance(record, dict) or record.get("kind") != "image":
            continue
        relative = record.get("path")
        if not isinstance(relative, str) or not relative:
            skipped.append({"source_name": str(record.get("source_name", "")), "reason": "missing_workspace_path"})
            continue
        candidate = (workspace_path / relative).resolve()
        if workspace_path not in candidate.parents:
            raise ReferenceAnalysisError(f"Image path escapes workspace: {relative}")
        if not candidate.is_file():
            skipped.append({"source_name": str(record.get("source_name", relative)), "reason": "image_file_missing"})
            continue
        source_name = str(record.get("source_name", relative))
        feature_keys = (
            "width", "height", "aspect_ratio", "mode", "image_format",
            "frame_count", "has_transparency", "visible_alpha_bounds",
            "dominant_colors", "average_hash_64", "analysis_scope",
        )
        views.append({
            "reference_id": f"ref-{len(views) + 1:04d}",
            "source_name": source_name,
            "workspace_path": relative,
            "sha256": record.get("sha256"),
            "view_label": (view_map or {}).get(source_name, "unspecified"),
            "format": record.get("format"),
            "technical_features": {key: record[key] for key in feature_keys if key in record},
            "semantic_observations": None,
            "semantic_status": "not_analyzed",
        })

    if not views and not skipped:
        raise ReferenceAnalysisError("The intake report contains no image inputs.")
    brief = {
        "schema_version": "1.0",
        "character_id": character_id.strip(),
        "workspace": str(workspace_path),
        "brief_type": "character_reference_inventory",
        "analysis_status": "technical_inventory_only",
        "semantic_analysis": {
            "status": "not_configured",
            "message": "No semantic vision provider has been run. Character identity, anatomy, proportions, pose, clothing and occluded features have not been inferred.",
        },
        "reference_count": len(views),
        "references": views,
        "skipped_images": skipped,
        "reconstruction_constraints": {
            "preserve_identity_across_views": True,
            "do_not_invent_occluded_features": True,
            "distinguish_observed_from_inferred_geometry": True,
            "require_review_for_ambiguous_anatomy": True,
        },
        "next_stage": "semantic_reference_analysis",
    }
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    brief["output_path"] = str(output_path)
    return brief

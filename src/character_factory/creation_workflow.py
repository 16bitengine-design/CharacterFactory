"""Integrated, fail-closed character creation workflow.

This orchestrator connects the implemented intake/design-analysis stages and
records downstream provider gates without pretending unconfigured services ran.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from character_factory.intake import intake
from character_factory.prompt_preview import build_prompt_preview
from character_factory.reference_analysis import build_reference_brief
from character_factory.semantic_analysis import run_semantic_analysis, assert_semantics_ready


class WorkflowError(ValueError):
    """The requested creation workflow cannot safely proceed."""


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return slug[:48].strip("-") or "character"


def run_creation_workflow(
    output_dir: str | Path,
    *,
    prompt: str | None = None,
    input_path: str | Path | None = None,
    character_id: str | None = None,
    vision_provider: str | None = None,
) -> dict[str, Any]:
    """Run all locally executable stages for either prompt or reference input."""
    if bool(prompt and prompt.strip()) == bool(input_path):
        raise WorkflowError("Provide exactly one source: a non-empty --prompt or --input path.")
    output = Path(output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    stages: list[dict[str, Any]] = []
    artifacts: dict[str, str] = {}
    identity = character_id.strip() if character_id else ""

    if prompt is not None:
        preview = build_prompt_preview(prompt, identity or None)
        identity = identity or preview["character_id"]
        preview_path = output / "design-brief.json"
        preview_path.write_text(json.dumps(preview, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        artifacts["design_brief"] = str(preview_path)
        stages.append({"stage": "prompt_interpretation", "status": "completed", "evidence": "offline_structured_preview"})
        stages.append({"stage": "concept_art_generation", "status": "blocked", "reason": "No ComfyUI workflow/server/model has been configured for this run."})
        source_mode = "text_prompt"
    else:
        source = Path(input_path).expanduser()
        intake_report = intake(source, output)
        intake_path = Path(intake_report["report_path"])
        artifacts["intake_report"] = str(intake_path)
        stages.append({"stage": "universal_intake", "status": "completed", "file_count": intake_report["file_count"]})
        identity = identity or _slug(source.stem)
        images = [record for record in intake_report["files"] if record.get("kind") == "image"]
        if images:
            brief_path = output / "reference-brief.json"
            brief = build_reference_brief(intake_path, output, identity, brief_path)
            artifacts["reference_brief"] = str(brief_path)
            stages.append({"stage": "reference_inventory", "status": "completed", "reference_count": brief["reference_count"]})
            if vision_provider:
                brief = run_semantic_analysis(brief_path, vision_provider)
                try:
                    assert_semantics_ready(brief)
                    semantic_status = "completed"
                except ValueError as exc:
                    semantic_status = "blocked"
                    stages.append({"stage": "identity_consistency_gate", "status": "blocked", "reason": str(exc)})
                else:
                    stages.append({"stage": "identity_consistency_gate", "status": "completed"})
                stages.append({"stage": "semantic_vision", "status": "completed" if semantic_status == "completed" else "needs_review", "provider": vision_provider})
            else:
                stages.append({"stage": "semantic_vision", "status": "blocked", "reason": "No --vision-provider supplied; image contents have not been semantically interpreted."})
                stages.append({"stage": "identity_consistency_gate", "status": "blocked", "reason": "Semantic evidence is required before reconstruction."})
        else:
            stages.append({"stage": "reference_inventory", "status": "blocked", "reason": "No image references were found; non-image inputs are preserved in the intake report."})
        source_mode = "reference_files"

    # Downstream stages remain explicit rather than being silently skipped.
    stages.extend([
        {"stage": "concept_and_turnaround_approval", "status": "not_started", "reason": "Requires generated, identity-consistent artwork and review."},
        {"stage": "3d_reconstruction", "status": "not_started", "reason": "Requires an approved reference and configured reconstruction service."},
        {"stage": "mesh_cleanup_and_topology", "status": "not_started", "reason": "No generated mesh is available."},
        {"stage": "anatomy_rigging_and_skinning", "status": "not_started", "reason": "Requires a generated mesh and reviewed anatomy rig specification."},
        {"stage": "facial_rig_and_viseme_manifest", "status": "not_started", "reason": "Anatomy-neutral facial and phoneme-map validators exist, but no generated actor facial rig is available."},
        {"stage": "audio_phoneme_alignment", "status": "blocked", "reason": "This create invocation has no dialogue-audio input or alignment configuration. The optional MFA adapter requires a local MFA installation, transcript and compatible model assets."},
        {"stage": "viseme_timeline_compilation", "status": "not_started", "reason": "The timeline compiler is implemented but requires validated phoneme timestamps and a character-specific facial rig."},
        {"stage": "blender_lipsync_action_generation", "status": "not_started", "reason": "The Blender action applier is implemented but requires a saved actor project, facial rig and compiled timeline."},
        {"stage": "deformation_facial_motion_and_lipsync_qa", "status": "not_started", "reason": "Runtime probes exist, but this run has no generated actor or approved performance evidence."},
        {"stage": "reusable_actor_package", "status": "not_started", "reason": "The actor acceptance gates have not passed."},
    ])
    result = {
        "schema_version": "1.0",
        "workflow": "character_creation",
        "character_id": identity,
        "source_mode": source_mode,
        "status": "blocked_pending_dependencies_or_stages",
        "artifacts": artifacts,
        "stages": stages,
        "capability_policy": {
            "completed_means": "The named local stage ran and wrote its declared artifact.",
            "blocked_means": "A required provider, evidence gate or approval is missing.",
            "not_started_means": "The stage or provider exists but this run lacks its required upstream artifact or it is not yet executed by this orchestrator.",
            "actor_ready": False,
        },
        "next_action": "Configure the required vision/design/reconstruction providers and implement the remaining actor stages; do not treat this workflow report as a finished actor.",
    }
    report_path = output / "creation-workflow.json"
    report_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result["report_path"] = str(report_path)
    return result

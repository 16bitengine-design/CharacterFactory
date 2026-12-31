"""Integrated, fail-closed character creation workflow.

This orchestrator connects the implemented intake/design-analysis stages and
records downstream provider gates without pretending unconfigured services ran.
"""
from __future__ import annotations

import json
import math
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
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run all locally executable stages for either prompt or reference input."""
    if bool(prompt and prompt.strip()) == bool(input_path):
        raise WorkflowError("Provide exactly one source: a non-empty --prompt or --input path.")
    output = Path(output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    stages: list[dict[str, Any]] = []
    artifacts: dict[str, Any] = {}
    config: dict[str, Any] = {}
    if config_path is not None:
        try:
            config = json.loads(Path(config_path).expanduser().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkflowError(f"Cannot read creation config: {exc}") from exc
        if not isinstance(config, dict) or config.get("schema_version") != "1.0":
            raise WorkflowError("Creation config must be an object with schema_version 1.0.")
        generation = config.get("comfyui", {})
        if not isinstance(generation, dict):
            raise WorkflowError("config.comfyui must be an object.")
        if generation:
            if prompt is not None or "turnaround" not in generation:
                for key in ("workflow", "prompt_node_id"):
                    if not isinstance(generation.get(key), (str, int)) or not str(generation[key]).strip():
                        raise WorkflowError("config.comfyui requires non-empty " + key)
            if generation.get("workflow") is not None:
                workflow_path = Path(generation["workflow"]).expanduser()
                if not workflow_path.is_absolute():
                    workflow_path = Path(config_path).expanduser().resolve().parent / workflow_path
                if not workflow_path.is_file():
                    raise WorkflowError(f"Configured ComfyUI workflow does not exist: {workflow_path}")
                generation["workflow"] = str(workflow_path.resolve())
            if "turnaround" in generation:
                turnaround = generation["turnaround"]
                if not isinstance(turnaround, dict):
                    raise WorkflowError("config.comfyui.turnaround must be an object.")
                for key in ("workflow", "prompt_node_id", "image_node_id"):
                    if not isinstance(turnaround.get(key), (str, int)) or not str(turnaround[key]).strip():
                        raise WorkflowError(f"config.comfyui.turnaround requires {key}.")
                turn_path = Path(turnaround["workflow"]).expanduser()
                if not turn_path.is_absolute():
                    turn_path = Path(config_path).expanduser().resolve().parent / turn_path
                if not turn_path.is_file():
                    raise WorkflowError(f"Configured ComfyUI turnaround workflow does not exist: {turn_path}")
                turnaround["workflow"] = str(turn_path.resolve())
    identity = character_id.strip() if character_id else ""
    identity_conflict = False
    reconstruction_image: Path | None = None
    reconstruction_config = config.get("reconstruction")
    reference_approved = bool(reconstruction_config.get("reference_approved", False)) if isinstance(reconstruction_config, dict) else False
    rigging_config = config.get("rigging")
    if rigging_config is not None:
        if not isinstance(rigging_config, dict):
            raise WorkflowError("config.rigging must be an object.")
        if not isinstance(rigging_config.get("spec"), str) or not rigging_config["spec"].strip():
            raise WorkflowError("config.rigging requires a rig specification path.")
        if "mesh_parts" in rigging_config and not isinstance(rigging_config["mesh_parts"], str):
            raise WorkflowError("config.rigging.mesh_parts must be a file path string.")
        for path_key in ("spec", "mesh_parts"):
            if rigging_config.get(path_key):
                rig_path = Path(rigging_config[path_key]).expanduser()
                if not rig_path.is_absolute():
                    rig_path = Path(config_path).expanduser().resolve().parent / rig_path
                if not rig_path.is_file():
                    raise WorkflowError(f"Configured rigging {path_key} file does not exist: {rig_path}")
                rigging_config[path_key] = str(rig_path.resolve())
        if rigging_config.get("generate_weights", False) is not True:
            raise WorkflowError("Integrated rigging requires generate_weights=true; unweighted armatures are not actor skinning.")
        if isinstance(rigging_config.get("max_influences", 4), bool) or not isinstance(rigging_config.get("max_influences", 4), int) or not 1 <= rigging_config.get("max_influences", 4) <= 8:
            raise WorkflowError("config.rigging.max_influences must be an integer from 1 to 8.")
        if isinstance(rigging_config.get("falloff_power", 2.0), bool) or not isinstance(rigging_config.get("falloff_power", 2.0), (int, float)) or rigging_config.get("falloff_power", 2.0) <= 0:
            raise WorkflowError("config.rigging.falloff_power must be a positive number.")
        if "max_distance" in rigging_config and (isinstance(rigging_config["max_distance"], bool) or not isinstance(rigging_config["max_distance"], (int, float)) or rigging_config["max_distance"] <= 0):
            raise WorkflowError("config.rigging.max_distance must be a positive number.")
        for key in ("blender", "mesh_name"):
            if key in rigging_config and (not isinstance(rigging_config[key], str) or not rigging_config[key].strip()):
                raise WorkflowError(f"config.rigging.{key} must be a non-empty string.")
    motion_grammar_config = config.get("motion_grammar")
    if motion_grammar_config is not None:
        if not isinstance(motion_grammar_config, dict) or not isinstance(motion_grammar_config.get("manifest"), str) or not motion_grammar_config["manifest"].strip():
            raise WorkflowError("config.motion_grammar requires a manifest file path.")
        grammar_path = Path(motion_grammar_config["manifest"]).expanduser()
        if not grammar_path.is_absolute():
            grammar_path = Path(config_path).expanduser().resolve().parent / grammar_path
        if not grammar_path.is_file():
            raise WorkflowError(f"Configured motion grammar manifest does not exist: {grammar_path}")
        motion_grammar_config["manifest"] = str(grammar_path.resolve())
        if "blender" in motion_grammar_config and (not isinstance(motion_grammar_config["blender"], str) or not motion_grammar_config["blender"].strip()):
            raise WorkflowError("config.motion_grammar.blender must be a non-empty string.")
    motion_authoring_config = config.get("motion_authoring")
    if motion_authoring_config is not None and motion_grammar_config is not None:
        raise WorkflowError("Supply either config.motion_grammar or config.motion_authoring, not both.")
    if motion_authoring_config is not None:
        if not isinstance(motion_authoring_config, dict) or not isinstance(motion_authoring_config.get("manifest"), str) or not motion_authoring_config["manifest"].strip():
            raise WorkflowError("config.motion_authoring requires a manifest file path.")
        authoring_path = Path(motion_authoring_config["manifest"]).expanduser()
        if not authoring_path.is_absolute():
            authoring_path = Path(config_path).expanduser().resolve().parent / authoring_path
        if not authoring_path.is_file():
            raise WorkflowError(f"Configured motion authoring manifest does not exist: {authoring_path}")
        motion_authoring_config["manifest"] = str(authoring_path.resolve())
        if "blender" in motion_authoring_config and (not isinstance(motion_authoring_config["blender"], str) or not motion_authoring_config["blender"].strip()):
            raise WorkflowError("config.motion_authoring.blender must be a non-empty string.")
    motion_config = config.get("motion_library")
    if motion_config is not None:
        if not isinstance(motion_config, dict) or not isinstance(motion_config.get("manifest"), str) or not motion_config["manifest"].strip():
            raise WorkflowError("config.motion_library requires a manifest file path.")
        motion_path = Path(motion_config["manifest"]).expanduser()
        if not motion_path.is_absolute():
            motion_path = Path(config_path).expanduser().resolve().parent / motion_path
        if not motion_path.is_file():
            raise WorkflowError(f"Configured motion library manifest does not exist: {motion_path}")
        motion_config["manifest"] = str(motion_path.resolve())
        if "blender" in motion_config and (not isinstance(motion_config["blender"], str) or not motion_config["blender"].strip()):
            raise WorkflowError("config.motion_library.blender must be a non-empty string.")
    package_config = config.get("package")
    if package_config is not None:
        if not isinstance(package_config, dict):
            raise WorkflowError("config.package must be an object.")
        for key in ("character_manifest", "validation_report", "output"):
            if not isinstance(package_config.get(key), str) or not package_config[key].strip():
                raise WorkflowError(f"config.package requires a non-empty {key} path.")
        for key in ("character_manifest", "validation_report"):
            package_path = Path(package_config[key]).expanduser()
            if not package_path.is_absolute():
                package_path = Path(config_path).expanduser().resolve().parent / package_path
            if not package_path.is_file():
                raise WorkflowError(f"Configured package {key} file does not exist: {package_path}")
            package_config[key] = str(package_path.resolve())
        package_output = Path(package_config["output"]).expanduser()
        if not package_output.is_absolute():
            package_output = Path(config_path).expanduser().resolve().parent / package_output
        if package_output.resolve() in {Path(package_config["character_manifest"]), Path(package_config["validation_report"])}:
            raise WorkflowError("Package output must not overwrite its manifest or validation report.")
        package_config["output"] = str(package_output.resolve())
    facial_config = config.get("facial_rig")
    if facial_config is not None:
        if not isinstance(facial_config, dict) or not isinstance(facial_config.get("manifest"), str) or not facial_config["manifest"].strip():
            raise WorkflowError("config.facial_rig requires a manifest file path.")
        facial_path = Path(facial_config["manifest"]).expanduser()
        if not facial_path.is_absolute():
            facial_path = Path(config_path).expanduser().resolve().parent / facial_path
        if not facial_path.is_file():
            raise WorkflowError(f"Configured facial rig manifest does not exist: {facial_path}")
        facial_config["manifest"] = str(facial_path.resolve())
        if "blender" in facial_config and (not isinstance(facial_config["blender"], str) or not facial_config["blender"].strip()):
            raise WorkflowError("config.facial_rig.blender must be a non-empty string.")
    lipsync_config = config.get("lipsync")
    if lipsync_config is not None:
        if not isinstance(lipsync_config, dict):
            raise WorkflowError("config.lipsync must be an object.")
        for key in ("audio", "provider"):
            if not isinstance(lipsync_config.get(key), str) or not lipsync_config[key].strip():
                raise WorkflowError(f"config.lipsync requires a non-empty {key}.")
        audio_path = Path(lipsync_config["audio"]).expanduser()
        if not audio_path.is_absolute():
            audio_path = Path(config_path).expanduser().resolve().parent / audio_path
        if not audio_path.is_file() or audio_path.stat().st_size <= 0:
            raise WorkflowError(f"Configured lip-sync audio is missing or empty: {audio_path}")
        lipsync_config["audio"] = str(audio_path.resolve())
        if "options" in lipsync_config and not isinstance(lipsync_config["options"], dict):
            raise WorkflowError("config.lipsync.options must be a JSON object.")
        for key, default in (("fps", 24.0), ("blend_frames", 2)):
            value = lipsync_config.get(key, default)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise WorkflowError(f"config.lipsync.{key} must be finite.")
        if lipsync_config.get("fps", 24.0) <= 0 or isinstance(lipsync_config.get("blend_frames", 2), bool) or not isinstance(lipsync_config.get("blend_frames", 2), int) or lipsync_config.get("blend_frames", 2) < 0:
            raise WorkflowError("config.lipsync requires fps > 0 and blend_frames >= 0.")
        if "blender" in lipsync_config and (not isinstance(lipsync_config["blender"], str) or not lipsync_config["blender"].strip()):
            raise WorkflowError("config.lipsync.blender must be a non-empty string.")
    if reconstruction_config is not None:
        if not isinstance(reconstruction_config, dict):
            raise WorkflowError("config.reconstruction must be an object.")
        for key in ("model_id", "model_license"):
            if not isinstance(reconstruction_config.get(key), str) or not reconstruction_config[key].strip():
                raise WorkflowError(f"config.reconstruction requires non-empty {key}.")
        timeout_value = reconstruction_config.get("timeout_seconds", 1800)
        if isinstance(timeout_value, bool) or not isinstance(timeout_value, (int, float)) or timeout_value <= 0:
            raise WorkflowError("config.reconstruction.timeout_seconds must be a positive number.")
        for key in ("reference_approved", "allow_unreviewed_reference", "texture"):
            if key in reconstruction_config and not isinstance(reconstruction_config[key], bool):
                raise WorkflowError(f"config.reconstruction.{key} must be a boolean.")
        seed_value = reconstruction_config.get("seed", 1234)
        if isinstance(seed_value, bool) or not isinstance(seed_value, int):
            raise WorkflowError("config.reconstruction.seed must be an integer.")

    if prompt is not None:
        preview = build_prompt_preview(prompt, identity or None)
        identity = identity or preview["character_id"]
        preview_path = output / "design-brief.json"
        preview_path.write_text(json.dumps(preview, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        artifacts["design_brief"] = str(preview_path)
        stages.append({"stage": "prompt_interpretation", "status": "completed", "evidence": "offline_structured_preview"})
        source_mode = "text_prompt"
        generation = config.get("comfyui", {})
        if generation:
            from character_factory.comfyui_provider import generate_concept, generate_turnaround
            concept = generate_concept(
                prompt.strip(), generation["workflow"], output / "concept",
                str(generation["prompt_node_id"]),
                str(generation["negative_prompt_node_id"]) if generation.get("negative_prompt_node_id") is not None else None,
                generation.get("server_url"),
                float(generation.get("timeout_seconds", 600)),
                float(generation.get("poll_interval_seconds", 2)),
            )
            if not concept.get("images"):
                raise WorkflowError("ComfyUI reported concept generation without returning any image files.")
            artifacts["concept_manifest"] = concept["manifest"]
            artifacts["concept_image"] = concept["images"][0]
            reconstruction_image = Path(concept["images"][0])
            stages.append({"stage": "concept_art_generation", "status": "completed",
                           "provider": "ComfyUI", "image_count": len(concept["images"]),
                           "evidence": concept["manifest"]})
            turnaround_config = generation.get("turnaround")
            if turnaround_config:
                turnaround_result = generate_turnaround(
                    prompt.strip(), concept["images"][0], turnaround_config["workflow"],
                    output / "turnaround", str(turnaround_config["prompt_node_id"]),
                    str(turnaround_config["image_node_id"]),
                    str(turnaround_config["negative_prompt_node_id"]) if turnaround_config.get("negative_prompt_node_id") is not None else None,
                    generation.get("server_url"),
                    tuple(turnaround_config.get("views", ["front", "left_side", "back", "three_quarter"])),
                    float(turnaround_config.get("timeout_seconds", generation.get("timeout_seconds", 600))),
                    float(turnaround_config.get("poll_interval_seconds", generation.get("poll_interval_seconds", 2))),
                )
                artifacts["turnaround_manifest"] = turnaround_result["manifest"]
                artifacts["turnaround_images"] = [item["image"] for item in turnaround_result["views"]]
                front_views = [item for item in turnaround_result["views"] if str(item.get("view", "")).casefold() in {"front", "front_view"}]
                if front_views:
                    reconstruction_image = Path(front_views[0]["image"])
                stages.append({"stage": "turnaround_generation", "status": "completed",
                               "provider": "ComfyUI", "view_count": len(turnaround_result["views"]),
                               "identity_consistency": "reference_conditioned_requires_review",
                               "evidence": turnaround_result["manifest"]})
                stages.append({"stage": "concept_and_turnaround_approval", "status": "blocked",
                               "reason": "Generated images require visual identity/anatomy review before reconstruction."})
            else:
                stages.append({"stage": "concept_and_turnaround_approval", "status": "blocked",
                               "reason": "Concept image generated; no turnaround workflow configured and identity/anatomy review is required."})
        else:
            stages.append({"stage": "concept_art_generation", "status": "blocked",
                           "reason": "No ComfyUI workflow/server/model has been configured for this run."})
    else:
        source = Path(input_path).expanduser()
        intake_report = intake(source, output)
        intake_path = Path(intake_report["report_path"])
        artifacts["intake_report"] = str(intake_path)
        stages.append({"stage": "universal_intake", "status": "completed", "file_count": intake_report["file_count"]})
        identity = identity or _slug(source.stem)
        images = [record for record in intake_report["files"] if record.get("kind") == "image"]
        if images:
            identity_conflict = False
            reconstruction_image = output / images[0]["path"]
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
                    identity_conflict = True
                    stages.append({"stage": "identity_consistency_gate", "status": "blocked", "reason": str(exc)})
                else:
                    stages.append({"stage": "identity_consistency_gate", "status": "completed"})
                stages.append({"stage": "semantic_vision", "status": "completed" if semantic_status == "completed" else "needs_review", "provider": vision_provider})
            else:
                stages.append({"stage": "semantic_vision", "status": "blocked", "reason": "No --vision-provider supplied; image contents have not been semantically interpreted."})
                stages.append({"stage": "identity_consistency_gate", "status": "blocked", "reason": "Semantic evidence is required before reconstruction."})
            turnaround_config = config.get("comfyui", {}).get("turnaround")
            if turnaround_config:
                if identity_conflict:
                    stages.append({"stage": "turnaround_generation", "status": "blocked",
                                   "reason": "Reference identity conflicts must be resolved before generating additional views."})
                else:
                    from character_factory.comfyui_provider import generate_turnaround
                    reference_image = output / images[0]["path"]
                    reconstruction_image = reference_image
                    turnaround_result = generate_turnaround(
                        "Preserve the exact character shown in the supplied reference image. Do not invent or redesign features.",
                        reference_image, turnaround_config["workflow"], output / "turnaround",
                        str(turnaround_config["prompt_node_id"]), str(turnaround_config["image_node_id"]),
                        str(turnaround_config["negative_prompt_node_id"]) if turnaround_config.get("negative_prompt_node_id") is not None else None,
                        config.get("comfyui", {}).get("server_url"),
                        tuple(turnaround_config.get("views", ["front", "left_side", "back", "three_quarter"])),
                        float(turnaround_config.get("timeout_seconds", config.get("comfyui", {}).get("timeout_seconds", 600))),
                        float(turnaround_config.get("poll_interval_seconds", config.get("comfyui", {}).get("poll_interval_seconds", 2))),
                    )
                    artifacts["turnaround_manifest"] = turnaround_result["manifest"]
                    artifacts["turnaround_images"] = [item["image"] for item in turnaround_result["views"]]
                    front_views = [item for item in turnaround_result["views"] if str(item.get("view", "")).casefold() in {"front", "front_view"}]
                    if front_views:
                        reconstruction_image = Path(front_views[0]["image"])
                    stages.append({"stage": "turnaround_generation", "status": "completed",
                                   "provider": "ComfyUI", "view_count": len(turnaround_result["views"]),
                                   "reference_image": str(reference_image),
                                   "identity_consistency": "reference_conditioned_requires_review",
                                   "evidence": turnaround_result["manifest"]})
                    stages.append({"stage": "concept_and_turnaround_approval", "status": "blocked",
                                   "reason": "Generated views require visual identity/anatomy review before reconstruction."})
        else:
            stages.append({"stage": "reference_inventory", "status": "blocked", "reason": "No image references were found; non-image inputs are preserved in the intake report."})
        source_mode = "reference_files"
        if not images:
            reconstruction_image = None

    reconstruction_stage: dict[str, Any]
    if reconstruction_config is None:
        reconstruction_stage = {"stage": "3d_reconstruction", "status": "blocked",
                                "reason": "No config.reconstruction service/model configuration was supplied."}
    elif identity_conflict:
        reconstruction_stage = {"stage": "3d_reconstruction", "status": "blocked",
                                "reason": "Conflicting identity evidence must be resolved; the unreviewed-reference override cannot bypass identity conflicts."}
    elif reconstruction_image is None or not reconstruction_image.is_file():
        reconstruction_stage = {"stage": "3d_reconstruction", "status": "blocked",
                                "reason": "No usable concept or source reference image is available for reconstruction."}
    elif not reference_approved and not reconstruction_config.get("allow_unreviewed_reference", False):
        reconstruction_stage = {"stage": "3d_reconstruction", "status": "blocked",
                                "reason": "Reference approval is required. Set allow_unreviewed_reference=true only to explicitly accept an unreviewed reconstruction; this does not approve the resulting model."}
    else:
        from character_factory.hunyuan3d_provider import reconstruct_image_to_3d
        reconstruction_dir = output / "reconstruction"
        try:
            reconstructed = reconstruct_image_to_3d(
                reconstruction_image, reconstruction_dir,
                server_url=reconstruction_config.get("server_url"),
                model_id=reconstruction_config["model_id"],
                model_license=reconstruction_config["model_license"],
                texture=bool(reconstruction_config.get("texture", True)),
                seed=int(reconstruction_config.get("seed", 1234)),
                timeout=float(reconstruction_config.get("timeout_seconds", 1800)),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            reconstruction_stage = {"stage": "3d_reconstruction", "status": "blocked", "reason": str(exc)}
        else:
            artifacts["reconstructed_glb"] = reconstructed["model"]
            artifacts["reconstruction_manifest"] = reconstructed["manifest"]
            artifacts["reconstruction_inspection"] = reconstructed["inspection"]
            reconstruction_stage = {
                "stage": "3d_reconstruction", "status": "completed",
                "provider": "Hunyuan3D-compatible HTTP API",
                "source_image": str(reconstruction_image),
                "approval_override": bool(reconstruction_config.get("allow_unreviewed_reference", False)) and not reference_approved,
                "approval_source": "config_reference_approved" if reference_approved else "explicit_unreviewed_override",
                "review_status": "unreviewed" if not reference_approved else "reference_approval_declared_model_review_pending",
                "evidence": reconstructed["manifest"],
                "glb": reconstructed["model"],
            }

    rigging_stage: dict[str, Any]
    if rigging_config is None:
        rigging_stage = {"stage": "anatomy_rigging_and_skinning", "status": "blocked",
                         "reason": "No config.rigging anatomy-specific rig specification was supplied."}
    elif reconstruction_stage.get("status") != "completed":
        rigging_stage = {"stage": "anatomy_rigging_and_skinning", "status": "blocked",
                         "reason": "Rigging requires a successfully reconstructed GLB."}
    else:
        try:
            from character_factory.rig_spec import validate_rig_spec
            from character_factory.rig_builder import run_rig_build
            from character_factory.rig_export import run_rigged_glb_export
            rig_spec_path = Path(rigging_config["spec"])
            rig_spec_data = json.loads(rig_spec_path.read_text(encoding="utf-8"))
            normalized_rig = validate_rig_spec(rig_spec_data)
            if normalized_rig.get("character_id") != identity:
                raise WorkflowError("Rig specification character_id must exactly match the creation workflow character_id.")
            blend_path = output / "rigging" / (identity + ".blend")
            mesh_parts_path = Path(rigging_config["mesh_parts"]) if rigging_config.get("mesh_parts") else None
            return_code = run_rig_build(
                rig_spec_path, blend_path,
                blender=str(rigging_config.get("blender", "blender")),
                mesh_name=str(rigging_config.get("mesh_name", "")),
                generate_weights=True,
                max_influences=int(rigging_config.get("max_influences", 4)),
                falloff_power=float(rigging_config.get("falloff_power", 2.0)),
                max_distance=float(rigging_config["max_distance"]) if rigging_config.get("max_distance") is not None else None,
                input_glb=Path(artifacts["reconstructed_glb"]),
                mesh_config=mesh_parts_path,
            )
            rig_report_path = blend_path.with_suffix(".rig-report.json")
            if return_code != 0 or not blend_path.is_file() or not rig_report_path.is_file():
                raise WorkflowError("Blender rig builder did not produce a successful .blend project and rig report.")
            rig_report = json.loads(rig_report_path.read_text(encoding="utf-8"))
            if rig_report.get("status") != "succeeded" or rig_report.get("anatomy_type") != normalized_rig["anatomy_type"]:
                raise WorkflowError("Blender rig report failed or does not match the validated anatomy family.")
            exported = run_rigged_glb_export(
                blend_path, output / "rigging" / (identity + "-rigged.glb"),
                blender=str(rigging_config.get("blender", "blender")),
            )
            artifacts["rigged_blend"] = str(blend_path)
            artifacts["rig_report"] = str(rig_report_path)
            artifacts["rigged_glb"] = exported["glb"]
            artifacts["rigged_glb_export_report"] = exported["report"]
            artifacts["rigged_glb_inspection"] = exported["inspection"]
            rigging_stage = {
                "stage": "anatomy_rigging_and_skinning", "status": "completed",
                "anatomy_type": normalized_rig["anatomy_type"],
                "bone_count": rig_report.get("bone_count"),
                "skinning_quality": "heuristic_needs_visual_deformation_review",
                "glb_structural_status": exported["status"],
                "mesh_review_status": "unreviewed_reconstruction_geometry",
                "evidence": [str(rig_report_path), exported["report"]],
                "limitations": ["Nearest-bone spatial weights are heuristic, not anatomy-aware.",
                                "Structural GLB skin checks do not prove deformation quality.",
                                "Rig-spec constraints are validated but are not yet instantiated by the Blender builder.",
                                "Visual Blender review and anatomy-specific deformation tests remain required."],
            }
        except (OSError, ValueError, RuntimeError, WorkflowError) as exc:
            rigging_stage = {"stage": "anatomy_rigging_and_skinning", "status": "blocked", "reason": str(exc)}

    facial_stage: dict[str, Any]
    facial_validation_report: dict[str, Any] | None = None
    facial_manifest_path = Path(facial_config["manifest"]) if facial_config else None
    if facial_config is None:
        facial_stage = {"stage": "facial_rig_and_viseme_manifest", "status": "blocked",
                        "reason": "No config.facial_rig manifest was supplied; CharacterFactory does not invent anatomy-specific facial controls."}
    elif rigging_stage.get("status") != "completed":
        facial_stage = {"stage": "facial_rig_and_viseme_manifest", "status": "blocked",
                        "reason": "Facial runtime validation requires a successfully rigged Blender project."}
    else:
        try:
            from character_factory.facial_rig import validate_facial_rig_file
            from character_factory.blender_facial import run_facial_validation
            contract = validate_facial_rig_file(facial_manifest_path, identity)
            facial_validation_path = output / "facial" / "facial-validation.json"
            facial_validation_report = run_facial_validation(
                Path(artifacts["rigged_blend"]), facial_manifest_path, facial_validation_path,
                str(facial_config.get("blender", rigging_config.get("blender", "blender"))))
            artifacts["facial_manifest"] = str(facial_manifest_path)
            artifacts["facial_validation_report"] = str(facial_validation_path)
            facial_stage = {"stage": "facial_rig_and_viseme_manifest", "status": "completed",
                            "anatomy_family": contract["anatomy_family"],
                            "control_count": contract["control_count"],
                            "expression_count": contract["expression_count"],
                            "viseme_count": contract["viseme_count"],
                            "runtime_geometry_validation": "passed",
                            "evidence": str(facial_validation_path),
                            "limitations": contract["limitations"]}
        except (OSError, ValueError, RuntimeError) as exc:
            facial_stage = {"stage": "facial_rig_and_viseme_manifest", "status": "blocked", "reason": str(exc)}

    alignment_stage: dict[str, Any]
    timeline_stage: dict[str, Any]
    lipsync_stage: dict[str, Any]
    performance_stage: dict[str, Any]
    if lipsync_config is None:
        alignment_stage = {"stage": "audio_phoneme_alignment", "status": "blocked",
                           "reason": "No config.lipsync audio/provider configuration was supplied. A real aligner and any required models must be installed."}
        timeline_stage = {"stage": "viseme_timeline_compilation", "status": "blocked",
                          "reason": "No phoneme alignment input was generated."}
        lipsync_stage = {"stage": "blender_lipsync_action_generation", "status": "blocked",
                         "reason": "No compiled viseme timeline is available."}
        performance_stage = {"stage": "deformation_facial_motion_and_lipsync_qa", "status": "blocked",
                             "reason": "No audio-driven facial action was generated."}
    elif facial_stage.get("status") != "completed":
        alignment_stage = {"stage": "audio_phoneme_alignment", "status": "blocked",
                           "reason": "Audio alignment cannot proceed until a matching facial rig passes runtime validation."}
        timeline_stage = {"stage": "viseme_timeline_compilation", "status": "blocked",
                          "reason": "A validated anatomy-specific facial rig is required."}
        lipsync_stage = {"stage": "blender_lipsync_action_generation", "status": "blocked",
                         "reason": "A validated facial rig and compiled timeline are required."}
        performance_stage = {"stage": "deformation_facial_motion_and_lipsync_qa", "status": "blocked",
                             "reason": "Upstream facial and lip-sync stages did not pass."}
    else:
        try:
            from character_factory.phoneme_aligner import run_phoneme_aligner
            from character_factory.lipsync import compile_lipsync_files
            from character_factory.blender_lipsync import run_lipsync_application
            alignment_path = output / "lipsync" / "phoneme-alignment.json"
            alignment = run_phoneme_aligner(
                lipsync_config["audio"], identity, lipsync_config["provider"], alignment_path,
                lipsync_config.get("options", {}))
            artifacts["phoneme_alignment"] = str(alignment_path)
            alignment_stage = {"stage": "audio_phoneme_alignment", "status": "completed",
                               "provider": lipsync_config["provider"],
                               "phoneme_count": len(alignment["phonemes"]),
                               "audio_duration_seconds": alignment["audio"]["duration_seconds"],
                               "evidence": str(alignment_path)}
            timeline_path = output / "lipsync" / "viseme-timeline.json"
            timeline = compile_lipsync_files(
                alignment_path, facial_manifest_path, timeline_path,
                float(lipsync_config.get("fps", 24.0)), int(lipsync_config.get("blend_frames", 2)))
            artifacts["viseme_timeline"] = str(timeline_path)
            timeline_stage = {"stage": "viseme_timeline_compilation", "status": "completed",
                              "cue_count": timeline["cue_count"], "anatomy_family": timeline["anatomy_family"],
                              "evidence": str(timeline_path)}
            output_blend = output / "lipsync" / (identity + "-lipsync.blend")
            lipsync_report_path = output / "lipsync" / "blender-lipsync-report.json"
            applied = run_lipsync_application(
                Path(artifacts["rigged_blend"]), timeline_path, facial_manifest_path,
                output_blend, lipsync_report_path,
                str(lipsync_config.get("blender", facial_config.get("blender", rigging_config.get("blender", "blender")))))
            artifacts["lipsync_blend"] = str(output_blend)
            artifacts["lipsync_report"] = str(lipsync_report_path)
            lipsync_stage = {"stage": "blender_lipsync_action_generation", "status": "completed",
                             "action_count": len(applied["actions"]),
                             "audio": applied.get("audio"),
                             "evidence": str(lipsync_report_path)}
            post_validation_path = output / "lipsync" / "post-lipsync-facial-validation.json"
            post_validation = run_facial_validation(
                output_blend, facial_manifest_path, post_validation_path,
                str(lipsync_config.get("blender", facial_config.get("blender", rigging_config.get("blender", "blender")))))
            artifacts["post_lipsync_facial_validation"] = str(post_validation_path)
            performance_stage = {"stage": "deformation_facial_motion_and_lipsync_qa", "status": "completed",
                                 "facial_geometry_response": "passed",
                                 "action_curve_report": "passed",
                                 "post_lipsync_neutral_restoration": post_validation["neutral_state_restored"],
                                 "evidence": [str(lipsync_report_path), str(post_validation_path)],
                                 "limitations": ["This validates action curves and measurable facial geometry response, not perceptual acting quality or phoneme intelligibility.",
                                                 "Audio strip timing is structurally checked; listening review remains required."]}
        except (OSError, ValueError, RuntimeError) as exc:
            if "alignment_stage" not in locals() or alignment_stage.get("status") != "completed":
                alignment_stage = {"stage": "audio_phoneme_alignment", "status": "blocked", "reason": str(exc)}
            timeline_stage = {"stage": "viseme_timeline_compilation", "status": "blocked", "reason": "Upstream alignment or timeline compilation failed: " + str(exc)}
            lipsync_stage = {"stage": "blender_lipsync_action_generation", "status": "blocked", "reason": "Upstream timeline or Blender application failed: " + str(exc)}
            performance_stage = {"stage": "deformation_facial_motion_and_lipsync_qa", "status": "blocked", "reason": "Upstream lip-sync action generation or runtime facial validation failed: " + str(exc)}

    motion_authoring_stage: dict[str, Any]
    if motion_authoring_config is None and motion_grammar_config is None:
        motion_authoring_stage = {"stage": "anatomy_specific_motion_authoring", "status": "not_configured",
                                  "reason": "No motion_grammar or motion_authoring manifest was supplied; existing Blender actions can still be validated separately."}
    elif rigging_stage.get("status") != "completed":
        motion_authoring_stage = {"stage": "anatomy_specific_motion_authoring", "status": "blocked",
                                  "reason": "Motion authoring requires a successfully rigged Blender project."}
    else:
        try:
            from character_factory.motion_authoring import run_motion_authoring
            source_blend = Path(artifacts.get("lipsync_blend", artifacts["rigged_blend"]))
            authored_blend = output / "motion" / (identity + "-motion.blend")
            authoring_report = output / "motion" / "motion-authoring-report.json"
            authoring_manifest = motion_authoring_config["manifest"] if motion_authoring_config is not None else output / "motion" / "generated-motion-authoring.json"
            if motion_grammar_config is not None:
                from character_factory.motion_grammar import synthesize_motion_file
                grammar_result = synthesize_motion_file(motion_grammar_config["manifest"], authoring_manifest, identity)
                artifacts["generated_motion_authoring_manifest"] = str(authoring_manifest)
                artifacts["motion_grammar_generation"] = grammar_result
            authoring_blender = ((motion_authoring_config or {}).get("blender") or
                                 (motion_grammar_config or {}).get("blender") or
                                 (lipsync_config or {}).get("blender") or
                                 (facial_config or {}).get("blender") or
                                 (rigging_config or {}).get("blender") or "blender")
            authoring_result = run_motion_authoring(
                source_blend, authoring_manifest, authored_blend, authoring_report,
                str(authoring_blender), identity)
            artifacts["motion_authoring_blend"] = str(authored_blend)
            artifacts["motion_authoring_report"] = str(authoring_report)
            motion_authoring_stage = {"stage": "anatomy_specific_motion_authoring", "status": "completed",
                                      "created_action_count": authoring_result["clip_count"],
                                      "generation_mode": "semantic_role_grammar" if motion_grammar_config is not None else "explicit_keyframes",
                                      "actions": authoring_result["actions"],
                                      "evidence": str(authoring_report),
                                      "limitations": authoring_result["limitations"]}
        except (OSError, ValueError, RuntimeError) as exc:
            motion_authoring_stage = {"stage": "anatomy_specific_motion_authoring", "status": "blocked", "reason": str(exc)}

    motion_stage: dict[str, Any]
    if motion_config is None:
        motion_stage = {"stage": "reusable_motion_library", "status": "blocked",
                        "reason": "No config.motion_library manifest was supplied; motion metadata and Blender actions have not been cross-validated."}
    elif rigging_stage.get("status") != "completed":
        motion_stage = {"stage": "reusable_motion_library", "status": "blocked",
                        "reason": "Motion validation requires a successfully rigged Blender project."}
    else:
        try:
            from character_factory.motion_library import validate_motion_library_file, validate_motion_library_against_animation_report
            from character_factory.blender_animation import run_animation_validation
            motion_manifest_path = Path(motion_config["manifest"])
            motion_contract = validate_motion_library_file(motion_manifest_path, identity)
            animation_blend = Path(artifacts.get("motion_authoring_blend", artifacts.get("lipsync_blend", artifacts["rigged_blend"])))
            animation_report_path = output / "motion" / "blender-action-validation.json"
            motion_blender = (motion_config.get("blender") or
                              (lipsync_config or {}).get("blender") or
                              (facial_config or {}).get("blender") or
                              (rigging_config or {}).get("blender") or "blender")
            animation_report = run_animation_validation(
                animation_blend, animation_report_path, str(motion_blender))
            motion_validation = validate_motion_library_against_animation_report(
                json.loads(motion_manifest_path.read_text(encoding="utf-8")), animation_report, identity)
            artifacts["motion_library_manifest"] = str(motion_manifest_path)
            artifacts["motion_action_validation"] = str(animation_report_path)
            artifacts["motion_library_validation"] = motion_validation
            motion_stage = {"stage": "reusable_motion_library", "status": "completed",
                            "clip_count": motion_contract["clip_count"],
                            "validated_clip_count": motion_validation["clip_count"],
                            "assigned_runtime_clip_count": sum(1 for item in motion_validation["verified_clips"] if item["runtime_owner_count"] > 0),
                            "animation_action_count": animation_report["action_count"],
                            "evidence": str(animation_report_path),
                            "limitations": motion_validation["limitations"]}
        except (OSError, ValueError, RuntimeError) as exc:
            motion_stage = {"stage": "reusable_motion_library", "status": "blocked", "reason": str(exc)}

    package_stage: dict[str, Any]
    if package_config is None:
        package_stage = {"stage": "reusable_actor_package", "status": "blocked",
                         "reason": "No config.package acceptance manifest/report/output was supplied; final package assembly requires recorded review and all actor evidence."}
    elif any(stage.get("status") != "completed" for stage in (rigging_stage, facial_stage, performance_stage, motion_stage)) or motion_authoring_stage.get("status") == "blocked":
        package_stage = {"stage": "reusable_actor_package", "status": "blocked",
                         "reason": "Local rigging, facial performance, lip-sync QA and reusable motion stages must pass before final package assembly."}
    else:
        try:
            from character_factory.actor_package import assemble_actor_package
            packaged = assemble_actor_package(
                package_config["character_manifest"], package_config["validation_report"],
                package_config["output"])
            artifacts["actor_package"] = packaged["package"]
            artifacts["actor_package_manifest"] = packaged["package_manifest"]
            package_stage = {"stage": "reusable_actor_package", "status": "completed",
                             "package_status": packaged["status"],
                             "asset_count": packaged["asset_count"],
                             "evidence": package_config["validation_report"],
                             "package": packaged["package"]}
        except (OSError, ValueError, RuntimeError) as exc:
            package_stage = {"stage": "reusable_actor_package", "status": "blocked", "reason": str(exc)}

    # Downstream stages remain explicit rather than being silently skipped.
    stages.extend([
        reconstruction_stage,
        {"stage": "mesh_cleanup_and_topology", "status": "not_started", "reason": "Mesh cleanup and topology correction have not been executed by this workflow."},
        rigging_stage,
        facial_stage,
        alignment_stage,
        timeline_stage,
        lipsync_stage,
        performance_stage,
        motion_authoring_stage,
        motion_stage,
        package_stage,
    ])
    result = {
        "schema_version": "1.0",
        "workflow": "character_creation",
        "character_id": identity,
        "source_mode": source_mode,
        "status": "accepted_reusable_actor" if package_stage.get("status") == "completed" else "blocked_pending_dependencies_or_stages",
        "artifacts": artifacts,
        "stages": stages,
        "capability_policy": {
            "completed_means": "The named local stage ran and wrote its declared artifact.",
            "blocked_means": "A required provider, evidence gate or approval is missing.",
            "not_started_means": "The stage or provider exists but this run lacks its required upstream artifact or it is not yet executed by this orchestrator.",
            "actor_ready": package_stage.get("status") == "completed",
        },
        "next_action": "Use the packaged actor when the evidence-gated package stage passes; otherwise resolve the blocked stage reasons and complete the missing actor acceptance evidence.",
    }
    report_path = output / "creation-workflow.json"
    report_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result["report_path"] = str(report_path)
    return result

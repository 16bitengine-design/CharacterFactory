"""Validation contract for reusable, anatomy-aware motion libraries."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

CATEGORIES = {"locomotion", "gesture", "expression", "interaction"}
ANATOMY_FAMILIES = {
    "biped", "quadruped", "avian", "winged", "serpentine",
    "multi_limb", "mechanical", "abstract", "custom",
}


class MotionLibraryError(ValueError):
    """Motion library is incomplete or internally inconsistent."""


def validate_motion_library(data: Any, character_id: str | None = None) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise MotionLibraryError("Motion library must be a JSON object.")
    if data.get("schema_version") != "1.0":
        raise MotionLibraryError("schema_version must be '1.0'.")
    identity = data.get("character_id")
    if not isinstance(identity, str) or not identity.strip():
        raise MotionLibraryError("character_id must be a non-empty string.")
    if character_id is not None and identity != character_id:
        raise MotionLibraryError("Motion library character_id does not match the actor.")
    families = data.get("anatomy_families")
    if not isinstance(families, list) or not families or any(
        not isinstance(item, str) or item not in ANATOMY_FAMILIES for item in families
    ) or len(set(families)) != len(families):
        raise MotionLibraryError("anatomy_families must be a non-empty unique list of supported families.")
    clips = data.get("clips")
    if not isinstance(clips, list) or not clips:
        raise MotionLibraryError("clips must be a non-empty array.")
    seen_ids: set[str] = set()
    seen_actions: set[str] = set()
    coverage: set[str] = set()
    normalized = []
    for index, clip in enumerate(clips):
        label = f"clips[{index}]"
        if not isinstance(clip, dict):
            raise MotionLibraryError(f"{label} must be an object.")
        clip_id, action = clip.get("id"), clip.get("action_name")
        if not isinstance(clip_id, str) or not clip_id.strip() or clip_id in seen_ids:
            raise MotionLibraryError(f"{label}.id must be non-empty and unique.")
        if not isinstance(action, str) or not action.strip() or action in seen_actions:
            raise MotionLibraryError(f"{label}.action_name must be non-empty and unique.")
        category = clip.get("category")
        if category not in CATEGORIES:
            raise MotionLibraryError(f"{label}.category must be one of {sorted(CATEGORIES)}.")
        start, end, fps = clip.get("frame_start"), clip.get("frame_end"), clip.get("fps")
        if isinstance(start, bool) or not isinstance(start, (int, float)) or not math.isfinite(start):
            raise MotionLibraryError(f"{label}.frame_start must be a finite number.")
        if isinstance(end, bool) or not isinstance(end, (int, float)) or not math.isfinite(end) or end <= start:
            raise MotionLibraryError(f"{label}.frame_end must be finite and greater than frame_start.")
        if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
            raise MotionLibraryError(f"{label}.fps must be a positive finite number.")
        keyframes = clip.get("keyframe_count")
        if isinstance(keyframes, bool) or not isinstance(keyframes, int) or keyframes < 2:
            raise MotionLibraryError(f"{label}.keyframe_count must be an integer of at least 2.")
        loop = clip.get("loop")
        if not isinstance(loop, dict) or not isinstance(loop.get("enabled"), bool):
            raise MotionLibraryError(f"{label}.loop.enabled must be boolean.")
        if loop["enabled"] and loop.get("seamless_verified") is not True:
            raise MotionLibraryError(f"{label} is marked looping but has no verified seamless loop.")
        root_motion = clip.get("root_motion")
        if not isinstance(root_motion, dict) or not isinstance(root_motion.get("enabled"), bool):
            raise MotionLibraryError(f"{label}.root_motion.enabled must be boolean.")
        if root_motion["enabled"] and root_motion.get("mode") not in {"in_place", "forward", "trajectory"}:
            raise MotionLibraryError(f"{label}.root_motion.mode must describe the motion convention.")
        supported = clip.get("anatomy_families", families)
        if not isinstance(supported, list) or not supported or any(
            family not in families for family in supported
        ):
            raise MotionLibraryError(f"{label}.anatomy_families must be a non-empty subset of library families.")
        tags = clip.get("tags", [])
        if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
            raise MotionLibraryError(f"{label}.tags must be a list of non-empty strings.")
        seen_ids.add(clip_id)
        seen_actions.add(action)
        coverage.add(category)
        normalized.append({
            "id": clip_id, "action_name": action, "category": category,
            "duration_seconds": round((end - start) / fps, 6),
            "anatomy_families": supported,
        })
    missing = sorted(CATEGORIES - coverage)
    if missing:
        raise MotionLibraryError(f"Motion library lacks required category coverage: {missing}.")
    profiles = data.get("retarget_profiles", [])
    if not isinstance(profiles, list):
        raise MotionLibraryError("retarget_profiles must be an array.")
    profile_ids: set[str] = set()
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            raise MotionLibraryError(f"retarget_profiles[{index}] must be an object.")
        pid = profile.get("id")
        source, target = profile.get("source_anatomy"), profile.get("target_anatomy")
        if not isinstance(pid, str) or not pid.strip() or pid in profile_ids:
            raise MotionLibraryError(f"retarget_profiles[{index}].id must be unique.")
        if source not in families or target not in families or source == target:
            raise MotionLibraryError(f"retarget_profiles[{index}] must map two distinct supported anatomy families.")
        if profile.get("mapping_asset") is not None and (
            not isinstance(profile["mapping_asset"], str) or not profile["mapping_asset"].strip()
        ):
            raise MotionLibraryError(f"retarget_profiles[{index}].mapping_asset must be a non-empty path.")
        profile_ids.add(pid)
    return {
        "character_id": identity,
        "anatomy_families": families,
        "clip_count": len(clips),
        "category_coverage": sorted(coverage),
        "retarget_profile_count": len(profiles),
        "clips": normalized,
        "limitations": [
            "Metadata validation does not inspect Blender action curves or prove motion quality.",
            "Seamless loop verification is asserted by the supplied authoring/QA process, not recomputed here.",
            "Cross-anatomy retarget profiles require runtime deformation and contact validation.",
        ],
    }


def validate_motion_library_file(path: str | Path, character_id: str | None = None) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MotionLibraryError(f"Cannot read motion library JSON: {exc}") from exc
    return validate_motion_library(data, character_id)


def validate_motion_library_against_animation_report(
    library: Any, animation_report: Any, character_id: str | None = None,
) -> dict[str, Any]:
    """Require every declared reusable clip to exist in a real Blender action report."""
    contract = validate_motion_library(library, character_id)
    if not isinstance(animation_report, dict) or animation_report.get("schema_version") != "1.0":
        raise MotionLibraryError("Blender animation report must use schema_version 1.0.")
    if animation_report.get("status") != "passed":
        raise MotionLibraryError("Blender animation report did not pass.")
    actions = animation_report.get("actions")
    if not isinstance(actions, list):
        raise MotionLibraryError("Blender animation report must contain an actions array.")
    by_name: dict[str, dict[str, Any]] = {}
    for action in actions:
        if not isinstance(action, dict) or not isinstance(action.get("name"), str):
            raise MotionLibraryError("Blender animation report contains a malformed action.")
        if action["name"] in by_name:
            raise MotionLibraryError("Blender animation report contains duplicate action names.")
        by_name[action["name"]] = action
        if action.get("status") != "passed":
            raise MotionLibraryError(f"Blender action {action['name']} did not pass curve validation.")
    data_clips = library["clips"]
    verified = []
    for clip in data_clips:
        action = by_name.get(clip["action_name"])
        if action is None:
            raise MotionLibraryError(f"Motion clip {clip['id']} references missing Blender action {clip['action_name']!r}.")
        if action.get("fcurve_count", 0) < 1 or action.get("keyframe_count", 0) < clip["keyframe_count"]:
            raise MotionLibraryError(f"Blender action {clip['action_name']} has fewer curves/keyframes than the motion manifest declares.")
        for field in ("frame_start", "frame_end"):
            actual = action.get(field)
            if isinstance(actual, bool) or not isinstance(actual, (int, float)) or not math.isfinite(actual):
                raise MotionLibraryError(f"Blender action {clip['action_name']} has no finite {field}.")
            if not math.isclose(float(actual), float(clip[field]), rel_tol=0.0, abs_tol=1e-3):
                raise MotionLibraryError(f"Blender action {clip['action_name']} {field} does not match the motion manifest.")
        evaluation = action.get("evaluation")
        if isinstance(evaluation, dict) and evaluation.get("owner_count", 0) > 0 and evaluation.get("status") != "passed":
            raise MotionLibraryError(f"Assigned Blender action {clip['action_name']} failed sampled playback evaluation.")
        if clip["loop"]["enabled"]:
            owners = evaluation.get("owners", []) if isinstance(evaluation, dict) else []
            loop_checks = [owner.get("loop_continuity", {}) for owner in owners if isinstance(owner, dict)]
            if not loop_checks or not any(check.get("enabled") and check.get("status") == "passed" for check in loop_checks):
                raise MotionLibraryError(f"Looping motion clip {clip['id']} lacks passed runtime endpoint continuity evidence.")
        verified.append({"clip_id": clip["id"], "action_name": clip["action_name"],
                         "frame_start": action["frame_start"], "frame_end": action["frame_end"],
                         "keyframe_count": action["keyframe_count"],
                         "runtime_owner_count": evaluation.get("owner_count", 0) if isinstance(evaluation, dict) else 0})
    return {
        "status": "passed",
        "character_id": contract["character_id"],
        "clip_count": len(verified),
        "verified_clips": verified,
        "animation_action_count": len(actions),
        "limitations": [
            "Action-curve and sampled playback checks do not establish artistic motion quality.",
            "Unassigned reusable actions are structurally checked but are not evaluated as rendered performances.",
            "Cross-anatomy retargeting still requires separate target-rig deformation and contact tests.",
        ],
    }

"""Validate anatomy-neutral, explicitly authored Blender motion keyframes."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any


class MotionAuthoringError(ValueError):
    """Motion authoring data is unsafe or incomplete."""


_CHANNELS = {"location": 3, "rotation_euler": 3, "scale": 3}


def validate_motion_authoring(data: Any, character_id: str | None = None) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") != "1.0":
        raise MotionAuthoringError("Motion authoring manifest must be an object with schema_version 1.0.")
    identity = data.get("character_id")
    if not isinstance(identity, str) or not identity.strip():
        raise MotionAuthoringError("character_id must be a non-empty string.")
    if character_id is not None and identity != character_id:
        raise MotionAuthoringError("Motion authoring character_id does not match the actor.")
    anatomy = data.get("anatomy_type")
    if not isinstance(anatomy, str) or not anatomy.strip():
        raise MotionAuthoringError("anatomy_type must explicitly identify the target anatomy family.")
    clips = data.get("clips")
    if not isinstance(clips, list) or not clips:
        raise MotionAuthoringError("clips must be a non-empty list.")
    seen_ids: set[str] = set()
    seen_actions: set[str] = set()
    normalized = []
    for index, clip in enumerate(clips):
        label = f"clips[{index}]"
        if not isinstance(clip, dict):
            raise MotionAuthoringError(f"{label} must be an object.")
        clip_id, action = clip.get("id"), clip.get("action_name")
        if not isinstance(clip_id, str) or not clip_id.strip() or clip_id in seen_ids:
            raise MotionAuthoringError(f"{label}.id must be non-empty and unique.")
        if not isinstance(action, str) or not action.strip() or action in seen_actions:
            raise MotionAuthoringError(f"{label}.action_name must be non-empty and unique.")
        category = clip.get("category")
        if category not in {"locomotion", "gesture", "expression", "interaction"}:
            raise MotionAuthoringError(f"{label}.category is unsupported.")
        frames = clip.get("frames")
        if not isinstance(frames, list) or len(frames) < 2:
            raise MotionAuthoringError(f"{label}.frames must contain at least two keyframes.")
        previous = -math.inf
        canonical: dict[str, dict[str, dict[str, tuple[float, ...]]]] = {}
        total_keys = 0
        for frame_index, frame in enumerate(frames):
            if not isinstance(frame, dict):
                raise MotionAuthoringError(f"{label}.frames[{frame_index}] must be an object.")
            number = frame.get("frame")
            if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number) or number <= previous:
                raise MotionAuthoringError(f"{label} frame numbers must be finite and strictly increasing.")
            previous = number
            bones = frame.get("bones")
            if not isinstance(bones, dict) or not bones:
                raise MotionAuthoringError(f"{label}.frames[{frame_index}].bones must map explicit bone names to transforms.")
            for bone_name, channels in bones.items():
                if not isinstance(bone_name, str) or not bone_name.strip() or not isinstance(channels, dict) or not channels:
                    raise MotionAuthoringError(f"{label} contains an invalid bone transform.")
                for channel, values in channels.items():
                    if channel not in _CHANNELS or not isinstance(values, list) or len(values) != _CHANNELS[channel]:
                        raise MotionAuthoringError(f"{label} uses an invalid {channel!r} vector.")
                    try:
                        vector = tuple(float(value) for value in values)
                    except (TypeError, ValueError) as exc:
                        raise MotionAuthoringError(f"{label} transform values must be numeric.") from exc
                    if not all(math.isfinite(value) for value in vector):
                        raise MotionAuthoringError(f"{label} transform values must be finite.")
                    canonical.setdefault(bone_name, {}).setdefault(channel, {})[str(number)] = vector
                    total_keys += 1
        for bone_name, channels in canonical.items():
            for channel, values in channels.items():
                if len(values) < 2:
                    raise MotionAuthoringError(f"{label} needs at least two {channel} keys for bone {bone_name!r}.")
        loop = clip.get("loop", False)
        if not isinstance(loop, bool):
            raise MotionAuthoringError(f"{label}.loop must be boolean.")
        if loop:
            first, last = frames[0]["bones"], frames[-1]["bones"]
            for bone_name, channels in first.items():
                if bone_name not in last:
                    raise MotionAuthoringError(f"{label} loop endpoint omits bone {bone_name!r}.")
                for channel, values in channels.items():
                    if channel not in last[bone_name] or len(values) != len(last[bone_name][channel]):
                        raise MotionAuthoringError(f"{label} loop endpoint omits {bone_name}.{channel}.")
                    if any(not math.isclose(float(a), float(b), abs_tol=1e-5) for a, b in zip(values, last[bone_name][channel])):
                        raise MotionAuthoringError(f"{label} loop endpoint values differ for {bone_name}.{channel}.")
        start, end = float(frames[0]["frame"]), float(frames[-1]["frame"])
        normalized.append({
            "id": clip_id, "action_name": action, "category": category,
            "frame_start": start, "frame_end": end,
            "keyframe_count": len(frames), "loop": loop,
            "bone_names": sorted(canonical), "transform_key_count": total_keys,
        })
        seen_ids.add(clip_id)
        seen_actions.add(action)
    return {"schema_version": "1.0", "character_id": identity, "anatomy_type": anatomy,
            "clip_count": len(normalized), "clips": normalized,
            "limitations": ["Motion poses are explicitly authored; this validator does not infer anatomy or generate choreography.",
                            "Bone names and transforms are verified against the target Blender rig at authoring time.",
                            "Loop endpoint values are checked here; runtime endpoint velocity and contact QA remain separate."]}


def validate_motion_authoring_file(path: str | Path, character_id: str | None = None) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MotionAuthoringError(f"Cannot read motion authoring manifest: {exc}") from exc
    return validate_motion_authoring(data, character_id)


def run_motion_authoring(blend_file: str | Path, manifest_path: str | Path,
                         output_blend: str | Path, report_path: str | Path,
                         blender: str = "blender", character_id: str | None = None) -> dict[str, Any]:
    source, manifest = Path(blend_file), Path(manifest_path)
    output, report = Path(output_blend), Path(report_path)
    if not source.is_file():
        raise FileNotFoundError(f"Blender project not found: {source}")
    contract = validate_motion_authoring_file(manifest, character_id)
    executable = str(Path(blender)) if Path(blender).is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    script = Path(__file__).resolve().parents[2] / "blender" / "author_motion_library.py"
    if not script.is_file():
        raise FileNotFoundError(f"Motion authoring script not found: {script}")
    output.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    command = [executable, "--background", str(source.resolve()), "--python", str(script),
               "--", "--manifest", str(manifest.resolve()), "--output", str(output.resolve()),
               "--report", str(report.resolve())]
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise MotionAuthoringError(f"Blender motion authoring exited with code {completed.returncode}.")
    if not output.is_file() or output.stat().st_size == 0 or not report.is_file():
        raise MotionAuthoringError("Blender did not produce a non-empty project and motion authoring report.")
    try:
        result = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MotionAuthoringError(f"Cannot read Blender motion authoring report: {exc}") from exc
    if (result.get("status") != "passed" or result.get("character_id") != contract["character_id"]
            or result.get("anatomy_type") != contract["anatomy_type"]):
        raise MotionAuthoringError("Blender motion authoring report failed or has a different character identity/anatomy family.")
    actions = result.get("actions")
    if result.get("created_action_count") != contract["clip_count"] or not isinstance(actions, list) or len(actions) != contract["clip_count"]:
        raise MotionAuthoringError("Blender did not create every declared motion action.")
    by_name = {item.get("action_name"): item for item in actions if isinstance(item, dict)}
    for clip in contract["clips"]:
        action = by_name.get(clip["action_name"])
        if action is None:
            raise MotionAuthoringError(f"Blender report is missing action {clip['action_name']!r}.")
        if (action.get("fcurve_count", 0) < 1 or action.get("keyframe_count", 0) < 2
                or not math.isclose(float(action.get("frame_start", -1)), clip["frame_start"], abs_tol=1e-3)
                or not math.isclose(float(action.get("frame_end", -1)), clip["frame_end"], abs_tol=1e-3)):
            raise MotionAuthoringError(f"Blender action {clip['action_name']} failed curve/keyframe/frame-range checks.")
    return {"status": "passed", "blend_file": str(output), "report": str(report),
            "character_id": contract["character_id"], "clip_count": contract["clip_count"],
            "actions": actions, "limitations": contract["limitations"]}

"""Anatomy-neutral facial control, expression and viseme manifest validation."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

TARGET_TYPES = {"bone", "shape_key", "custom_property"}
FEATURE_TYPES = {
    "jaw", "eye", "eyelid", "brow", "lip", "beak", "muzzle",
    "mandible", "tongue", "cheek", "face_plate", "antenna",
    "whisker", "crest", "custom",
}
REQUIRED_VISEMES = {"closed", "open", "wide", "rounded", "teeth"}


class FacialRigError(ValueError):
    """Facial rig manifest is invalid or incomplete."""


def validate_facial_rig(data: Any, character_id: str | None = None) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise FacialRigError("Facial rig must be a JSON object.")
    if data.get("schema_version") != "1.0":
        raise FacialRigError("schema_version must be '1.0'.")
    identity = data.get("character_id")
    if not isinstance(identity, str) or not identity.strip():
        raise FacialRigError("character_id must be a non-empty string.")
    if character_id is not None and identity != character_id:
        raise FacialRigError("Facial rig character_id does not match the actor.")
    anatomy = data.get("anatomy")
    if not isinstance(anatomy, dict) or not isinstance(anatomy.get("family"), str) or not anatomy["family"].strip():
        raise FacialRigError("anatomy.family must identify the facial anatomy family.")
    features = data.get("features")
    controls = data.get("controls")
    if not isinstance(features, list) or not features:
        raise FacialRigError("features must be a non-empty array.")
    if not isinstance(controls, list) or not controls:
        raise FacialRigError("controls must be a non-empty array.")
    feature_ids: set[str] = set()
    for i, feature in enumerate(features):
        if not isinstance(feature, dict):
            raise FacialRigError(f"features[{i}] must be an object.")
        fid, kind = feature.get("id"), feature.get("type")
        if not isinstance(fid, str) or not fid.strip() or fid in feature_ids:
            raise FacialRigError(f"features[{i}].id must be non-empty and unique.")
        if not isinstance(kind, str) or kind not in FEATURE_TYPES:
            raise FacialRigError(f"features[{i}].type is unsupported.")
        feature_ids.add(fid)
    control_ids: set[str] = set()
    for i, control in enumerate(controls):
        if not isinstance(control, dict):
            raise FacialRigError(f"controls[{i}] must be an object.")
        cid, target_type, target = control.get("id"), control.get("target_type"), control.get("target")
        if not isinstance(cid, str) or not cid.strip() or cid in control_ids:
            raise FacialRigError(f"controls[{i}].id must be non-empty and unique.")
        if not isinstance(target_type, str) or target_type not in TARGET_TYPES or not isinstance(target, str) or not target.strip():
            raise FacialRigError(f"controls[{i}] requires a supported target_type and non-empty target.")
        if control.get("feature_id") not in feature_ids:
            raise FacialRigError(f"controls[{i}].feature_id must reference a declared feature.")
        minimum, maximum, neutral = control.get("min"), control.get("max"), control.get("neutral", 0.0)
        for name, value in (("min", minimum), ("max", maximum), ("neutral", neutral)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise FacialRigError(f"controls[{i}].{name} must be a finite number.")
        if minimum >= maximum or not minimum <= neutral <= maximum:
            raise FacialRigError(f"controls[{i}] has invalid range or neutral value.")
        control_ids.add(cid)
    def validate_pose_map(mapping: Any, label: str) -> None:
        if not isinstance(mapping, dict) or not mapping:
            raise FacialRigError(f"{label} must map at least one control.")
        for control_id, value in mapping.items():
            if control_id not in control_ids:
                raise FacialRigError(f"{label} references unknown control: {control_id}.")
            control = next(item for item in controls if item["id"] == control_id)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise FacialRigError(f"{label}.{control_id} must be a finite number.")
            if not control["min"] <= value <= control["max"]:
                raise FacialRigError(f"{label}.{control_id} is outside its control range.")
    expressions = data.get("expressions")
    if not isinstance(expressions, list) or not expressions:
        raise FacialRigError("expressions must be a non-empty array.")
    expression_ids: set[str] = set()
    for i, expression in enumerate(expressions):
        if not isinstance(expression, dict):
            raise FacialRigError(f"expressions[{i}] must be an object.")
        eid = expression.get("id")
        if not isinstance(eid, str) or not eid.strip() or eid in expression_ids:
            raise FacialRigError(f"expressions[{i}].id must be non-empty and unique.")
        validate_pose_map(expression.get("pose"), f"expressions[{i}].pose")
        expression_ids.add(eid)
    visemes = data.get("visemes")
    if not isinstance(visemes, dict):
        raise FacialRigError("visemes must be an object keyed by phonetic shape.")
    missing = sorted(REQUIRED_VISEMES - visemes.keys())
    if missing:
        raise FacialRigError(f"viseme coverage is incomplete; missing {missing}.")
    for name, pose in visemes.items():
        if not isinstance(name, str) or not name.strip():
            raise FacialRigError("viseme names must be non-empty strings.")
        validate_pose_map(pose, f"visemes.{name}")
    phoneme_map = data.get("phoneme_map")
    if phoneme_map is not None:
        if not isinstance(phoneme_map, dict) or not phoneme_map:
            raise FacialRigError("phoneme_map must be a non-empty object when provided.")
        for phoneme, viseme in phoneme_map.items():
            if not isinstance(phoneme, str) or not phoneme.strip() or not isinstance(viseme, str) or viseme not in visemes:
                raise FacialRigError(f"phoneme_map contains an invalid phoneme or unknown viseme: {phoneme}.")
    symmetry = data.get("symmetry", {})
    if not isinstance(symmetry, dict):
        raise FacialRigError("symmetry must be an object.")
    pairs = symmetry.get("control_pairs", [])
    if not isinstance(pairs, list):
        raise FacialRigError("symmetry.control_pairs must be an array.")
    for pair in pairs:
        if (not isinstance(pair, list) or len(pair) != 2 or
                any(not isinstance(item, str) or item not in control_ids for item in pair) or pair[0] == pair[1]):
            raise FacialRigError("Each symmetry pair must contain two distinct declared control IDs.")
    return {
        "character_id": identity,
        "anatomy_family": anatomy["family"],
        "feature_count": len(features),
        "control_count": len(controls),
        "expression_count": len(expressions),
        "viseme_count": len(visemes),
        "required_viseme_coverage": sorted(REQUIRED_VISEMES),
        "symmetry_pair_count": len(pairs),\n        "phoneme_mapping_count": len(phoneme_map or {}),
        "limitations": [
            "Manifest validation does not prove Blender targets exist or controls deform the intended geometry.",
            "Audio-to-phoneme alignment and real-time lip-sync playback are separate pipeline stages.",
            "Viseme labels describe articulation intent; each anatomy must author an appropriate visible equivalent.",
        ],
    }


def validate_facial_rig_file(path: str | Path, character_id: str | None = None) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FacialRigError(f"Cannot read facial rig JSON: {exc}") from exc
    return validate_facial_rig(data, character_id)

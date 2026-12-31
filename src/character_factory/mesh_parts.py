"""Validation for explicit multi-mesh rigging policies."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def validate_mesh_parts_config(data: Any) -> dict[str, Any]:
    """Validate a manifest that assigns weighted or rigid behaviour per mesh."""
    if not isinstance(data, Mapping):
        raise ValueError("Mesh-part config must be a JSON object.")
    if str(data.get("schema_version", "1.0")) != "1.0":
        raise ValueError("Mesh-part config schema_version must be '1.0'.")
    meshes = data.get("meshes")
    if not isinstance(meshes, list) or not meshes:
        raise ValueError("Mesh-part config requires a non-empty meshes list.")
    normalized = []
    seen = set()
    for index, part in enumerate(meshes):
        label = f"meshes[{index}]"
        if not isinstance(part, Mapping):
            raise ValueError(f"{label} must be an object.")
        name = part.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label}.name must be a non-empty string.")
        if name in seen:
            raise ValueError(f"Duplicate mesh-part name: {name}")
        seen.add(name)
        mode = part.get("mode")
        if mode not in {"weighted", "rigid"}:
            raise ValueError(f"{label}.mode must be 'weighted' or 'rigid'.")
        item = {"name": name, "mode": mode}
        if mode == "rigid":
            attach_bone = part.get("attach_bone")
            if not isinstance(attach_bone, str) or not attach_bone.strip():
                raise ValueError(f"{label}.attach_bone is required for rigid parts.")
            item["attach_bone"] = attach_bone
            if "allowed_bones" in part:
                raise ValueError(f"{label}.allowed_bones is only valid for weighted parts.")
        else:
            allowed = part.get("allowed_bones")
            if allowed is not None:
                if (not isinstance(allowed, list) or not allowed
                        or any(not isinstance(value, str) or not value.strip() for value in allowed)
                        or len(set(allowed)) != len(allowed)):
                    raise ValueError(f"{label}.allowed_bones must be a non-empty list of unique bone names.")
                item["allowed_bones"] = list(allowed)
        normalized.append(item)
    return {"schema_version": "1.0", "meshes": normalized}

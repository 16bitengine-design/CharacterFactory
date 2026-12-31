"""Validation for anatomy-aware, provider-neutral rig definitions.

A rig definition describes joint placement and hierarchy; it is not a skinning
solution. Vertex weights and deformation quality are validated separately.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from character_factory.anatomy import get_profile


def _vector(value: Any, field: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{field} must be a three-number vector.")
    try:
        result = tuple(float(component) for component in value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must contain only numbers.") from exc
    if not all(math.isfinite(component) for component in result):
        raise ValueError(f"{field} must contain finite numbers.")
    return result


def validate_rig_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a rig hierarchy and return a normalized plain dictionary."""
    if not isinstance(spec, Mapping):
        raise ValueError("Rig spec must be a JSON object.")
    anatomy = spec.get("anatomy_type")
    if not isinstance(anatomy, str):
        raise ValueError("Rig spec requires a string anatomy_type.")
    get_profile(anatomy)

    bones = spec.get("bones")
    if not isinstance(bones, list) or not bones:
        raise ValueError("Rig spec requires a non-empty bones list.")

    normalized: list[dict[str, Any]] = []
    by_name: dict[str, dict[str, Any]] = {}
    for index, bone in enumerate(bones):
        label = f"bones[{index}]"
        if not isinstance(bone, Mapping):
            raise ValueError(f"{label} must be an object.")
        name = bone.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label}.name must be a non-empty string.")
        if name in by_name:
            raise ValueError(f"Duplicate bone name: {name}")
        head = _vector(bone.get("head"), f"{label}.head")
        tail = _vector(bone.get("tail"), f"{label}.tail")
        if math.dist(head, tail) <= 1e-8:
            raise ValueError(f"Bone '{name}' must have non-zero length.")
        parent = bone.get("parent")
        if parent is not None and (not isinstance(parent, str) or not parent.strip()):
            raise ValueError(f"{label}.parent must be null or a non-empty string.")
        if not isinstance(bone.get("deform", True), bool):
            raise ValueError(f"{label}.deform must be boolean.")
        constraints = bone.get("constraints", [])
        if not isinstance(constraints, list) or not all(isinstance(item, Mapping) for item in constraints):
            raise ValueError(f"{label}.constraints must be a list of objects.")
        item = {
            "name": name,
            "parent": parent,
            "head": head,
            "tail": tail,
            "deform": bone.get("deform", True),
            "constraints": [dict(entry) for entry in constraints],
        }
        normalized.append(item)
        by_name[name] = item

    roots = [bone["name"] for bone in normalized if bone["parent"] is None]
    if len(roots) != 1:
        raise ValueError("Rig spec must contain exactly one root bone.")
    for bone in normalized:
        parent = bone["parent"]
        if parent is not None and parent not in by_name:
            raise ValueError(f"Bone '{bone['name']}' references missing parent '{parent}'.")

    for bone in normalized:
        visited: set[str] = set()
        current: dict[str, Any] | None = bone
        while current is not None:
            name = current["name"]
            if name in visited:
                raise ValueError(f"Rig hierarchy contains a cycle involving '{name}'.")
            visited.add(name)
            parent = current["parent"]
            current = by_name.get(parent) if parent is not None else None

    return {
        "schema_version": str(spec.get("schema_version", "1.0")),
        "character_id": str(spec.get("character_id", "")).strip(),
        "anatomy_type": anatomy,
        "bones": normalized,
    }

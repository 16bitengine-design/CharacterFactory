"""Dependency-free structural inspection for binary glTF 2.0 (GLB) files.

This reports what is present in the container. It does not prove that Bloodshot,
Blender, or another runtime can render or animate those features correctly.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

GLB_MAGIC = 0x46546C67
JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942


class GlbInspectionError(ValueError):
    """The file is not a structurally readable GLB 2.0 container."""


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def inspect_glb(path: str | Path) -> dict[str, Any]:
    """Read a GLB container and summarize actor-relevant glTF structures."""
    file_path = Path(path)
    raw = file_path.read_bytes()
    if len(raw) < 20:
        raise GlbInspectionError("File is too small to contain a GLB header and JSON chunk.")

    magic, version, declared_length = struct.unpack_from("<III", raw, 0)
    if magic != GLB_MAGIC:
        raise GlbInspectionError("Invalid GLB magic; expected 'glTF'.")
    if version != 2:
        raise GlbInspectionError(f"Unsupported GLB version {version}; expected 2.")
    if declared_length != len(raw):
        raise GlbInspectionError(
            f"GLB length header says {declared_length} bytes but file has {len(raw)}."
        )

    offset = 12
    chunks: list[tuple[int, bytes]] = []
    while offset < len(raw):
        if offset + 8 > len(raw):
            raise GlbInspectionError("Truncated GLB chunk header.")
        chunk_length, chunk_type = struct.unpack_from("<II", raw, offset)
        offset += 8
        end = offset + chunk_length
        if end > len(raw):
            raise GlbInspectionError("GLB chunk extends beyond the declared file length.")
        chunks.append((chunk_type, raw[offset:end]))
        offset = end

    if not chunks or chunks[0][0] != JSON_CHUNK:
        raise GlbInspectionError("The first GLB chunk must be JSON.")
    json_chunks = [data for kind, data in chunks if kind == JSON_CHUNK]
    if len(json_chunks) != 1:
        raise GlbInspectionError("GLB must contain exactly one JSON chunk.")
    try:
        document = json.loads(json_chunks[0].rstrip(b" \\t\\r\\n\\0").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GlbInspectionError(f"GLB JSON chunk is invalid: {exc}") from exc
    if not isinstance(document, dict) or _object(document.get("asset")).get("version") != "2.0":
        raise GlbInspectionError("glTF asset.version must be '2.0'.")

    array_keys = ("nodes", "meshes", "materials", "skins", "animations", "textures", "images", "buffers")
    arrays = {key: document.get(key) if isinstance(document.get(key), list) else [] for key in array_keys}
    mesh_primitives = [
        primitive
        for mesh in arrays["meshes"]
        for primitive in (_object(mesh).get("primitives") or [])
        if isinstance(primitive, dict)
    ]
    weighted_primitives = sum(
        1 for primitive in mesh_primitives
        if isinstance(primitive.get("attributes"), dict)
        and "JOINTS_0" in primitive["attributes"]
        and "WEIGHTS_0" in primitive["attributes"]
    )
    morph_targets = sum(
        len(primitive.get("targets", []))
        for primitive in mesh_primitives
        if isinstance(primitive.get("targets", []), list)
    )
    joint_count = sum(
        len(_object(skin).get("joints", []))
        for skin in arrays["skins"]
        if isinstance(_object(skin).get("joints", []), list)
    )
    skinned_nodes = sum(1 for node in arrays["nodes"] if isinstance(node, dict) and "skin" in node)
    animation_channels = sum(
        len(_object(animation).get("channels", []))
        for animation in arrays["animations"]
        if isinstance(_object(animation).get("channels", []), list)
    )
    node_names = [
        node["name"] for node in arrays["nodes"]
        if isinstance(node, dict) and isinstance(node.get("name"), str)
    ]
    external_uris = []
    for section in ("buffers", "images"):
        for item in arrays[section]:
            uri = _object(item).get("uri")
            if isinstance(uri, str) and not uri.startswith("data:"):
                external_uris.append(f"{section}:{uri}")

    bin_chunks = [data for kind, data in chunks if kind == BIN_CHUNK]
    declared_buffer_bytes = sum(
        int(_object(buffer).get("byteLength", 0))
        for buffer in arrays["buffers"]
        if isinstance(_object(buffer).get("byteLength", 0), int)
    )
    bin_bytes = sum(len(chunk) for chunk in bin_chunks)
    if declared_buffer_bytes > bin_bytes and bin_chunks:
        raise GlbInspectionError(
            f"glTF buffers declare {declared_buffer_bytes} bytes but GLB BIN chunks contain {bin_bytes}."
        )

    bloodshot_static_scene_compatible = (
        len(arrays["meshes"]) > 0
        and skinned_nodes == 0
        and weighted_primitives == 0
        and len(arrays["skins"]) == 0
        and len(arrays["animations"]) == 0
        and morph_targets == 0
    )

    return {
        "path": str(file_path),
        "valid_glb2_container": True,
        "file_bytes": len(raw),
        "json_bytes": len(json_chunks[0]),
        "binary_chunk_bytes": bin_bytes,
        "features": {
            "nodes": len(arrays["nodes"]),
            "meshes": len(arrays["meshes"]),
            "mesh_primitives": len(mesh_primitives),
            "materials": len(arrays["materials"]),
            "skins": len(arrays["skins"]),
            "skin_joints_total": joint_count,
            "skinned_nodes": skinned_nodes,
            "weighted_mesh_primitives": weighted_primitives,
            "animations": len(arrays["animations"]),
            "animation_channels": animation_channels,
            "morph_targets_total": morph_targets,
            "textures": len(arrays["textures"]),
            "images": len(arrays["images"]),
        },
        "node_names": node_names,
        "bloodshot_static_scene_compatible": bloodshot_static_scene_compatible,
        "external_uris": external_uris,
        "limitations": [
            "Structural presence is not proof of correct deformation, playback, shading, or runtime compatibility.",
            "This inspector does not decode vertex attributes, evaluate skin weights, or compare rendered pixels.",
            "A GLB passing this check is not automatically Bloodshot-compatible.",
        ],
    }


def check_requirements(
    report: dict[str, Any],
    *,
    require_skin: bool = False,
    require_animation: bool = False,
    require_morph_targets: bool = False,
    require_materials: bool = False,
    require_bloodshot_static_scene: bool = False,
) -> list[str]:
    """Return unmet feature requirements for an actor hand-off gate."""
    features = report["features"]
    missing = []
    checks = (
        (require_skin, features["skins"] > 0, "No skin/skeleton found."),
        (require_skin, features["skinned_nodes"] > 0, "No mesh node references a skin."),
        (require_skin, features["weighted_mesh_primitives"] > 0, "No mesh primitive contains both JOINTS_0 and WEIGHTS_0."),
        (require_animation, features["animations"] > 0 and features["animation_channels"] > 0, "No animation clip with channels found."),
        (require_morph_targets, features["morph_targets_total"] > 0, "No morph targets found."),
        (require_materials, features["materials"] > 0, "No materials found."),
        (require_bloodshot_static_scene, report["bloodshot_static_scene_compatible"], "Not compatible with Bloodshot's current generic static-scene GLB importer; export without skinning, JOINTS_0/WEIGHTS_0, animation clips and morph targets."),
    )
    for required, present, message in checks:
        if required and not present:
            missing.append(message)
    return missing

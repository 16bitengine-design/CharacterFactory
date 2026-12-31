"""Build an anatomy-specific Blender armature and optionally generate heuristic weights.

Run through Blender:
  blender --background --python blender/build_rig.py -- --spec ... --output ...
Weight generation is an opt-in spatial nearest-bone-segment heuristic. It does
not infer anatomy or replace deformation review.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mesh-name", default="")
    parser.add_argument("--mesh-config", help="JSON manifest describing weighted and rigid mesh parts")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input-glb", help="Import a reconstructed GLB into the fresh Blender scene")
    source.add_argument("--input-blend", help="Open an existing Blender scene before building the rig")
    parser.add_argument("--armature-name", default="CharacterFactory_Rig")
    parser.add_argument("--generate-weights", action="store_true",
                        help="Generate opt-in inverse-distance weights from nearest deform-bone segments")
    parser.add_argument("--max-influences", type=int, default=4)
    parser.add_argument("--falloff-power", type=float, default=2.0)
    parser.add_argument("--allowed-bones", default="", help="Comma-separated deform bone allowlist for this mesh part")
    parser.add_argument("--max-distance", type=float, default=None,
                        help="Optional maximum mesh-local-to-rig-local distance; vertices outside remain unweighted")
    parser.add_argument("--smooth-iterations", type=int, default=0,
                        help="Optional topology-aware weight smoothing passes (0 disables smoothing)")
    parser.add_argument("--smooth-factor", type=float, default=0.5,
                        help="Neighbour blend factor for weight smoothing, between 0 and 1")
    return parser.parse_args(argv)


def generate_spatial_weights(mesh, rig, spec, max_influences=4, falloff_power=2.0, max_distance=None, allowed_bones=None, smooth_iterations=0, smooth_factor=0.5):
    """Assign normalized spatial weights; return a transparent quality report."""
    repo_src = Path(__file__).resolve().parents[1] / "src"
    if str(repo_src) not in sys.path:
        sys.path.insert(0, str(repo_src))
    from character_factory.skinning import nearest_segment_weights, smooth_vertex_weights

    deform_bones = [
        {
            "name": bone.name,
            "head": tuple(bone.head_local),
            "tail": tuple(bone.tail_local),
            "deform": bone.use_deform,
        }
        for bone in rig.data.bones
    ]
    if not deform_bones or not any(bone["deform"] for bone in deform_bones):
        raise ValueError("Cannot generate skinning: the armature has no deform bones.")
    if len(mesh.data.vertices) == 0:
        raise ValueError("Cannot generate skinning for a mesh with no vertices.")
    eligible_names = {bone["name"] for bone in deform_bones if bone["deform"]}
    if allowed_bones is not None:
        unknown = set(allowed_bones) - eligible_names
        if unknown:
            raise ValueError("Unknown or non-deform allowed bone(s): " + ", ".join(sorted(unknown)))
        if not allowed_bones:
            raise ValueError("Bone allowlist cannot be empty.")
    # This is an explicit regeneration operation: remove old groups to avoid
    # accidentally retaining stale weights from a previous skeleton.
    for group in list(mesh.vertex_groups):
        mesh.vertex_groups.remove(group)
    groups = {
        bone["name"]: mesh.vertex_groups.new(name=bone["name"])
        for bone in deform_bones if bone["deform"] and (allowed_bones is None or bone["name"] in allowed_bones)
    }
    rig_inverse = rig.matrix_world.inverted()
    weighted_vertices = 0
    unweighted_vertices = 0
    influence_histogram = {}
    raw_weights = []
    adjacency = [set() for _ in mesh.data.vertices]
    for edge in mesh.data.edges:
        a, b = edge.vertices
        adjacency[a].add(b)
        adjacency[b].add(a)
    for vertex in mesh.data.vertices:
        world_position = mesh.matrix_world @ vertex.co
        rig_position = rig_inverse @ world_position
        weights = nearest_segment_weights(
            tuple(rig_position), deform_bones,
            max_influences=max_influences,
            falloff_power=falloff_power,
            max_distance=max_distance,
            allowed_bones=allowed_bones,
        )
        raw_weights.append(weights)
    if smooth_iterations:
        raw_weights = smooth_vertex_weights(
            raw_weights, adjacency, iterations=smooth_iterations,
            factor=smooth_factor, max_influences=max_influences,
        )
    for vertex, weights in zip(mesh.data.vertices, raw_weights):
        if not weights:
            unweighted_vertices += 1
            continue
        total = sum(weights.values())
        if abs(total - 1.0) > 1e-6:
            raise RuntimeError("Generated vertex weights are not normalized.")
        for name, weight in weights.items():
            groups[name].add([vertex.index], float(weight), "REPLACE")
        weighted_vertices += 1
        influence_histogram[str(len(weights))] = influence_histogram.get(str(len(weights)), 0) + 1

    return {
        "algorithm": "nearest_deform_bone_segment_inverse_distance",
        "weighted_vertices": weighted_vertices,
        "unweighted_vertices": unweighted_vertices,
        "deform_bone_count": len(groups),
        "max_influences": max_influences,
        "falloff_power": falloff_power,
        "max_distance": max_distance,
        "smooth_iterations": smooth_iterations,
        "smooth_factor": smooth_factor,
        "allowed_bones": sorted(allowed_bones) if allowed_bones is not None else None,
        "influence_count_histogram": influence_histogram,
        "quality_status": "heuristic_needs_visual_deformation_review",
    }


def import_mesh_source(input_glb=None, input_blend=None, mesh_name="", allow_multiple=False):
    """Load an optional GLB/Blend source and resolve one target mesh safely."""
    if input_glb:
        source = Path(input_glb).resolve()
        if not source.is_file():
            raise FileNotFoundError("Input GLB not found: " + str(source))
        before_names = {obj.name for obj in bpy.data.objects}
        result = bpy.ops.import_scene.gltf(filepath=str(source))
        if "FINISHED" not in result:
            raise RuntimeError("Blender glTF importer did not finish successfully.")
        imported = [obj for obj in bpy.data.objects if obj.name not in before_names and obj.type == "MESH"]
    elif input_blend:
        source = Path(input_blend).resolve()
        if not source.is_file():
            raise FileNotFoundError("Input Blender scene not found: " + str(source))
        bpy.ops.wm.open_mainfile(filepath=str(source))
        imported = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    else:
        return mesh_name
    if allow_multiple and not mesh_name:
        return [obj.name for obj in imported]
    if mesh_name:
        if not any(obj.name == mesh_name for obj in imported):
            raise ValueError("Requested mesh is not part of the loaded source: " + mesh_name)
        return mesh_name
    if len(imported) != 1:
        names = ", ".join(obj.name for obj in imported) or "(none)"
        raise ValueError("Loaded source must contain exactly one mesh unless --mesh-name is supplied; found: " + names)
    return imported[0].name


def build(spec, armature_name, mesh_name="", generate_weights=False,
          max_influences=4, falloff_power=2.0, max_distance=None, allowed_bones=None,
          mesh_parts=None, smooth_iterations=0, smooth_factor=0.5):
    data = bpy.data.armatures.new(armature_name + "_Data")
    rig = bpy.data.objects.new(armature_name, data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    edit_bones = {}
    for item in spec["bones"]:
        bone = data.edit_bones.new(item["name"])
        bone.head = item["head"]
        bone.tail = item["tail"]
        bone.use_deform = item.get("deform", True)
        edit_bones[item["name"]] = bone

    for item in spec["bones"]:
        parent = item.get("parent")
        if parent:
            edit_bones[item["name"]].parent = edit_bones[parent]
            edit_bones[item["name"]].use_connect = False

    bpy.ops.object.mode_set(mode="OBJECT")

    mesh = bpy.data.objects.get(mesh_name) if isinstance(mesh_name, str) and mesh_name else None
    if isinstance(mesh_name, str) and mesh_name and (mesh is None or mesh.type != "MESH"):
        raise ValueError("Requested mesh object was not found or is not a mesh: " + mesh_name)
    weight_reports = {}
    parts = mesh_parts or ([{"name": mesh_name, "mode": "weighted", "allowed_bones": allowed_bones}] if mesh else [])
    known_bones = {bone.name for bone in rig.data.bones if bone.use_deform}
    for part in parts:
        name = part["name"]
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            raise ValueError("Mesh part not found or is not a mesh: " + name)
        mode = part["mode"]
        if mode not in {"weighted", "rigid"}:
            raise ValueError("Mesh part mode must be 'weighted' or 'rigid': " + name)
        world_matrix = obj.matrix_world.copy()
        obj.parent = rig
        if mode == "rigid":
            attach_bone = part.get("attach_bone")
            if attach_bone not in known_bones:
                raise ValueError("Rigid mesh part requires an existing deform attach_bone: " + name)
            obj.parent_type = "BONE"
            obj.parent_bone = attach_bone
            for modifier in [item for item in obj.modifiers if item.type == "ARMATURE"]:
                obj.modifiers.remove(modifier)
            bpy.context.view_layer.update()
            pose_bone = rig.pose.bones[attach_bone]
            # Bone-parent transforms are evaluated at the bone tail by default.
            # Establish the inverse in world space, then restore the mesh's
            # pre-parenting world transform so the rest pose does not jump.
            bone_parent_world = (
                rig.matrix_world
                @ pose_bone.matrix
                @ Matrix.Translation((0.0, pose_bone.bone.length, 0.0))
            )
            obj.matrix_parent_inverse = bone_parent_world.inverted()
            obj.matrix_world = world_matrix
            weight_reports[name] = {"mode": "rigid", "attach_bone": attach_bone, "quality_status": "explicit_rigid_attachment"}
        else:
            obj.parent_type = "OBJECT"
            obj.parent_bone = ""
            obj.matrix_world = world_matrix
            modifier = next((item for item in obj.modifiers if item.type == "ARMATURE"), None)
            if modifier is None:
                modifier = obj.modifiers.new(name="CharacterFactory_Armature", type="ARMATURE")
            modifier.object = rig
            part_allowed = part.get("allowed_bones")
            if part_allowed is not None:
                unknown = set(part_allowed) - known_bones
                if unknown or not part_allowed:
                    raise ValueError("Invalid allowed_bones for mesh part " + name + ": " + ", ".join(sorted(unknown)))
            if generate_weights:
                weight_reports[name] = {"mode": "weighted", **generate_spatial_weights(
                    obj, rig, spec, max_influences, falloff_power, max_distance, part_allowed,
                    smooth_iterations, smooth_factor
                )}
            else:
                weight_reports[name] = {"mode": "weighted", "skinning_generated": False}
    if generate_weights and not parts:
        raise ValueError("--generate-weights requires at least one mesh part.")

    return rig, [bpy.data.objects.get(part["name"]) for part in parts], weight_reports


def main():
    args = parse_args()
    spec_path = Path(args.spec)
    output_path = Path(args.output)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not isinstance(spec.get("bones"), list):
        raise ValueError("Invalid rig spec: expected a JSON object with a bones list.")
    mesh_config = None
    if args.mesh_config:
        mesh_config_path = Path(args.mesh_config).resolve()
        mesh_config = json.loads(mesh_config_path.read_text(encoding="utf-8"))
        if not isinstance(mesh_config, dict) or not isinstance(mesh_config.get("meshes"), list) or not mesh_config["meshes"]:
            raise ValueError("Mesh config must be an object with a non-empty meshes list.")
        names = [part.get("name") for part in mesh_config["meshes"] if isinstance(part, dict)]
        if len(names) != len(mesh_config["meshes"]) or len(set(names)) != len(names) or any(not isinstance(name, str) or not name for name in names):
            raise ValueError("Mesh config requires unique, non-empty mesh names.")
        for part in mesh_config["meshes"]:
            if part.get("mode") not in {"weighted", "rigid"}:
                raise ValueError("Each mesh part mode must be weighted or rigid.")
            if part["mode"] == "rigid" and not part.get("attach_bone"):
                raise ValueError("Rigid mesh parts require attach_bone.")
            if part["mode"] == "weighted" and part.get("allowed_bones") is not None:
                allowed = part["allowed_bones"]
                if (not isinstance(allowed, list) or not allowed
                        or any(not isinstance(value, str) or not value.strip() for value in allowed)
                        or len(set(allowed)) != len(allowed)):
                    raise ValueError("Weighted mesh allowed_bones must be a non-empty list of unique bone names.")
            if part["mode"] == "rigid" and "allowed_bones" in part:
                raise ValueError("allowed_bones is only valid for weighted mesh parts.")
    resolved_mesh_name = import_mesh_source(args.input_glb, args.input_blend, args.mesh_name, allow_multiple=bool(mesh_config))
    if mesh_config:
        if args.allowed_bones:
            raise ValueError("Use per-part allowed_bones in --mesh-config instead of global --allowed-bones.")
        imported_names = set(resolved_mesh_name)
        configured_names = {part["name"] for part in mesh_config["meshes"]}
        missing = configured_names - imported_names
        if missing:
            raise ValueError("Mesh config references missing imported mesh(es): " + ", ".join(sorted(missing)))
        rig, meshes, weight_report = build(
            spec, args.armature_name, "", args.generate_weights,
            args.max_influences, args.falloff_power, args.max_distance,
            None, mesh_config["meshes"], args.smooth_iterations, args.smooth_factor,
        )
    else:
        rig, meshes, weight_report = build(
            spec, args.armature_name, resolved_mesh_name, args.generate_weights,
            args.max_influences, args.falloff_power, args.max_distance,
            [name.strip() for name in args.allowed_bones.split(",") if name.strip()] or None,
            None, args.smooth_iterations, args.smooth_factor,
        )
    rig["character_factory_character_id"] = str(spec.get("character_id", ""))
    rig["character_factory_anatomy_type"] = str(spec.get("anatomy_type", ""))
    mesh = meshes[0] if len(meshes) == 1 else None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    report = {
        "status": "succeeded",
        "character_id": spec.get("character_id", ""),
        "anatomy_type": spec.get("anatomy_type", ""),
        "armature": rig.name,
        "bone_count": len(rig.data.bones),
        "mesh_attached": mesh.name if mesh else None,
        "mesh_config": str(Path(args.mesh_config).resolve()) if args.mesh_config else None,
        "mesh_parts": [{"name": obj.name, "mode": next((part["mode"] for part in mesh_config["meshes"] if part["name"] == obj.name), "weighted") if mesh_config else "weighted"} for obj in meshes],
        "input_glb": str(Path(args.input_glb).resolve()) if args.input_glb else None,
        "input_blend": str(Path(args.input_blend).resolve()) if args.input_blend else None,
        "skinning_generated": weight_report is not None,
        "skinning": weight_report,
        "limitations": [
            "Spatial weights are a heuristic based on distance to deform-bone segments, not anatomy or surface-semantic inference.",
            "Weights must be reviewed and corrected in Blender; the report does not claim production-quality deformation.",
            "No facial controls, visemes, motion actions or audio lip-sync are generated.",
        ],
        "blend_file": str(output_path),
    }
    report_path = output_path.with_suffix(".rig-report.json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

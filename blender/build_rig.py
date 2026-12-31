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


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mesh-name", default="")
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
    return parser.parse_args(argv)


def generate_spatial_weights(mesh, rig, spec, max_influences=4, falloff_power=2.0, max_distance=None, allowed_bones=None):
    """Assign normalized spatial weights; return a transparent quality report."""
    repo_src = Path(__file__).resolve().parents[1] / "src"
    if str(repo_src) not in sys.path:
        sys.path.insert(0, str(repo_src))
    from character_factory.skinning import nearest_segment_weights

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
        "allowed_bones": sorted(allowed_bones) if allowed_bones is not None else None,
        "influence_count_histogram": influence_histogram,
        "quality_status": "heuristic_needs_visual_deformation_review",
    }


def import_mesh_source(input_glb=None, input_blend=None, mesh_name=""):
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
    if mesh_name:
        if not any(obj.name == mesh_name for obj in imported):
            raise ValueError("Requested mesh is not part of the loaded source: " + mesh_name)
        return mesh_name
    if len(imported) != 1:
        names = ", ".join(obj.name for obj in imported) or "(none)"
        raise ValueError("Loaded source must contain exactly one mesh unless --mesh-name is supplied; found: " + names)
    return imported[0].name


def build(spec, armature_name, mesh_name="", generate_weights=False,
          max_influences=4, falloff_power=2.0, max_distance=None, allowed_bones=None):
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

    mesh = bpy.data.objects.get(mesh_name) if mesh_name else None
    if mesh_name and (mesh is None or mesh.type != "MESH"):
        raise ValueError("Requested mesh object was not found or is not a mesh: " + mesh_name)
    weight_report = None
    if mesh is not None:
        world_matrix = mesh.matrix_world.copy()
        mesh.parent = rig
        mesh.matrix_world = world_matrix
        modifier = next((item for item in mesh.modifiers if item.type == "ARMATURE"), None)
        if modifier is None:
            modifier = mesh.modifiers.new(name="CharacterFactory_Armature", type="ARMATURE")
        modifier.object = rig
        if generate_weights:
            weight_report = generate_spatial_weights(
                mesh, rig, spec, max_influences, falloff_power, max_distance, allowed_bones
            )
    elif generate_weights:
        raise ValueError("--generate-weights requires --mesh-name.")

    return rig, mesh, weight_report


def main():
    args = parse_args()
    spec_path = Path(args.spec)
    output_path = Path(args.output)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not isinstance(spec.get("bones"), list):
        raise ValueError("Invalid rig spec: expected a JSON object with a bones list.")
    resolved_mesh_name = import_mesh_source(args.input_glb, args.input_blend, args.mesh_name)
    rig, mesh, weight_report = build(
        spec, args.armature_name, resolved_mesh_name, args.generate_weights,
        args.max_influences, args.falloff_power, args.max_distance,
        [name.strip() for name in args.allowed_bones.split(",") if name.strip()] or None,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    report = {
        "status": "succeeded",
        "character_id": spec.get("character_id", ""),
        "anatomy_type": spec.get("anatomy_type", ""),
        "armature": rig.name,
        "bone_count": len(rig.data.bones),
        "mesh_attached": mesh.name if mesh else None,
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

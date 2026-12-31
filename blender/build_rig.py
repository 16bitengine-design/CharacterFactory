"""Build a Blender armature from a validated CharacterFactory rig specification.

This creates anatomy-aware bone hierarchy only. It deliberately does not claim
to generate skin weights or a finished deforming actor.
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
    parser.add_argument("--armature-name", default="CharacterFactory_Rig")
    return parser.parse_args(argv)


def build(spec, armature_name, mesh_name=""):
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
    if mesh is not None:
        modifier = mesh.modifiers.new(name="CharacterFactory_Armature", type="ARMATURE")
        modifier.object = rig
        # No automatic weights: anatomy-specific skinning must be supplied and tested.
        mesh.parent = rig

    return rig, mesh


def main():
    args = parse_args()
    spec_path = Path(args.spec)
    output_path = Path(args.output)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not isinstance(spec.get("bones"), list):
        raise ValueError("Invalid rig spec: expected a JSON object with a bones list.")
    rig, mesh = build(spec, args.armature_name, args.mesh_name)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    report = {
        "status": "succeeded",
        "character_id": spec.get("character_id", ""),
        "anatomy_type": spec.get("anatomy_type", ""),
        "armature": rig.name,
        "bone_count": len(rig.data.bones),
        "mesh_attached": mesh.name if mesh else None,
        "skinning_generated": False,
        "limitations": ["Vertex weights were not generated. The armature modifier does not prove mesh deformation."],
        "blend_file": str(output_path),
    }
    report_path = output_path.with_suffix(".rig-report.json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

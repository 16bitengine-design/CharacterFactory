"""Export a rigged Blender project to GLB and report verified skin bindings."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--blend", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    blend = Path(args.blend).resolve()
    output = Path(args.output).resolve()
    if not blend.is_file():
        raise FileNotFoundError("Blender project not found: " + str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if len(armatures) != 1:
        raise RuntimeError("Rigged export requires exactly one armature; found " + str(len(armatures)))
    rig = armatures[0]
    skinned = [
        obj for obj in bpy.data.objects
        if obj.type == "MESH"
        and any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers)
        and len(obj.vertex_groups) > 0
    ]
    if not skinned:
        raise RuntimeError("No mesh has both an armature modifier and vertex groups; weighted skinning is not established.")
    output.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB", export_animations=True)
    if "FINISHED" not in result or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Blender GLB export did not produce a non-empty file.")
    report = {
        "schema_version": "1.0",
        "status": "passed",
        "blend_file": str(blend),
        "glb_file": str(output),
        "armature": rig.name,
        "bone_count": len(rig.data.bones),
        "weighted_meshes": [obj.name for obj in skinned],
        "limitations": [
            "The export proves structural skin bindings, not good weights or correct deformation.",
            "Heuristic weights require visual review and Blender deformation testing.",
            "Rigid bone-parented parts are exported but are not counted as weighted meshes."
        ]
    }
    report_path = output.with_suffix(".export-report.json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("CHARACTER_FACTORY_RIG_EXPORT_OK " + str(report_path))


if __name__ == "__main__":
    main()

"""Validate an authored Blender actor scene and export portable deliverables.

Run only through Blender:
  blender --background --python blender/export_character.py -- --spec ... --output-dir ...
The scene is authored input; this script does not claim to reconstruct or auto-rig a 2D image.
"""
import argparse
import json
import sys
from pathlib import Path

import bpy


def arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True)
    parser.add_argument("--output-dir", required=True)
    return parser.parse_args(argv)


def fail(message):
    raise RuntimeError(message)


def main():
    args = arguments()
    spec_path = Path(args.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    for key in ("character_id", "scene_file", "body_mesh", "armature"):
        if not spec.get(key):
            fail("Export spec requires non-empty '" + key + "'.")

    scene_file = Path(spec["scene_file"])
    if not scene_file.is_absolute():
        scene_file = (spec_path.parent / scene_file).resolve()
    if not scene_file.is_file():
        fail("Blender scene not found: " + str(scene_file))
    bpy.ops.wm.open_mainfile(filepath=str(scene_file))

    mesh = bpy.data.objects.get(spec["body_mesh"])
    rig = bpy.data.objects.get(spec["armature"])
    if mesh is None or mesh.type != "MESH":
        fail("Configured body_mesh does not resolve to a mesh object.")
    if rig is None or rig.type != "ARMATURE":
        fail("Configured armature does not resolve to an armature object.")
    if not any(mod.type == "ARMATURE" and mod.object == rig for mod in mesh.modifiers):
        fail("Body mesh must have an Armature modifier targeting the configured rig.")

    required_bones = spec.get("required_bones", [])
    missing_bones = [name for name in required_bones if name not in rig.data.bones]
    if missing_bones:
        fail("Missing required bones: " + ", ".join(missing_bones))

    required_shapes = spec.get("required_shape_keys", [])
    shape_keys = mesh.data.shape_keys
    available_shapes = set(shape_keys.key_blocks.keys()) if shape_keys else set()
    missing_shapes = [name for name in required_shapes if name not in available_shapes]
    if missing_shapes:
        fail("Missing required shape keys: " + ", ".join(missing_shapes))

    if spec.get("speech_lipsync", False) and not required_shapes:
        fail("Speech-enabled exports must declare required_shape_keys (viseme controls).")
    if spec.get("body_animation", True) and not rig.animation_data:
        fail("Body-animation export requires animation data or an authored action library.")

    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    stem = spec["character_id"]
    blend_path = output / (stem + ".blend")
    glb_path = output / (stem + ".glb")
    fbx_path = output / (stem + ".fbx")
    report_path = output / "validation-report.json"

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB", export_animations=True)
    bpy.ops.export_scene.fbx(filepath=str(fbx_path), use_selection=False, bake_anim=True)

    report = {
        "character_id": stem,
        "status": "passed",
        "scene_file": str(scene_file),
        "mesh": mesh.name,
        "armature": rig.name,
        "validated_bones": required_bones,
        "validated_shape_keys": required_shapes,
        "outputs": [str(blend_path), str(glb_path), str(fbx_path)],
        "limitations": [
            "Scene validation checks configured structural requirements, not artistic quality.",
            "Exported formats may not preserve every Blender feature identically; inspect each target application.",
            "Audio-to-viseme timing and performance quality require separate playback validation."
        ]
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("CHARACTER_FACTORY_EXPORT_OK " + str(report_path))


if __name__ == "__main__":
    main()

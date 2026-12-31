"""Validate an authored Blender actor scene and export portable deliverables.

Run only through Blender:
  blender --background --python blender/export_character.py -- --spec ... --output-dir ...
The scene is authored input; this script does not claim to reconstruct or auto-rig a 2D image.
"""
import argparse
import json
import math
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


def evaluated_world_vertices(obj):
    """Read evaluated mesh vertices in world space, including armature deformation."""
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world.copy()
        return [matrix @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def maximum_displacement(before, after):
    if len(before) != len(after):
        fail("Evaluated mesh vertex count changed during deformation probe.")
    if not before:
        return 0.0
    return max((a - b).length for a, b in zip(before, after))


def probe_bone_deformation(mesh, rig, bone_name, angle_degrees):
    """Rotate one pose bone and confirm the evaluated mesh responds."""
    pose_bone = rig.pose.bones.get(bone_name)
    if pose_bone is None:
        fail("Deformation probe references missing pose bone: " + bone_name)

    original_mode = pose_bone.rotation_mode
    original_rotation = pose_bone.rotation_euler.copy()
    try:
        before = evaluated_world_vertices(mesh)
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler.z += math.radians(float(angle_degrees))
        bpy.context.view_layer.update()
        after = evaluated_world_vertices(mesh)
        return maximum_displacement(before, after)
    finally:
        pose_bone.rotation_mode = original_mode
        pose_bone.rotation_euler = original_rotation
        bpy.context.view_layer.update()



def action_names(rig):
    """Collect actions assigned directly or through NLA strips."""
    names = set()
    animation_data = rig.animation_data
    if animation_data is None:
        return names
    if animation_data.action is not None:
        names.add(animation_data.action.name)
    for track in animation_data.nla_tracks:
        for strip in track.strips:
            if strip.action is not None:
                names.add(strip.action.name)
    return names


def weighted_vertex_count(mesh, group_name, minimum_weight=0.00001):
    """Count vertices with a meaningful assignment to a named vertex group."""
    group = mesh.vertex_groups.get(group_name)
    if group is None:
        return 0
    count = 0
    for vertex in mesh.data.vertices:
        for assignment in vertex.groups:
            if assignment.group == group.index and assignment.weight >= minimum_weight:
                count += 1
                break
    return count

def probe_shape_key(mesh, key_name, threshold):
    keys = mesh.data.shape_keys
    if keys is None or key_name not in keys.key_blocks:
        fail("Shape-key probe references missing key: " + key_name)
    key = keys.key_blocks[key_name]
    original = key.value
    basis = keys.key_blocks.get("Basis")
    if basis is None:
        fail("Mesh shape keys must contain a Basis key.")
    try:
        key.value = 1.0
        bpy.context.view_layer.update()
        displacement = max(
            ((key.data[i].co - basis.data[i].co).length for i in range(len(basis.data))),
            default=0.0,
        )
        if displacement < float(threshold):
            fail("Shape key '" + key_name + "' has no meaningful geometric effect.")
        return displacement
    finally:
        key.value = original
        bpy.context.view_layer.update()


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
    available_actions = action_names(rig)
    if spec.get("body_animation", True) and not available_actions:
        fail("Body-animation export requires at least one assigned action or NLA strip action.")

    weighted_bones = spec.get("required_weighted_bones", [])
    weight_results = {}
    for bone_name in weighted_bones:
        if bone_name not in rig.data.bones:
            fail("Weighted-bone check references missing bone: " + bone_name)
        count = weighted_vertex_count(mesh, bone_name)
        if count == 0:
            fail("No mesh vertices are weighted to required deform bone: " + bone_name)
        weight_results[bone_name] = count

    deformation_results = {}
    for probe in spec.get("deformation_probes", []):
        bone_name = probe.get("bone")
        if not bone_name:
            fail("Each deformation probe must define a bone.")
        displacement = probe_bone_deformation(
            mesh, rig, bone_name, probe.get("angle_degrees", 12.0)
        )
        if displacement < float(probe.get("minimum_displacement", 0.0001)):
            fail("Bone '" + bone_name + "' did not deform the mesh; max displacement=" + str(displacement))
        deformation_results[bone_name] = displacement

    shape_results = {}
    for key_name in spec.get("shape_key_probes", required_shapes):
        shape_results[key_name] = probe_shape_key(
            mesh, key_name, spec.get("minimum_shape_key_displacement", 0.0001)
        )

    required_actions = spec.get("required_actions", [])
    missing_actions = [name for name in required_actions if name not in available_actions]
    if missing_actions:
        fail("Missing required active/NLA actions: " + ", ".join(missing_actions))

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
        "deformation_probe_max_displacement": deformation_results,
        "shape_key_probe_max_displacement": shape_results,
        "validated_actions": required_actions,
        "available_actions": sorted(available_actions),
        "weighted_vertex_counts": weight_results,
        "outputs": [str(blend_path), str(glb_path), str(fbx_path)],
        "limitations": [
            "Deformation probes test selected joints only, not every pose or production motion.",
            "Shape-key probes verify geometric effect, not semantic correctness of viseme shapes.",
            "Audio-to-viseme timing and performance quality require separate playback validation.",
            "Exported formats may not preserve every Blender feature identically; inspect each target application."
        ]
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("CHARACTER_FACTORY_EXPORT_OK " + str(report_path))


if __name__ == "__main__":
    main()

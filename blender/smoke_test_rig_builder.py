"""Headless Blender integration fixture for weighted deformation and rigid attachment."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector


def _load_builder():
    path = Path(__file__).with_name("build_rig.py")
    spec = importlib.util.spec_from_file_location("character_factory_blender_build_rig", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _world_vertices(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    evaluated_mesh = evaluated.to_mesh()
    try:
        matrix_world = evaluated.matrix_world.copy()
        return [matrix_world @ vertex.co for vertex in evaluated_mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def _max_displacement(before, after):
    if len(before) != len(after):
        raise AssertionError("Evaluated mesh vertex count changed during pose test.")
    return max(((a - b).length for a, b in zip(before, after)), default=0.0)


def run(output_path: Path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    body_mesh = bpy.data.meshes.new("SmokeBodyMesh")
    body_mesh.from_pydata(
        [(-0.12, -0.08, 0.45), (0.12, -0.08, 0.45),
         (0.12, 0.08, 0.75), (-0.12, 0.08, 0.75)],
        [], [(0, 1, 2, 3)],
    )
    body_mesh.update()
    body = bpy.data.objects.new("SmokeBody", body_mesh)
    bpy.context.collection.objects.link(body)

    eye_mesh = bpy.data.meshes.new("SmokeEyeMesh")
    eye_mesh.from_pydata(
        [(0.22 + x, y, 0.78 + z)
         for x, y, z in [(-0.04, -0.04, -0.04), (0.04, -0.04, -0.04),
                         (0.04, 0.04, -0.04), (-0.04, 0.04, -0.04),
                         (-0.04, -0.04, 0.04), (0.04, -0.04, 0.04),
                         (0.04, 0.04, 0.04), (-0.04, 0.04, 0.04)]],
        [], [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (4, 0, 3, 7)],
    )
    eye_mesh.update()
    eye = bpy.data.objects.new("SmokeEye", eye_mesh)
    bpy.context.collection.objects.link(eye)

    rig_spec = {
        "character_id": "blender-runtime-smoke-test",
        "anatomy_type": "biped",
        "bones": [{"name": "head", "head": [0, 0, 0], "tail": [0, 0, 1], "deform": True}],
    }
    mesh_parts = [
        {"name": body.name, "mode": "weighted", "allowed_bones": ["head"]},
        {"name": eye.name, "mode": "rigid", "attach_bone": "head"},
    ]
    builder = _load_builder()
    rig, meshes, part_report = builder.build(
        rig_spec, "SmokeTestRig", generate_weights=True, mesh_parts=mesh_parts
    )
    bpy.context.view_layer.update()

    if eye.parent_type != "BONE" or eye.parent_bone != "head":
        raise AssertionError("Rigid eye is not attached to the head bone.")
    if any(mod.type == "ARMATURE" for mod in eye.modifiers):
        raise AssertionError("Rigid eye unexpectedly has an Armature modifier.")
    if not any(mod.type == "ARMATURE" and mod.object == rig for mod in body.modifiers):
        raise AssertionError("Weighted body is missing its Armature modifier.")

    head_group = body.vertex_groups.get("head")
    if head_group is None:
        raise AssertionError("Weighted body is missing the head vertex group.")
    for vertex in body.data.vertices:
        assignment = next((g.weight for g in vertex.groups if g.group == head_group.index), 0.0)
        if not math.isclose(assignment, 1.0, abs_tol=1e-5):
            raise AssertionError("Smoke fixture expected normalized full influence on head.")

    body_before = _world_vertices(body)
    eye_before = eye.matrix_world.translation.copy()
    rig.pose.bones["head"].rotation_mode = "XYZ"
    rig.pose.bones["head"].rotation_euler[1] = 0.65
    bpy.context.view_layer.update()
    body_after = _world_vertices(body)
    eye_after = eye.matrix_world.translation.copy()

    body_motion = _max_displacement(body_before, body_after)
    eye_motion = (eye_after - eye_before).length
    if body_motion <= 1e-4:
        raise AssertionError("Weighted body did not deform when the head bone was posed.")
    if eye_motion <= 1e-4:
        raise AssertionError("Rigid eye did not follow the posed head bone.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "passed",
        "blender_version": bpy.app.version_string,
        "checks": {
            "weighted_body_has_armature_modifier": True,
            "weighted_body_vertices_have_normalized_weights": True,
            "weighted_body_moves_under_pose": True,
            "rigid_eye_is_bone_parented": True,
            "rigid_eye_has_no_armature_modifier": True,
            "rigid_eye_moves_under_pose": True,
        },
        "measurements": {
            "body_max_vertex_displacement": body_motion,
            "eye_origin_displacement": eye_motion,
            "body_vertex_count": len(body.data.vertices),
            "weighted_vertex_count": part_report[body.name]["weighted_vertices"],
        },
        "mesh_parts": part_report,
        "scope": "synthetic Blender API integration fixture; not evidence of production anatomical skinning quality",
    }
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    report_path = Path(args.report).resolve()
    try:
        run(report_path)
    except Exception as exc:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({
            "status": "failed", "error": str(exc),
            "traceback": traceback.format_exc(),
            "blender_version": bpy.app.version_string,
        }, indent=2) + "\n", encoding="utf-8")
        raise


if __name__ == "__main__":
    main()

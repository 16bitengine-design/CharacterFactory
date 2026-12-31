"""Validate facial rig target bindings and measured Blender geometry response."""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector


def _points(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world.copy()
        return [matrix @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def _displacement(before, after):
    if len(before) != len(after):
        raise ValueError("Evaluated mesh topology changed during facial control test.")
    return max(((a - b).length for a, b in zip(before, after)), default=0.0)


def _control_target(control):
    kind, target = control["target_type"], control["target"]
    if kind == "bone":
        object_name = control.get("object")
        armatures = [bpy.data.objects[object_name]] if isinstance(object_name, str) and object_name in bpy.data.objects else (
            [obj for obj in bpy.data.objects if obj.type == "ARMATURE"])
        if not armatures:
            raise ValueError("No armature found for facial bone control: " + target)
        for armature in armatures:
            if armature.type == "ARMATURE" and target in armature.pose.bones:
                return {"kind": kind, "object": armature, "target": armature.pose.bones[target],
                        "channel": control.get("channel", "rotation_euler"),
                        "axis": int(control.get("axis", 1))}
        raise ValueError("Facial bone target not found: " + target)
    if kind == "shape_key":
        for obj in bpy.data.objects:
            if obj.type == "MESH" and obj.data.shape_keys and target in obj.data.shape_keys.key_blocks:
                return {"kind": kind, "object": obj, "target": obj.data.shape_keys.key_blocks[target]}
        raise ValueError("Facial shape-key target not found: " + target)
    if kind == "custom_property":
        object_name = control.get("object")
        if not isinstance(object_name, str) or object_name not in bpy.data.objects:
            raise ValueError("custom_property controls require an existing 'object' name.")
        obj = bpy.data.objects[object_name]
        if target not in obj:
            raise ValueError("Facial custom property not found: " + object_name + "[" + target + "]")
        if isinstance(obj[target], bool) or not isinstance(obj[target], (int, float)):
            raise ValueError("Facial custom property must be numeric: " + target)
        return {"kind": kind, "object": obj, "target": target}
    raise ValueError("Unsupported facial target type: " + str(kind))


def _set_control(binding, control, value):
    kind = binding["kind"]
    if kind == "bone":
        pose_bone = binding["target"]
        channel, axis = binding["channel"], binding["axis"]
        if channel not in {"location", "rotation_euler", "scale"} or axis not in (0, 1, 2):
            raise ValueError("Bone facial controls require location/rotation_euler/scale and axis 0..2.")
        pose_bone.rotation_mode = "XYZ"
        vector = getattr(pose_bone, channel)
        vector[axis] = float(value) * float(control.get("multiplier", 1.0))
    elif kind == "shape_key":
        binding["target"].value = float(value)
    else:
        binding["object"][binding["target"]] = float(value)
        binding["object"].update_tag()


def _reset_controls(controls, bindings):
    for control in controls:
        _set_control(bindings[control["id"]], control, float(control.get("neutral", 0.0)))
    bpy.context.view_layer.update()


def _mesh_set(meshes):
    return {obj.name: _points(obj) for obj in meshes}


def _measure(before, meshes):
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    bpy.context.view_layer.update()
    after = _mesh_set(meshes)
    rows = {}
    for name, points in before.items():
        rows[name] = _displacement(points, after[name])
    return max(rows.values(), default=0.0), rows


def validate(manifest_path: Path, report_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    from character_factory.facial_rig import validate_facial_rig
    contract = validate_facial_rig(manifest)
    controls = manifest["controls"]
    bindings = {control["id"]: _control_target(control) for control in controls}
    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    if not meshes:
        raise ValueError("Facial runtime validation requires at least one mesh object.")
    original_frame = bpy.context.scene.frame_current
    original_pose = {}
    original_shape = {}
    original_properties = {}
    for cid, binding in bindings.items():
        if binding["kind"] == "bone":
            bone = binding["target"]
            original_pose[cid] = {
                "location": bone.location.copy(), "rotation_mode": bone.rotation_mode,
                "rotation_euler": bone.rotation_euler.copy(), "scale": bone.scale.copy()}
        elif binding["kind"] == "shape_key":
            original_shape[cid] = float(binding["target"].value)
        else:
            original_properties[cid] = binding["object"][binding["target"]]
    controls_report, pose_report, errors = [], [], []
    original_geometry = _mesh_set(meshes)
    try:
        _reset_controls(controls, bindings)
        bpy.context.scene.frame_set(original_frame)
        neutral = _mesh_set(meshes)
        for control in controls:
            cid = control["id"]
            value = float(control["max"])
            if math.isclose(value, float(control.get("neutral", 0.0)), abs_tol=1e-9):
                value = float(control["min"])
            _reset_controls(controls, bindings)
            _set_control(bindings[cid], control, value)
            displacement, per_mesh = _measure(neutral, meshes)
            passed = displacement > float(manifest.get("runtime_tolerance", 1e-5))
            controls_report.append({"control_id": cid, "target_type": control["target_type"],
                                    "target": control["target"], "tested_value": value,
                                    "max_vertex_displacement": displacement,
                                    "mesh_displacements": per_mesh, "geometry_changed": passed})
            if not passed:
                errors.append("control_does_not_deform_geometry:" + cid)
        for group_name in ("expressions", "visemes"):
            group = manifest.get(group_name, [])
            iterable = group.items() if isinstance(group, dict) else (
                (item["id"], item["pose"]) for item in group)
            for pose_id, pose in iterable:
                _reset_controls(controls, bindings)
                for cid, value in pose.items():
                    _set_control(bindings[cid], bindings_control := next(c for c in controls if c["id"] == cid), value)
                displacement, per_mesh = _measure(neutral, meshes)
                neutral_equivalent = all(math.isclose(float(value), float(next(c for c in controls if c["id"] == cid).get("neutral", 0.0)), abs_tol=1e-9) for cid, value in pose.items())
                changed = displacement > float(manifest.get("runtime_tolerance", 1e-5))
                passed = changed or neutral_equivalent
                pose_report.append({"group": group_name, "id": pose_id,
                                    "max_vertex_displacement": displacement,
                                    "mesh_displacements": per_mesh, "geometry_changed": changed,
                                    "neutral_equivalent": neutral_equivalent})
                if not passed:
                    errors.append("pose_does_not_deform_geometry:" + group_name + ":" + str(pose_id))
    finally:
        for cid, state in original_pose.items():
            bone = bindings[cid]["target"]
            bone.location = state["location"]
            bone.rotation_mode = state["rotation_mode"]
            bone.rotation_euler = state["rotation_euler"]
            bone.scale = state["scale"]
        for cid, value in original_shape.items():
            bindings[cid]["target"].value = value
        for cid, value in original_properties.items():
            bindings[cid]["object"][bindings[cid]["target"]] = value
        bpy.context.scene.frame_set(original_frame)
        bpy.context.view_layer.update()
    restored_geometry = _mesh_set(meshes)
    neutral_delta = max((_displacement(original_geometry[name], restored_geometry[name]) for name in original_geometry), default=0.0)
    neutral_restored = neutral_delta <= float(manifest.get("runtime_tolerance", 1e-5))
    if not neutral_restored:
        errors.append("facial_rig_did_not_restore_original_neutral_state")
    report = {
        "schema_version": "1.0", "status": "failed" if errors else "passed",
        "character_id": manifest["character_id"], "anatomy_family": manifest["anatomy"]["family"],
        "blender_version": bpy.app.version_string, "contract": contract,
        "controls": controls_report, "poses": pose_report,
        "neutral_state_restored": neutral_restored, "neutral_restore_max_displacement": neutral_delta,
        "errors": errors,
        "scope": [
            "Checks declared bone, shape-key and numeric custom-property targets exist.",
            "Measures evaluated scene-mesh vertex displacement for each control, expression and viseme.",
            "Restores original facial control values and verifies the original neutral geometry is recovered.",
            "Does not establish perceptual readability, phoneme timing, audio synchronization or artistic quality."
        ]
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) != 4 or argv[0] != "--manifest" or argv[2] != "--report":
        raise ValueError("Expected --manifest PATH --report PATH after --.")
    report_path = Path(argv[3]).resolve()
    try:
        result = validate(Path(argv[1]).resolve(), report_path)
        print(json.dumps(result, indent=2))
        if result["status"] != "passed":
            raise RuntimeError("Facial rig geometry validation failed: " + "; ".join(result["errors"]))
    except Exception as exc:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        if not report_path.exists():
            report_path.write_text(json.dumps({"schema_version": "1.0", "status": "failed",
                "error": str(exc), "traceback": traceback.format_exc()}, indent=2) + "\n", encoding="utf-8")
        raise


if __name__ == "__main__":
    main()

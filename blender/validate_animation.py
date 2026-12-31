"""Inspect Blender action curves and evaluate assigned actions at sampled frames."""
from __future__ import annotations
import json, math, sys, traceback
from pathlib import Path
import bpy


def _all_fcurves(action):
    legacy = getattr(action, "fcurves", None)
    if legacy is not None:
        try:
            curves = list(legacy)
            if curves:
                return curves
        except (TypeError, RuntimeError):
            pass
    result, seen = [], set()
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            for slot in getattr(action, "slots", []):
                try:
                    bag = strip.channelbag(slot)
                except (TypeError, RuntimeError, AttributeError):
                    bag = None
                if bag is None:
                    continue
                for curve in getattr(bag, "fcurves", []):
                    pointer = curve.as_pointer() if hasattr(curve, "as_pointer") else id(curve)
                    if pointer not in seen:
                        seen.add(pointer)
                        result.append(curve)
    return result


def _matrix_delta(left, right):
    return max((abs(float(left[r][c]) - float(right[r][c]))
                for r in range(4) for c in range(4)), default=0.0)


def _evaluated_transforms(owner):
    evaluated = owner.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if owner.type == "ARMATURE":
        return {"bone:" + bone.name: bone.matrix.copy() for bone in evaluated.pose.bones}
    return {"object:" + owner.name: evaluated.matrix_world.copy()}


def _evaluated_mesh_points(mesh_obj, limit=256):
    evaluated = mesh_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        count = len(mesh.vertices)
        if count == 0:
            return []
        step = max(1, int(math.ceil(count / float(limit))))
        matrix = evaluated.matrix_world.copy()
        points = [matrix @ mesh.vertices[index].co
                  for index in range(0, count, step)][:limit]
        if any(not all(math.isfinite(float(component)) for component in point)
               for point in points):
            raise ValueError("Evaluated mesh contains non-finite world-space vertices: " + mesh_obj.name)
        return points
    finally:
        evaluated.to_mesh_clear()


def _loop_metrics(owner, snapshots, mesh_snapshots, tolerance):
    frames = sorted(snapshots)
    if len(frames) < 4:
        return {"status": "not_checked", "reason": "insufficient_endpoint_velocity_samples"}
    first, last = snapshots[frames[0]], snapshots[frames[-1]]
    common = sorted(set(first) & set(last))
    bone_delta = max((_matrix_delta(first[key], last[key]) for key in common), default=0.0)
    velocity_delta = 0.0
    for key in common:
        start_velocity = snapshots[frames[1]][key]
        end_velocity = snapshots[frames[-2]][key]
        start_base, end_base = snapshots[frames[0]][key], snapshots[frames[-1]][key]
        velocity_delta = max(velocity_delta, max(
            (abs((float(start_velocity[r][col]) - float(start_base[r][col])) -
                 (float(last[key][r][col]) - float(end_velocity[r][col])))
             for r in range(4) for col in range(4)), default=0.0))
    mesh_delta, mesh_velocity_delta = 0.0, 0.0
    for by_frame in mesh_snapshots.values():
        if frames[0] in by_frame and frames[-1] in by_frame:
            p0, p1 = by_frame[frames[0]], by_frame[frames[1]]
            pn1, pn = by_frame[frames[-2]], by_frame[frames[-1]]
            if len(p0) != len(pn) or len(p1) != len(pn1):
                raise ValueError("Mesh sample count changed across loop endpoints.")
            mesh_delta = max(mesh_delta, max(((p0[i] - pn[i]).length for i in range(len(p0))), default=0.0))
            mesh_velocity_delta = max(mesh_velocity_delta, max(
                (((p1[i] - p0[i]) - (pn[i] - pn1[i])).length for i in range(len(p0))),
                default=0.0))
    maximum = max(bone_delta, mesh_delta)
    max_velocity_delta = max(velocity_delta, mesh_velocity_delta)
    enabled = bool(owner.get("character_factory_loop_enabled", False))
    velocity_tolerance = float(owner.get("character_factory_loop_velocity_tolerance", 0.02))
    passed = maximum <= tolerance and max_velocity_delta <= velocity_tolerance
    result = {"enabled": enabled, "status": "passed" if passed else "failed",
              "first_frame": frames[0], "last_frame": frames[-1],
              "max_bone_matrix_delta": bone_delta, "max_mesh_vertex_displacement": mesh_delta,
              "max_endpoint_velocity_delta": max_velocity_delta,
              "position_tolerance": tolerance, "velocity_tolerance": velocity_tolerance}
    if not enabled:
        result["status"] = "not_required"
        result["reason"] = "loop_not_declared"
    return result


def _contact_metrics(owner, start, end, tolerance):
    raw = owner.get("character_factory_contact_bones", "[]")
    try:
        bone_names = json.loads(raw) if isinstance(raw, str) else list(raw)
    except (TypeError, ValueError):
        raise ValueError("character_factory_contact_bones must be a JSON array of bone names.")
    if not bone_names:
        return {"status": "not_configured", "bones": []}
    if owner.type != "ARMATURE":
        raise ValueError("Contact bones are only valid on armature animation owners.")
    missing = [name for name in bone_names if name not in owner.pose.bones]
    if missing:
        raise ValueError("Configured contact bones do not exist: " + ", ".join(missing))
    floor_z = float(owner.get("character_factory_ground_z", 0.0))
    height_tolerance = float(owner.get("character_factory_contact_height_tolerance", 0.08))
    slip_tolerance = float(owner.get("character_factory_contact_slip_tolerance", 0.02))
    frame_count = max(1, int(math.ceil(end - start)))
    step = max(1, int(math.ceil(frame_count / 240.0)))
    frames = list(range(int(math.floor(start)), int(math.ceil(end)) + 1, step))
    if frames[-1] != int(math.ceil(end)):
        frames.append(int(math.ceil(end)))
    positions = {name: [] for name in bone_names}
    scene = bpy.context.scene
    for frame in frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        evaluated = owner.evaluated_get(bpy.context.evaluated_depsgraph_get())
        world = evaluated.matrix_world
        for name in bone_names:
            point = world @ evaluated.pose.bones[name].head
            if not all(math.isfinite(float(value)) for value in point):
                raise ValueError("Non-finite contact-bone position: " + name)
            positions[name].append((frame, point.copy()))
    results, errors = [], []
    for name, samples in positions.items():
        contacts = [(frame, point) for frame, point in samples
                    if abs(float(point.z) - floor_z) <= height_tolerance]
        slips = []
        for (frame_a, point_a), (frame_b, point_b) in zip(contacts, contacts[1:]):
            planar = math.sqrt((float(point_b.x - point_a.x)) ** 2 +
                               (float(point_b.y - point_a.y)) ** 2)
            if frame_b - frame_a <= step * 1.01 and planar > slip_tolerance:
                slips.append({"from_frame": frame_a, "to_frame": frame_b,
                              "planar_displacement": planar})
        if slips:
            errors.append("foot_contact_sliding:" + name)
        results.append({"bone": name, "contact_sample_count": len(contacts),
                        "sample_count": len(samples), "max_contact_slip": max(
                            (item["planar_displacement"] for item in slips), default=0.0),
                        "sliding_segments": slips})
    return {"status": "failed" if errors else "passed", "bones": results,
            "ground_z": floor_z, "height_tolerance": height_tolerance,
            "slip_tolerance": slip_tolerance, "sample_step_frames": step, "errors": errors}


def _evaluate_action(action, start, end, tolerance=1e-5):
    owners = [obj for obj in bpy.data.objects
              if obj.animation_data is not None and obj.animation_data.action == action]
    if not owners:
        return {"status": "not_evaluated_no_active_owner", "owner_count": 0,
                "sample_frames": [], "max_transform_delta": None, "moving_channels": [],
                "warnings": ["Action is unassigned; only curve structure was inspected."]}
    original_frame = bpy.context.scene.frame_current
    first_frame, last_frame = int(math.floor(start)), int(math.ceil(end))
    samples = sorted(set([first_frame, min(first_frame + 1, last_frame),
                          int(round((start + end) / 2.0)), max(first_frame, last_frame - 1),
                          last_frame]))
    owner_rows = []
    try:
        for owner in owners:
            snapshots, mesh_snapshots = {}, {}
            related_meshes = []
            if owner.type == "ARMATURE":
                related_meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"
                                  and any(mod.type == "ARMATURE" and mod.object == owner
                                          for mod in obj.modifiers)]
            for frame in samples:
                bpy.context.scene.frame_set(frame)
                bpy.context.view_layer.update()
                snapshots[frame] = _evaluated_transforms(owner)
                for mesh_obj in related_meshes:
                    mesh_snapshots.setdefault(mesh_obj.name, {})[frame] = _evaluated_mesh_points(mesh_obj)
            keys = set().union(*(snapshot.keys() for snapshot in snapshots.values()))
            deltas = {}
            for key in keys:
                matrices = [snapshot[key] for snapshot in snapshots.values() if key in snapshot]
                deltas[key] = max((_matrix_delta(a, b) for i, a in enumerate(matrices)
                                   for b in matrices[i + 1:]), default=0.0)
                if any(not math.isfinite(float(matrices[-1][r][c]))
                       for r in range(4) for c in range(4)):
                    raise ValueError("Non-finite evaluated transform: " + key)
            mesh_rows = []
            for mesh_name, by_frame in mesh_snapshots.items():
                point_sets = list(by_frame.values())
                sample_counts = sorted({len(points) for points in point_sets})
                if len(sample_counts) > 1:
                    raise ValueError("Evaluated mesh topology/sample count changed during action: " + mesh_name)
                point_count = sample_counts[0] if sample_counts else 0
                max_vertex_delta = 0.0
                for i, left in enumerate(point_sets):
                    for right in point_sets[i + 1:]:
                        max_vertex_delta = max(max_vertex_delta,
                            max(((left[index] - right[index]).length for index in range(point_count)),
                                default=0.0))
                mesh_rows.append({"mesh": mesh_name, "sampled_vertex_count": point_count,
                                  "max_vertex_displacement": max_vertex_delta,
                                  "deformed": max_vertex_delta > tolerance})
            loop_result = _loop_metrics(owner, snapshots, mesh_snapshots, tolerance)
            contact_result = _contact_metrics(owner, start, end, tolerance)
            owner_rows.append({"object": owner.name, "object_type": owner.type,
                               "max_transform_delta": max(deltas.values(), default=0.0),
                               "moving_channels": [k for k, v in deltas.items() if v > tolerance],
                               "transform_deltas": deltas, "deforming_meshes": mesh_rows,
                               "loop_continuity": loop_result, "foot_contact": contact_result})
    finally:
        bpy.context.scene.frame_set(original_frame)
        bpy.context.view_layer.update()
    maximum = max((row["max_transform_delta"] for row in owner_rows), default=0.0)
    moving = sorted({key for row in owner_rows for key in row["moving_channels"]})
    mesh_rows = [mesh for row in owner_rows for mesh in row.get("deforming_meshes", [])]
    max_mesh_displacement = max((mesh["max_vertex_displacement"] for mesh in mesh_rows), default=0.0)
    transform_curves = any(curve.data_path.endswith(
        ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale"))
        for curve in _all_fcurves(action))
    errors = []
    if transform_curves and maximum <= tolerance:
        errors.append("assigned_transform_action_produces_no_sampled_transform_change")
    for row in owner_rows:
        loop_result = row["loop_continuity"]
        if loop_result.get("enabled") and loop_result.get("status") == "failed":
            errors.append("declared_loop_has_discontinuous_endpoints:" + row["object"])
        contact_result = row["foot_contact"]
        errors.extend(contact_result.get("errors", []))
    return {"status": "failed" if errors else "passed", "owner_count": len(owners),
            "sample_frames": samples, "max_transform_delta": maximum,
            "moving_channels": moving, "owners": owner_rows, "errors": errors,
            "deforming_meshes": mesh_rows, "max_mesh_vertex_displacement": max_mesh_displacement,
            "tolerance": tolerance}


def inspect_actions():
    actions, failures = [], []
    for action in bpy.data.actions:
        curves, key_count, invalid_values, curve_rows = _all_fcurves(action), 0, 0, []
        for curve in curves:
            points = list(curve.keyframe_points)
            key_count += len(points)
            frames, values = [], []
            for point in points:
                frame, value = float(point.co.x), float(point.co.y)
                frames.append(frame); values.append(value)
                if not math.isfinite(frame) or not math.isfinite(value):
                    invalid_values += 1
            curve_rows.append({"data_path": curve.data_path, "array_index": curve.array_index,
                "keyframe_count": len(points), "frame_min": min(frames) if frames else None,
                "frame_max": max(frames) if frames else None, "value_min": min(values) if values else None,
                "value_max": max(values) if values else None, "has_modifiers": len(curve.modifiers) > 0})
        frame_range = list(action.frame_range)
        errors = []
        if not curves: errors.append("action_has_no_fcurves")
        if key_count < 2: errors.append("action_has_fewer_than_two_keyframes")
        if invalid_values: errors.append("action_has_non_finite_keyframe_values")
        if not all(math.isfinite(float(v)) for v in frame_range):
            errors.append("action_has_non_finite_frame_range")
        evaluation = _evaluate_action(action, float(frame_range[0]), float(frame_range[1]))
        errors.extend(evaluation.get("errors", []))
        row = {"name": action.name, "frame_start": float(frame_range[0]), "frame_end": float(frame_range[1]),
               "fcurve_count": len(curves), "keyframe_count": key_count,
               "invalid_keyframe_value_count": invalid_values, "curves": curve_rows,
               "evaluation": evaluation, "status": "passed" if not errors else "failed", "errors": errors}
        actions.append(row)
        if errors: failures.append({"action": action.name, "errors": errors})
    if not actions: failures.append({"action": None, "errors": ["blend_file_has_no_actions"]})
    return {"schema_version": "1.0", "status": "passed" if not failures else "failed",
            "blender_version": bpy.app.version_string, "blend_file": bpy.data.filepath,
            "action_count": len(actions), "actions": actions, "failures": failures,
            "scope": ["Inspects action F-curves and keyframe numeric validity.",
                "Evaluates assigned actions at start, midpoint and end frames.",
                "Detects transform channels producing no sampled object or bone transform change.",
                "Checks declared loop endpoint position and velocity continuity plus configured contact-bone sliding; this does not prove full-cycle quality or planted-foot semantics.",
                "Unassigned action-library clips are structurally inspected only.",
                "Does not evaluate NLA tracks as rendered performances."]}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    report_path = None
    for index, arg in enumerate(argv):
        if arg == "--report" and index + 1 < len(argv): report_path = Path(argv[index + 1])
    if report_path is None: raise ValueError("Expected --report PATH after --.")
    try:
        report = inspect_actions()
    except Exception as exc:
        report = {"schema_version": "1.0", "status": "failed", "blender_version": bpy.app.version_string,
                  "error": str(exc), "traceback": traceback.format_exc()}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["status"] != "passed": raise RuntimeError("One or more Blender actions failed runtime inspection.")


if __name__ == "__main__":
    main()

"""Inspect real Blender action curves in a saved .blend file (headless)."""
from __future__ import annotations

import json
import math
import sys
import traceback
from pathlib import Path

import bpy


def _all_fcurves(action):
    # Blender 4.4+ layered actions store curves in channel bags; legacy actions
    # expose action.fcurves. Support both without silently skipping empty actions.
    legacy = getattr(action, "fcurves", None)
    if legacy is not None:
        try:
            curves = list(legacy)
            if curves:
                return curves
        except (TypeError, RuntimeError):
            pass
    result = []
    seen = set()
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


def inspect_actions():
    actions = []
    failures = []
    for action in bpy.data.actions:
        curves = _all_fcurves(action)
        key_count = 0
        invalid_values = 0
        curve_rows = []
        for curve in curves:
            points = list(curve.keyframe_points)
            key_count += len(points)
            values = []
            frames = []
            for point in points:
                frame, value = float(point.co.x), float(point.co.y)
                frames.append(frame)
                values.append(value)
                if not math.isfinite(frame) or not math.isfinite(value):
                    invalid_values += 1
            curve_rows.append({
                "data_path": curve.data_path,
                "array_index": curve.array_index,
                "keyframe_count": len(points),
                "frame_min": min(frames) if frames else None,
                "frame_max": max(frames) if frames else None,
                "value_min": min(values) if values else None,
                "value_max": max(values) if values else None,
                "has_modifiers": len(curve.modifiers) > 0,
            })
        frame_range = list(action.frame_range)
        errors = []
        if not curves:
            errors.append("action_has_no_fcurves")
        if key_count < 2:
            errors.append("action_has_fewer_than_two_keyframes")
        if invalid_values:
            errors.append("action_has_non_finite_keyframe_values")
        if not all(math.isfinite(float(v)) for v in frame_range):
            errors.append("action_has_non_finite_frame_range")
        row = {
            "name": action.name,
            "frame_start": float(frame_range[0]),
            "frame_end": float(frame_range[1]),
            "fcurve_count": len(curves),
            "keyframe_count": key_count,
            "invalid_keyframe_value_count": invalid_values,
            "curves": curve_rows,
            "status": "passed" if not errors else "failed",
            "errors": errors,
        }
        actions.append(row)
        if errors:
            failures.append({"action": action.name, "errors": errors})
    if not actions:
        failures.append({"action": None, "errors": ["blend_file_has_no_actions"]})
    return {
        "schema_version": "1.0",
        "status": "passed" if not failures else "failed",
        "blender_version": bpy.app.version_string,
        "blend_file": bpy.data.filepath,
        "action_count": len(actions),
        "actions": actions,
        "failures": failures,
        "scope": [
            "Inspects action F-curves and keyframe numeric validity.",
            "Does not prove good acting, anatomy, contact, loop continuity, or visual deformation.",
            "Does not evaluate NLA tracks or constraints as rendered performances.",
        ],
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    report_path = None
    for index, arg in enumerate(argv):
        if arg == "--report" and index + 1 < len(argv):
            report_path = Path(argv[index + 1])
    if report_path is None:
        raise ValueError("Expected --report PATH after --.")
    try:
        report = inspect_actions()
    except Exception as exc:
        report = {
            "schema_version": "1.0", "status": "failed",
            "blender_version": bpy.app.version_string,
            "error": str(exc), "traceback": traceback.format_exc(),
        }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["status"] != "passed":
        raise RuntimeError("One or more Blender actions failed runtime inspection.")


if __name__ == "__main__":
    main()

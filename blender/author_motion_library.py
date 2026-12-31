"""Create explicitly authored anatomy-specific motion actions in Blender."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy


def args():
    values = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    return parser.parse_args(values)


def action_curves(action):
    curves = getattr(action, "fcurves", None)
    if curves is not None and len(curves):
        return list(curves)
    result = []
    slots = list(getattr(action, "slots", []))
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            for slot in slots:
                try:
                    channelbag = strip.channelbag(slot)
                except (AttributeError, TypeError, RuntimeError):
                    channelbag = None
                if channelbag is not None:
                    result.extend(list(channelbag.fcurves))
    return result


def author_motion(manifest, output_path, report_path):
    if manifest.get("schema_version") != "1.0" or not isinstance(manifest.get("clips"), list):
        raise ValueError("Invalid motion authoring manifest.")
    character_id = manifest.get("character_id")
    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if len(armatures) != 1:
        raise ValueError("Motion authoring requires exactly one target armature in the Blender project.")
    rig = armatures[0]
    if rig.get("character_factory_character_id") not in (None, "", character_id):
        raise ValueError("Target armature character ID conflicts with the motion manifest.")
    if rig.get("character_factory_anatomy_type") not in (None, "", manifest.get("anatomy_type")):
        raise ValueError("Target armature anatomy family conflicts with the motion manifest.")
    existing = {action.name for action in bpy.data.actions}
    actions = []
    for clip in manifest["clips"]:
        name = clip["action_name"]
        if name in existing:
            raise ValueError("Refusing to overwrite existing Blender action: " + name)
        for frame in clip["frames"]:
            for bone_name, channels in frame["bones"].items():
                if bone_name not in rig.pose.bones:
                    raise ValueError("Motion clip references missing pose bone: " + bone_name)
                if not isinstance(channels, dict):
                    raise ValueError("Bone channels must be objects.")
                for channel, vector in channels.items():
                    if channel not in {"location", "rotation_euler", "scale"} or len(vector) != 3:
                        raise ValueError("Unsupported bone transform channel: " + str(channel))
                    if not all(math.isfinite(float(value)) for value in vector):
                        raise ValueError("Non-finite bone transform.")
        action = bpy.data.actions.new(name=name)
        rig.animation_data_create()
        rig.animation_data.action = action
        for frame in clip["frames"]:
            frame_number = float(frame["frame"])
            for bone_name, channels in frame["bones"].items():
                bone = rig.pose.bones[bone_name]
                bone.rotation_mode = "XYZ"
                for channel, vector in channels.items():
                    setattr(bone, channel, tuple(float(value) for value in vector))
                    bone.keyframe_insert(data_path=channel, frame=frame_number, group=bone_name)
        curves = action_curves(action)
        if not curves:
            raise ValueError("Blender did not create animation curves for action: " + name)
        action["character_factory_clip_id"] = clip["id"]
        action["character_factory_category"] = clip["category"]
        action["character_factory_anatomy_type"] = manifest["anatomy_type"]
        actions.append({"id": clip["id"], "action_name": action.name,
                        "category": clip["category"], "frame_start": float(clip["frames"][0]["frame"]),
                        "frame_end": float(clip["frames"][-1]["frame"]),
                        "fcurve_count": len(curves),
                        "keyframe_count": sum(len(curve.keyframe_points) for curve in curves),
                        "loop": bool(clip.get("loop", False))})
        existing.add(name)
    output_path = Path(output_path)
    report_path = Path(report_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    report = {"schema_version": "1.0", "status": "passed",
              "character_id": character_id, "anatomy_type": manifest["anatomy_type"],
              "created_action_count": len(actions), "actions": actions,
              "blend_file": str(output_path.resolve()),
              "limitations": ["Explicit keyframes are authored as supplied; no automatic motion synthesis.",
                              "Blender F-curve presence does not prove perceptual animation quality."]}
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    options = args()
    manifest = json.loads(Path(options.manifest).read_text(encoding="utf-8"))
    report = author_motion(manifest, options.output, options.report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

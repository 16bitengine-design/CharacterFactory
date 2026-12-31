"""Apply a compiled viseme timeline as native Blender actions."""
from __future__ import annotations

import json
import math
import hashlib
import wave
import sys
import traceback
from pathlib import Path

import bpy


def _load_facial_helpers():
    import importlib.util
    path = Path(__file__).with_name("validate_facial_rig.py")
    spec = importlib.util.spec_from_file_location("character_factory_facial_helpers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_animation_helpers():
    import importlib.util
    path = Path(__file__).with_name("validate_animation.py")
    spec = importlib.util.spec_from_file_location("character_factory_animation_helpers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _owner_for(binding):
    if binding["kind"] == "bone":
        return binding["object"]
    if binding["kind"] == "shape_key":
        return binding["object"].data.shape_keys
    return binding["object"]


def _insert_key(binding, control, frame):
    kind = binding["kind"]
    if kind == "bone":
        binding["target"].keyframe_insert(
            data_path=binding["channel"], index=binding["axis"],
            frame=frame, group=control.get("feature_id", control["id"]))
    elif kind == "shape_key":
        key_data = binding["object"].data.shape_keys
        key_name = binding["target"].name.replace("\\", "\\\\").replace('"', '\\"')
        key_data.keyframe_insert(
            data_path='key_blocks["' + key_name + '"].value',
            frame=frame, group=control.get("feature_id", control["id"]))
    else:
        prop = json.dumps(binding["target"])
        binding["object"].keyframe_insert(
            data_path="[" + prop + "]", frame=frame,
            group=control.get("feature_id", control["id"]))


def _attach_audio(scene, timeline_path: Path, audio_metadata: dict, fps: float) -> dict:
    audio_path = audio_metadata.get("path")
    if audio_path is None:
        return {"attached": False, "status": "not_provided"}
    if not isinstance(audio_path, str) or not audio_path.strip():
        raise ValueError("timeline.audio.path must be a non-empty path when provided.")
    path = Path(audio_path).expanduser()
    if not path.is_absolute():
        path = timeline_path.resolve().parent / path
    path = path.resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError("Dialogue audio referenced by timeline is missing or empty: " + str(path))
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    actual_sha256 = digest.hexdigest()
    expected_sha256 = audio_metadata.get("sha256")
    if expected_sha256 is not None and expected_sha256 != actual_sha256:
        raise ValueError("Dialogue audio SHA-256 does not match the file used for phoneme alignment.")
    expected_seconds = float(audio_metadata.get("duration_seconds", 0.0))
    if not math.isfinite(expected_seconds) or expected_seconds <= 0:
        raise ValueError("timeline.audio.duration_seconds must be a finite positive number.")
    source_duration = None
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as source:
                source_duration = source.getnframes() / float(source.getframerate())
        except (wave.Error, OSError, ZeroDivisionError) as exc:
            raise ValueError("Cannot verify dialogue WAV duration: " + str(exc)) from exc
        if abs(source_duration - expected_seconds) > max(0.05, 1.0 / fps):
            raise ValueError(
                f"Dialogue WAV duration ({source_duration:.4f}s) does not match alignment metadata ({expected_seconds:.4f}s)."
            )
    editor = scene.sequence_editor_create()
    strips = getattr(editor, "strips", None)
    if strips is None:
        strips = getattr(editor, "sequences", None)
    if strips is None or not callable(getattr(strips, "new_sound", None)):
        raise RuntimeError("This Blender version does not expose a supported VSE sound-strip API.")
    strip = strips.new_sound(name="CF_DIALOGUE", filepath=str(path), channel=1, frame_start=1)
    expected_frames = max(1, int(round(expected_seconds * fps)))
    source_frames = int(strip.frame_final_duration)
    if source_frames + 2 < expected_frames:
        raise ValueError(
            f"Blender dialogue strip is shorter than alignment duration: expected {expected_frames}, got {source_frames} frames."
        )
    # Blender's sound-strip source duration can use a different internal timebase.
    # Trim the visible strip to the independently verified audio/alignment duration.
    if abs(source_frames - expected_frames) > 2:
        strip.frame_final_end = int(strip.frame_final_start) + expected_frames
    actual_frames = int(strip.frame_final_duration)
    if abs(actual_frames - expected_frames) > 2:
        raise ValueError(
            f"Could not align Blender dialogue strip duration: expected {expected_frames}, got {actual_frames} frames."
        )
    return {"attached": True, "status": "attached", "path": str(path),
            "strip_name": strip.name, "channel": 1, "frame_start": 1,
            "duration_frames": actual_frames, "expected_duration_frames": expected_frames,
            "source_duration_frames": source_frames,
            "trimmed_to_alignment_duration": source_frames != actual_frames,
            "source_duration_seconds": source_duration,
            "sha256": actual_sha256}


def apply_timeline(timeline_path: Path, manifest_path: Path,
                   output_blend: Path | None = None,
                   replace_active_action: bool = False) -> dict:
    timeline = json.loads(Path(timeline_path).read_text(encoding="utf-8"))
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if not isinstance(timeline, dict) or timeline.get("schema_version") != "1.0":
        raise ValueError("Lip-sync timeline must use schema_version 1.0.")
    from character_factory.facial_rig import validate_facial_rig
    validate_facial_rig(manifest, timeline.get("character_id"))
    fps = timeline.get("fps")
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("Lip-sync timeline fps must be a finite positive number.")
    if timeline.get("anatomy_family") != manifest["anatomy"]["family"]:
        raise ValueError("Timeline anatomy family does not match the facial rig.")
    audio_metadata = timeline.get("audio", {})
    if not isinstance(audio_metadata, dict):
        raise ValueError("timeline.audio must be an object.")
    controls = manifest["controls"]
    control_ids = {item["id"] for item in controls}
    timeline_controls = timeline.get("controls")
    if not isinstance(timeline_controls, list) or any(not isinstance(item, str) for item in timeline_controls):
        raise ValueError("Timeline controls must be an array of control IDs.")
    if sorted(control_ids) != sorted(timeline_controls):
        raise ValueError("Timeline control IDs do not match the facial rig.")
    keyframes = timeline.get("keyframes")
    if not isinstance(keyframes, list) or len(keyframes) < 2:
        raise ValueError("Timeline must contain at least two keyframes.")
    previous_frame = 0
    for index, item in enumerate(keyframes):
        if not isinstance(item, dict):
            raise ValueError("Timeline keyframe entries must be objects.")
        frame, pose = item.get("frame"), item.get("pose")
        if isinstance(frame, bool) or not isinstance(frame, int) or frame <= previous_frame:
            raise ValueError("Timeline frames must be positive, unique and strictly increasing.")
        if not isinstance(pose, dict) or set(pose) != control_ids:
            raise ValueError("Every timeline keyframe must define exactly all facial controls.")
        for control in controls:
            value = pose[control["id"]]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Timeline control values must be finite numbers.")
            if not control["min"] <= value <= control["max"]:
                raise ValueError("Timeline control value is outside its declared range.")
        previous_frame = frame

    helpers = _load_facial_helpers()
    animation_helpers = _load_animation_helpers()
    bindings = {control["id"]: helpers._control_target(control) for control in controls}
    owners = {}
    for control in controls:
        owner = _owner_for(bindings[control["id"]])
        owners[id(owner)] = owner
    for owner in owners.values():
        animation = getattr(owner, "animation_data", None)
        if animation is not None and animation.action is not None and not replace_active_action:
            raise ValueError("Refusing to replace an existing active action on " + owner.name + ".")
    scene = bpy.context.scene
    original_fps, original_fps_base = scene.render.fps, scene.render.fps_base
    scene.render.fps = max(1, int(round(float(timeline["fps"]))))
    scene.render.fps_base = scene.render.fps / float(timeline["fps"])
    scene.frame_start = min(item["frame"] for item in keyframes)
    scene.frame_end = max(item["frame"] for item in keyframes)
    try:
        audio_report = _attach_audio(scene, Path(timeline_path), audio_metadata, float(timeline["fps"]))
    except Exception:
        scene.render.fps, scene.render.fps_base = original_fps, original_fps_base
        raise
    if audio_report.get("attached"):
        scene.frame_end = max(scene.frame_end, int(round(float(audio_metadata["duration_seconds"]) * float(timeline["fps"]))) + 1)
    actions = {}
    for owner in owners.values():
        owner.animation_data_create()
        action = bpy.data.actions.new("CF_LIPSYNC_" + timeline["character_id"] + "_" + owner.name)
        owner.animation_data.action = action
        actions[id(owner)] = action
    try:
        for item in keyframes:
            frame, pose = item["frame"], item["pose"]
            for control in controls:
                binding = bindings[control["id"]]
                helpers._set_control(binding, control, float(pose[control["id"]]))
                _insert_key(binding, control, frame)
        # Linear curves preserve the supplied phoneme boundary timing; visual coarticulation
        # is a later, separately authored/validated performance stage.
        for action in actions.values():
            for curve in animation_helpers._all_fcurves(action):
                for point in curve.keyframe_points:
                    point.interpolation = "LINEAR"
        scene.frame_set(keyframes[0]["frame"])
        if output_blend is not None:
            target = Path(output_blend)
            target.parent.mkdir(parents=True, exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=str(target.resolve()))
    finally:
        # Keep the newly-created lip-sync actions active; restore only scene FPS if
        # the caller requested an in-memory operation without a saved deliverable.
        if output_blend is None:
            scene.render.fps, scene.render.fps_base = original_fps, original_fps_base
    action_rows = []
    for owner in owners.values():
        action = actions[id(owner)]
        curves = animation_helpers._all_fcurves(action)
        action_rows.append({"owner": owner.name, "action": action.name,
                            "fcurve_count": len(curves),
                            "keyframe_count": sum(len(curve.keyframe_points) for curve in curves)})
    return {"schema_version": "1.0", "status": "passed",
            "character_id": timeline["character_id"], "fps": timeline["fps"],
            "frame_start": scene.frame_start, "frame_end": scene.frame_end,
            "actions": action_rows, "audio": audio_report,
            "output_blend": str(Path(output_blend).resolve()) if output_blend else None,
            "limitations": ["Actions are created from supplied phoneme cues; no audio is embedded or played.",
                            "Linear interpolation is used; coarticulation and perceptual lip-sync QA remain separate."]}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) not in (8, 9) or argv[0] != "--timeline" or argv[2] != "--manifest" or argv[4] != "--output" or argv[6] != "--report":
        raise ValueError("Expected --timeline PATH --manifest PATH --output BLEND --report JSON [--replace-active-action].")
    replace = len(argv) == 9 and argv[8] == "--replace-active-action"
    report = apply_timeline(Path(argv[1]), Path(argv[3]), Path(argv[5]), replace)
    report_path = Path(argv[7]).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

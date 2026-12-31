"""Validate phoneme alignments and compile anatomy-specific viseme timelines."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from character_factory.facial_rig import validate_facial_rig


class LipSyncError(ValueError):
    """Phoneme alignment or viseme timeline is invalid."""


def validate_alignment(data: Any, character_id: str | None = None) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") != "1.0":
        raise LipSyncError("Alignment must be a schema_version 1.0 JSON object.")
    identity = data.get("character_id")
    if not isinstance(identity, str) or not identity.strip():
        raise LipSyncError("Alignment character_id must be a non-empty string.")
    if character_id is not None and identity != character_id:
        raise LipSyncError("Alignment character_id does not match the facial rig.")
    audio = data.get("audio")
    if not isinstance(audio, dict):
        raise LipSyncError("audio metadata must be an object.")
    duration = audio.get("duration_seconds")
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        raise LipSyncError("audio.duration_seconds must be a finite positive number.")
    audio_path = audio.get("path")
    if audio_path is not None and (not isinstance(audio_path, str) or not audio_path.strip()):
        raise LipSyncError("audio.path must be a non-empty string when provided.")
    audio_sha = audio.get("sha256")
    if audio_sha is not None and (not isinstance(audio_sha, str) or len(audio_sha) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in audio_sha)):
        raise LipSyncError("audio.sha256 must be a 64-character hexadecimal digest.")
    audio_size = audio.get("size_bytes")
    if audio_size is not None and (isinstance(audio_size, bool) or not isinstance(audio_size, int) or audio_size <= 0):
        raise LipSyncError("audio.size_bytes must be a positive integer when provided.")
    phonemes = data.get("phonemes")
    if not isinstance(phonemes, list) or not phonemes:
        raise LipSyncError("phonemes must be a non-empty array.")
    previous_start = -1.0
    previous_end = 0.0
    for index, cue in enumerate(phonemes):
        if not isinstance(cue, dict):
            raise LipSyncError(f"phonemes[{index}] must be an object.")
        symbol = cue.get("symbol")
        start, end = cue.get("start_seconds"), cue.get("end_seconds")
        confidence = cue.get("confidence")
        if not isinstance(symbol, str) or not symbol.strip():
            raise LipSyncError(f"phonemes[{index}].symbol must be non-empty.")
        for label, value in (("start_seconds", start), ("end_seconds", end)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise LipSyncError(f"phonemes[{index}].{label} must be finite.")
        if confidence is not None and (isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence)):
            raise LipSyncError(f"phonemes[{index}].confidence must be finite when provided.")
        if start < 0 or end <= start or end > duration + 1e-6:
            raise LipSyncError(f"phonemes[{index}] has an invalid time range.")
        if start < previous_start or start < previous_end - 1e-6:
            raise LipSyncError("Phoneme cues must be time-ordered and non-overlapping.")
        if confidence is not None and not 0 <= confidence <= 1:
            raise LipSyncError(f"phonemes[{index}].confidence must be between 0 and 1.")
        previous_start, previous_end = float(start), float(end)
    provider = data.get("provider", {})
    if not isinstance(provider, dict):
        raise LipSyncError("provider metadata must be an object.")
    return {"character_id": identity, "audio_duration_seconds": float(duration),
            "phoneme_count": len(phonemes), "provider": provider,
            "confidence_min": min((float(cue["confidence"]) for cue in phonemes if cue.get("confidence") is not None), default=None)}


def compile_lipsync_timeline(alignment: Any, facial_rig: Any, fps: float = 24.0,
                             blend_frames: int = 2) -> dict[str, Any]:
    alignment_report = validate_alignment(alignment)
    rig_report = validate_facial_rig(facial_rig, alignment_report["character_id"])
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
        raise LipSyncError("fps must be a finite positive number.")
    if isinstance(blend_frames, bool) or not isinstance(blend_frames, int) or blend_frames < 0:
        raise LipSyncError("blend_frames must be a non-negative integer.")
    phoneme_map = facial_rig.get("phoneme_map")
    if not isinstance(phoneme_map, dict) or not phoneme_map:
        raise LipSyncError("Facial rig must define phoneme_map for audio-driven lip-sync.")
    visemes = facial_rig["visemes"]
    controls = facial_rig["controls"]
    neutral = {control["id"]: float(control.get("neutral", 0.0)) for control in controls}
    events: dict[int, dict[str, float]] = {1: dict(neutral)}
    cue_rows = []
    previous_end_frame = 1
    previous_start_frame = 1
    current_pose = dict(neutral)
    for index, cue in enumerate(alignment["phonemes"]):
        symbol = cue["symbol"].upper()
        viseme = phoneme_map.get(symbol)
        if viseme not in visemes:
            raise LipSyncError(f"No valid viseme mapping for phoneme {symbol}.")
        start_frame = max(1, int(round(float(cue["start_seconds"]) * float(fps))) + 1)
        end_frame = max(start_frame + 1, int(round(float(cue["end_seconds"]) * float(fps))) + 1)
        if index and start_frame < previous_end_frame:
            raise LipSyncError("Phoneme cues collapse into overlapping frame ranges at the selected FPS.")
        has_gap = index > 0 and start_frame > previous_end_frame
        if has_gap:
            events[previous_end_frame + 1] = dict(neutral)
            current_pose = dict(neutral)
        pose = dict(neutral)
        pose.update({key: float(value) for key, value in visemes[viseme].items()})
        minimum_transition_frame = previous_end_frame + 1 if has_gap else (previous_start_frame if index else 1)
        transition_start = max(minimum_transition_frame, start_frame - blend_frames)
        if blend_frames > 0 and transition_start < start_frame:
            events[transition_start] = dict(current_pose)
        events[start_frame] = pose
        cue_rows.append({"phoneme": symbol, "viseme": viseme, "start_frame": start_frame,
                         "end_frame": end_frame, "confidence": float(cue["confidence"]) if cue.get("confidence") is not None else None,
                         "pose": pose})
        previous_start_frame = start_frame
        previous_end_frame = end_frame
        current_pose = pose
    final_neutral_frame = previous_end_frame + 1
    fade_start = max(previous_start_frame, final_neutral_frame - blend_frames)
    if blend_frames > 0 and fade_start < final_neutral_frame:
        events[fade_start] = dict(current_pose)
    events[final_neutral_frame] = dict(neutral)
    keyframes = [{"frame": frame, "pose": pose} for frame, pose in sorted(events.items())]
    return {
        "schema_version": "1.0", "character_id": alignment_report["character_id"],
        "fps": float(fps), "blend_frames": blend_frames,
        "audio_duration_seconds": alignment_report["audio_duration_seconds"],
        "audio": dict(alignment.get("audio", {})),
        "anatomy_family": rig_report["anatomy_family"],
        "phoneme_count": alignment_report["phoneme_count"], "cue_count": len(cue_rows),
        "cues": cue_rows, "keyframes": keyframes,
        "controls": sorted(neutral),
        "limitations": [
            "This compiles supplied phoneme timestamps; it does not perform speech recognition or forced alignment.",
            "Timeline values use the supplied anatomy-specific phoneme_map and viseme control poses.",
            "Blend frames provide a simple linear coarticulation transition; they are not a perceptual speech model.",
            "Audio playback, synchronization drift and rendered performance require runtime validation."
        ]
    }

def compile_lipsync_files(alignment_path: str | Path, facial_rig_path: str | Path,
                          output_path: str | Path, fps: float = 24.0, blend_frames: int = 2) -> dict[str, Any]:
    try:
        alignment = json.loads(Path(alignment_path).read_text(encoding="utf-8"))
        facial_rig = json.loads(Path(facial_rig_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LipSyncError(f"Cannot read lip-sync inputs: {exc}") from exc
    validate_alignment(alignment)
    audio_metadata = alignment.get("audio", {})
    if isinstance(audio_metadata, dict) and isinstance(audio_metadata.get("path"), str):
        audio_path = Path(audio_metadata["path"]).expanduser()
        if not audio_path.is_absolute():
            audio_metadata["path"] = str((Path(alignment_path).resolve().parent / audio_path).resolve())
    result = compile_lipsync_timeline(alignment, facial_rig, fps, blend_frames)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result

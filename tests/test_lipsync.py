import copy

import pytest

from character_factory.lipsync import LipSyncError, compile_lipsync_timeline, validate_alignment


def _rig():
    return {
        "schema_version": "1.0", "character_id": "avian-01",
        "anatomy": {"family": "avian"},
        "features": [{"id": "beak", "type": "beak"}],
        "controls": [{"id": "beak-open", "feature_id": "beak", "target_type": "bone",
                      "target": "Beak", "min": 0, "max": 1, "neutral": 0}],
        "expressions": [{"id": "alert", "pose": {"beak-open": 0.4}}],
        "visemes": {"closed": {"beak-open": 0}, "open": {"beak-open": 1},
                    "wide": {"beak-open": 0.7}, "rounded": {"beak-open": 0.3},
                    "teeth": {"beak-open": 0.1}},
        "phoneme_map": {"M": "closed", "B": "closed", "AA": "open", "IY": "wide",
                        "UW": "rounded", "F": "teeth"},
    }


def _alignment():
    return {
        "schema_version": "1.0", "character_id": "avian-01",
        "audio": {"path": "dialogue.wav", "duration_seconds": 1.0},
        "provider": {"name": "example-aligner", "version": "1"},
        "phonemes": [
            {"symbol": "M", "start_seconds": 0.0, "end_seconds": 0.2, "confidence": 0.99},
            {"symbol": "AA", "start_seconds": 0.2, "end_seconds": 0.55, "confidence": 0.95},
            {"symbol": "F", "start_seconds": 0.6, "end_seconds": 0.8, "confidence": 0.9},
        ],
    }


def test_compiles_phoneme_alignment_to_anatomy_specific_viseme_timeline():
    result = compile_lipsync_timeline(_alignment(), _rig(), fps=24)
    assert result["anatomy_family"] == "avian"
    assert [cue["viseme"] for cue in result["cues"]] == ["closed", "open", "teeth"]
    assert result["blend_frames"] == 2
    assert result["keyframes"][0]["frame"] == 1
    assert any(frame["frame"] == result["cues"][1]["start_frame"] - 2 for frame in result["keyframes"])
    assert result["keyframes"][-1]["pose"]["beak-open"] == 0


def test_rejects_missing_phoneme_mapping():
    rig = _rig()
    del rig["phoneme_map"]["AA"]
    with pytest.raises(LipSyncError, match="No valid viseme mapping"):
        compile_lipsync_timeline(_alignment(), rig)


def test_rejects_overlapping_phoneme_timestamps():
    alignment = _alignment()
    alignment["phonemes"][1]["start_seconds"] = 0.1
    with pytest.raises(LipSyncError, match="non-overlapping"):
        validate_alignment(alignment)


def test_rejects_frame_quantization_overlap():
    alignment = _alignment()
    alignment["phonemes"] = [
        {"symbol": "M", "start_seconds": 0.0, "end_seconds": 0.01},
        {"symbol": "AA", "start_seconds": 0.011, "end_seconds": 0.08},
    ]
    with pytest.raises(LipSyncError, match="overlapping frame ranges"):
        compile_lipsync_timeline(alignment, _rig(), fps=24)


def test_rejects_character_mismatch():
    with pytest.raises(LipSyncError, match="does not match"):
        validate_alignment(_alignment(), "different-actor")


def test_rejects_invalid_confidence():
    alignment = _alignment()
    alignment["phonemes"][0]["confidence"] = 1.5
    with pytest.raises(LipSyncError, match="between 0 and 1"):
        validate_alignment(alignment)


def test_rejects_missing_fps():
    with pytest.raises(LipSyncError, match="fps"):
        compile_lipsync_timeline(_alignment(), _rig(), fps=0)

def test_file_compiler_resolves_relative_audio_path(tmp_path):
    import json
    from character_factory.lipsync import compile_lipsync_files
    alignment = _alignment()
    alignment["audio"]["path"] = "voice.wav"
    alignment_path = tmp_path / "alignment.json"
    facial_path = tmp_path / "facial.json"
    output = tmp_path / "build" / "timeline.json"
    alignment_path.write_text(json.dumps(alignment), encoding="utf-8")
    facial_path.write_text(json.dumps(_rig()), encoding="utf-8")
    result = compile_lipsync_files(alignment_path, facial_path, output, 24)
    assert result["audio"]["path"] == str((tmp_path / "voice.wav").resolve())

def test_rejects_negative_blend_frames():
    with pytest.raises(LipSyncError, match="blend_frames"):
        compile_lipsync_timeline(_alignment(), _rig(), fps=24, blend_frames=-1)


def test_zero_blend_frames_disables_coarticulation():
    result = compile_lipsync_timeline(_alignment(), _rig(), fps=24, blend_frames=0)
    assert result["blend_frames"] == 0
    assert not any(frame["frame"] == result["cues"][1]["start_frame"] - 2 for frame in result["keyframes"])

def test_coarticulation_does_not_blend_across_silence_gap():
    alignment = _alignment()
    alignment["phonemes"][1]["end_seconds"] = 0.4
    alignment["phonemes"][2]["start_seconds"] = 0.7
    result = compile_lipsync_timeline(alignment, _rig(), fps=24, blend_frames=20)
    keyframes = {item["frame"]: item["pose"] for item in result["keyframes"]}
    second_start = result["cues"][1]["start_frame"]
    third_start = result["cues"][2]["start_frame"]
    assert keyframes[second_start]["beak-open"] == 1
    assert keyframes[third_start - 6]["beak-open"] == 0
    assert keyframes[third_start]["beak-open"] == 0.1

def test_rejects_invalid_audio_fingerprint():
    alignment = _alignment()
    alignment["audio"]["sha256"] = "not-a-sha256"
    with pytest.raises(LipSyncError, match="64-character hexadecimal"):
        validate_alignment(alignment)


def test_rejects_empty_audio_path():
    alignment = _alignment()
    alignment["audio"]["path"] = " "
    with pytest.raises(LipSyncError, match="audio.path"):
        validate_alignment(alignment)



def test_alignment_without_confidence_preserves_unknown_value():
    alignment = _alignment()
    for cue in alignment["phonemes"]:
        cue.pop("confidence")
    report = validate_alignment(alignment)
    assert report["confidence_min"] is None
    timeline = compile_lipsync_timeline(alignment, _rig())
    assert all(cue["confidence"] is None for cue in timeline["cues"])

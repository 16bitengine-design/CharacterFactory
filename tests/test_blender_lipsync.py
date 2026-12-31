import json

import pytest

from character_factory.blender_lipsync import BlenderLipSyncError, run_lipsync_application


def test_runner_requires_blender(monkeypatch, tmp_path):
    monkeypatch.setattr("character_factory.blender_lipsync.shutil.which", lambda name: None)
    with pytest.raises(FileNotFoundError, match="Blender executable"):
        run_lipsync_application(tmp_path / "a.blend", tmp_path / "t.json",
                                tmp_path / "f.json", tmp_path / "out.blend",
                                tmp_path / "report.json", blender="missing")


def test_runner_requires_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr("character_factory.blender_lipsync.shutil.which", lambda name: "/fake/blender")
    with pytest.raises(FileNotFoundError, match="Blender project"):
        run_lipsync_application(tmp_path / "missing.blend", tmp_path / "t.json",
                                tmp_path / "f.json", tmp_path / "out.blend",
                                tmp_path / "report.json")


def test_runner_requires_output_file(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    timeline = tmp_path / "timeline.json"
    facial = tmp_path / "facial.json"
    for path in (blend, timeline, facial):
        path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_lipsync.shutil.which", lambda name: "/fake/blender")
    monkeypatch.setattr("character_factory.blender_lipsync.subprocess.run",
                        lambda *a, **k: type("P", (), {"returncode": 0})())
    with pytest.raises(BlenderLipSyncError, match="non-empty"):
        run_lipsync_application(blend, timeline, facial, tmp_path / "out.blend", tmp_path / "report.json")


def test_runner_writes_provenance_sidecar(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    timeline = tmp_path / "timeline.json"
    facial = tmp_path / "facial.json"
    out = tmp_path / "out.blend"
    for path in (blend, timeline, facial):
        path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_lipsync.shutil.which", lambda name: "/fake/blender")
    report_path = tmp_path / "report.json"
    def fake_run(command, **kwargs):
        out.write_bytes(b"blend")
        report_path.write_text(json.dumps({"schema_version": "1.0", "status": "passed",
            "actions": [{"owner": "Rig", "action": "CF_LIPSYNC", "fcurve_count": 2, "keyframe_count": 4}]}))
        return type("P", (), {"returncode": 0})()
    monkeypatch.setattr("character_factory.blender_lipsync.subprocess.run", fake_run)
    report = run_lipsync_application(blend, timeline, facial, out, report_path)
    assert report["status"] == "passed"
    assert json.loads((tmp_path / "report.json").read_text())["output_blend"] == str(out.resolve())

def test_runner_rejects_output_overwriting_timeline(tmp_path, monkeypatch):
    blend = tmp_path / "actor.blend"
    timeline = tmp_path / "timeline.json"
    facial = tmp_path / "facial.json"
    for path in (blend, timeline, facial):
        path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("character_factory.blender_lipsync.shutil.which", lambda name: "/fake/blender")
    with pytest.raises(ValueError, match="overwrite any input"):
        run_lipsync_application(blend, timeline, facial, timeline, tmp_path / "report.json")

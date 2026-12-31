import json

import pytest

from character_factory.reference_analysis import ReferenceAnalysisError, build_reference_brief


def _report(workspace, path="inputs/originals/0000/front.png"):
    image = workspace / path
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b"image bytes")
    report = {
        "files": [{
            "kind": "image", "path": path, "source_name": "front.png",
            "format": "png", "sha256": "abc123", "width": 120,
            "height": 80, "aspect_ratio": 1.5,
            "dominant_colors": [{"hex": "#AA3322", "sample_pixels": 10}],
            "analysis_scope": "Technical visual features only."
        }]
    }
    report_path = workspace / "inputs" / "intake-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report), encoding="utf-8")
    return report_path


def test_builds_evidence_preserving_reference_inventory(tmp_path):
    report = _report(tmp_path)
    output = tmp_path / "design" / "reference-brief.json"
    brief = build_reference_brief(report, tmp_path, "char-fox", output, {"front.png": "front"})
    assert brief["reference_count"] == 1
    assert brief["workspace"] == str(tmp_path.resolve())
    assert brief["references"][0]["view_label"] == "front"
    assert brief["references"][0]["technical_features"]["width"] == 120
    assert brief["references"][0]["semantic_observations"] is None
    assert brief["semantic_analysis"]["status"] == "not_configured"
    assert json.loads(output.read_text())["character_id"] == "char-fox"


def test_rejects_image_path_outside_workspace(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"files": [{
        "kind": "image", "path": "../outside.png", "source_name": "x.png"
    }]}))
    with pytest.raises(ReferenceAnalysisError, match="escapes workspace"):
        build_reference_brief(report, tmp_path, "char-x", tmp_path / "out.json")


def test_reports_missing_image_files_without_inventing_views(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"files": [{
        "kind": "image", "path": "inputs/missing.png", "source_name": "missing.png"
    }]}))
    brief = build_reference_brief(report, tmp_path, "char-x", tmp_path / "out.json")
    assert brief["reference_count"] == 0
    assert brief["skipped_images"][0]["reason"] == "image_file_missing"


def test_rejects_empty_character_id(tmp_path):
    report = _report(tmp_path)
    with pytest.raises(ReferenceAnalysisError, match="character_id"):
        build_reference_brief(report, tmp_path, " ", tmp_path / "out.json")

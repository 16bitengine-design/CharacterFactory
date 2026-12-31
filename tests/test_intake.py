import json
import zipfile
from pathlib import Path

import pytest

from character_factory.intake import IntakeError, intake


def test_intakes_mixed_directory_and_extracts_zip(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "brief.md").write_text("# Clockwork fox\nA copper fox.", encoding="utf-8")
    (source / "data.csv").write_text("name,legs\nfox,4\n", encoding="utf-8")
    (source / "mystery.bin").write_bytes(b"\x00\x01opaque")
    with zipfile.ZipFile(source / "references.zip", "w") as zf:
        zf.writestr("front/view.png", b"not-a-real-png-but-preserved")
        zf.writestr("notes.txt", "blue eyes")
    report = intake(source, tmp_path / "workspace")
    assert report["file_count"] == 6
    assert any(x["kind"] == "image" for x in report["files"])
    assert any(x["kind"] == "unknown" for x in report["files"])
    csv_record = next(x for x in report["files"] if x["format"] == "csv")
    assert csv_record["row_count"] == 2
    assert csv_record["column_count"] == 2
    assert (tmp_path / "workspace" / "inputs" / "intake-report.json").is_file()
    assert json.loads((tmp_path / "workspace" / "inputs" / "intake-report.json").read_text())["file_count"] == 6


def test_single_arbitrary_file_is_accepted(tmp_path):
    source = tmp_path / "sample.weird"
    source.write_bytes(b"arbitrary bytes")
    report = intake(source, tmp_path / "work")
    assert report["files"][0]["kind"] == "unknown"
    assert report["files"][0]["parse_status"] == "preserved_for_adapter"


def test_rejects_zip_path_traversal(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escape.txt", "bad")
    with pytest.raises(IntakeError, match="Unsafe archive path"):
        intake(archive, tmp_path / "work")


def test_rejects_missing_source(tmp_path):
    with pytest.raises(IntakeError, match="does not exist"):
        intake(tmp_path / "missing.zip", tmp_path / "work")


def test_docx_text_is_extracted_from_safe_ooxml(tmp_path):
    source = tmp_path / "brief.docx"
    with zipfile.ZipFile(source, "w") as zf:
        zf.writestr("word/document.xml", '<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>Clockwork fox design brief</w:t></w:r></w:p></w:body></w:document>')
    report = intake(source, tmp_path / "work")
    record = report["files"][0]
    assert record["parse_status"] == "content_extracted"
    assert "Clockwork fox design brief" in record["extracted_text"]


def test_oversized_ooxml_part_is_preserved_with_parse_error(tmp_path):
    source = tmp_path / "brief.docx"
    with zipfile.ZipFile(source, "w") as zf:
        zf.writestr("word/document.xml", "<x>" + ("a" * (20 * 1024 * 1024)) + "</x>")
    report = intake(source, tmp_path / "work")
    assert report["files"][0]["parse_status"] == "preserved_parse_error"


def test_wav_metadata_is_extracted_without_optional_dependencies(tmp_path):
    import wave
    source = tmp_path / "voice.wav"
    with wave.open(str(source), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(bytes(2) * 8000)
    record = intake(source, tmp_path / "work")["files"][0]
    assert record["parse_status"] == "metadata_extracted"
    assert record["duration_seconds"] == 1.0
    assert record["sample_rate_hz"] == 8000


def test_nested_zip_is_preserved_but_not_recursively_expanded(tmp_path):
    nested = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested, "w") as zf:
        zf.writestr("inside.txt", "nested content")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as zf:
        zf.write(nested, "nested.zip")
    report = intake(outer, tmp_path / "work")
    nested_records = [r for r in report["files"] if r["source_name"].endswith("nested.zip")]
    assert len(nested_records) == 1
    assert nested_records[0]["parse_status"] == "preserved_for_adapter"
    assert not any(r["source_name"].endswith("inside.txt") for r in report["files"])


def test_rejects_backslash_archive_paths(tmp_path):
    archive = tmp_path / "backslash.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("..\\escape.txt", "bad")
    with pytest.raises(IntakeError, match="Unsafe archive path"):
        intake(archive, tmp_path / "work")


def test_image_reference_features_are_extracted_when_pillow_is_installed(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    source = tmp_path / "character-reference.png"
    image = Image.new("RGBA", (120, 80), (180, 40, 30, 255))
    for x in range(60, 120):
        for y in range(80):
            image.putpixel((x, y), (20, 80, 190, 255))
    image.save(source)
    record = intake(source, tmp_path / "work")["files"][0]
    assert record["parse_status"] == "image_features_extracted"
    assert record["width"] == 120
    assert record["height"] == 80
    assert record["aspect_ratio"] == 1.5
    assert record["frame_count"] == 1
    assert len(record["dominant_colors"]) >= 2
    assert len(record["average_hash_64"]) == 16
    assert "no semantic character" in record["analysis_scope"]

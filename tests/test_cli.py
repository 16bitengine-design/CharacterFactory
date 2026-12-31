from character_factory.cli import validate_character

def valid_manifest():
    return {
        "schema_version": "1.0",
        "character_id": "test-creature",
        "display_name": "Test Creature",
        "anatomy": {"type": "quadruped"},
        "source_design": {"kind": "text"},
        "capabilities": {"body_animation": True, "facial_animation": True, "speech_lipsync": True},
        "assets": {},
        "validation": {},
    }

def test_valid_manifest_passes():
    assert validate_character(valid_manifest()) == []

def test_missing_fields_are_reported():
    assert any("Missing required fields" in e for e in validate_character({"schema_version": "1.0"}))

def test_invalid_capability_type_is_reported():
    manifest = valid_manifest()
    manifest["capabilities"]["speech_lipsync"] = "yes"
    assert "capabilities.speech_lipsync must be true or false." in validate_character(manifest)

def test_non_object_is_rejected():
    assert validate_character([]) == ["Character manifest must be a JSON object."]


def test_analyze_references_cli_writes_brief(tmp_path, capsys):
    import json
    from character_factory.cli import main

    image = tmp_path / "inputs" / "reference.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"reference")
    report = tmp_path / "inputs" / "intake-report.json"
    report.write_text(json.dumps({"files": [{
        "kind": "image", "path": "inputs/reference.png",
        "source_name": "reference.png", "sha256": "abc"
    }]}))
    output = tmp_path / "brief.json"
    code = main([
        "analyze-references", str(report),
        "--workspace", str(tmp_path),
        "--character-id", "creature-001",
        "--output", str(output)
    ])
    assert code == 0
    assert json.loads(output.read_text())["reference_count"] == 1
    assert '"analysis_status": "technical_inventory_only"' in capsys.readouterr().out

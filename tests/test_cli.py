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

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



def test_blender_author_motion_cli_invokes_authoring_runner(tmp_path, monkeypatch, capsys):
    from character_factory import motion_authoring
    from character_factory.cli import main
    source = tmp_path / "actor.blend"
    manifest = tmp_path / "motion.json"
    source.write_bytes(b"blend")
    manifest.write_text("{}", encoding="utf-8")
    output = tmp_path / "motion.blend"
    report = tmp_path / "motion-report.json"
    monkeypatch.setattr(motion_authoring, "run_motion_authoring", lambda *args: {
        "status": "passed", "clip_count": 2, "blend_file": str(output)
    })
    code = main(["blender-author-motion", str(source), str(manifest),
                 "--output", str(output), "--report", str(report)])
    assert code == 0
    assert '"clip_count": 2' in capsys.readouterr().out



def test_generate_motion_cli_writes_anatomy_role_keyframes(tmp_path, capsys):
    import json
    from character_factory.cli import main
    grammar = tmp_path / "grammar.json"
    grammar.write_text(json.dumps({
        "schema_version": "1.0", "character_id": "actor", "anatomy_type": "avian",
        "roles": {"wing": {"bone": "wing.L", "channel": "rotation_euler",
                           "axis": 1, "amplitude": 0.4}},
        "intents": [{"id": "flap", "action_name": "WingFlap", "category": "locomotion",
                     "pattern": "oscillate", "roles": ["wing"], "duration_frames": 24,
                     "samples": 9, "cycles": 1, "loop": True}]
    }), encoding="utf-8")
    output = tmp_path / "generated.json"
    code = main(["generate-motion", str(grammar), "--output", str(output)])
    assert code == 0
    assert json.loads(output.read_text(encoding="utf-8"))["clips"][0]["action_name"] == "WingFlap"
    assert '"clip_count": 1' in capsys.readouterr().out

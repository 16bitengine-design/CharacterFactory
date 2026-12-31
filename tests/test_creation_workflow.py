import json

from character_factory.creation_workflow import run_creation_workflow, WorkflowError


def test_prompt_workflow_writes_integrated_report(tmp_path):
    result = run_creation_workflow(tmp_path / "run", prompt="A six-legged brass fox with glass wings")
    assert result["source_mode"] == "text_prompt"
    assert result["stages"][0]["status"] == "completed"
    assert result["stages"][1]["status"] == "blocked"
    assert result["capability_policy"]["actor_ready"] is False
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["audio_phoneme_alignment"]["status"] == "blocked"
    assert stages["viseme_timeline_compilation"]["status"] == "not_started"
    assert stages["blender_lipsync_action_generation"]["status"] == "not_started"
    assert (tmp_path / "run" / "design-brief.json").is_file()
    assert json.loads((tmp_path / "run" / "creation-workflow.json").read_text())["workflow"] == "character_creation"


def test_file_workflow_preserves_non_image_inputs(tmp_path):
    source = tmp_path / "brief.md"
    source.write_text("# Character\nA mechanical owl.", encoding="utf-8")
    result = run_creation_workflow(tmp_path / "run", input_path=source)
    assert result["source_mode"] == "reference_files"
    assert result["stages"][0]["stage"] == "universal_intake"
    assert result["stages"][0]["status"] == "completed"
    assert any(item["stage"] == "reference_inventory" and item["status"] == "blocked" for item in result["stages"])
    assert (tmp_path / "run" / "inputs" / "intake-report.json").is_file()


def test_requires_exactly_one_source(tmp_path):
    try:
        run_creation_workflow(tmp_path / "run")
    except WorkflowError as exc:
        assert "exactly one source" in str(exc)
    else:
        raise AssertionError("Expected WorkflowError")

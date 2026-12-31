import json
from pathlib import Path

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



def test_prompt_workflow_executes_configured_concept_and_turnaround(tmp_path, monkeypatch):
    from character_factory import comfyui_provider

    workflow = tmp_path / "workflow.json"
    workflow.write_text("{}", encoding="utf-8")
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "comfyui": {
            "workflow": "workflow.json",
            "prompt_node_id": "6",
            "turnaround": {
                "workflow": "workflow.json",
                "prompt_node_id": "6",
                "image_node_id": "LoadImage",
                "views": ["front", "back"]
            }
        }
    }), encoding="utf-8")

    def fake_concept(prompt, workflow_path, output_dir, prompt_node_id, *args):
        output_dir.mkdir(parents=True)
        image = output_dir / "concept.png"
        image.write_bytes(b"fake-image")
        manifest = output_dir / "concept.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"images": [str(image)], "manifest": str(manifest)}

    def fake_turnaround(prompt, reference_image, workflow_path, output_dir, prompt_node_id, image_node_id, *args):
        output_dir.mkdir(parents=True)
        views = []
        for view in ("front", "back"):
            image = output_dir / (view + ".png")
            image.write_bytes(b"fake-image")
            views.append({"view": view, "image": str(image)})
        manifest = output_dir / "turnaround.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"views": views, "manifest": str(manifest)}

    monkeypatch.setattr(comfyui_provider, "generate_concept", fake_concept)
    monkeypatch.setattr(comfyui_provider, "generate_turnaround", fake_turnaround)
    result = run_creation_workflow(
        tmp_path / "run", prompt="A six-legged brass fox", config_path=config
    )
    stage_names = [item["stage"] for item in result["stages"]]
    assert len(stage_names) == len(set(stage_names))
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["concept_art_generation"]["status"] == "completed"
    assert stages["turnaround_generation"]["view_count"] == 2
    assert stages["concept_and_turnaround_approval"]["status"] == "blocked"
    assert result["artifacts"]["concept_image"].endswith("concept.png")
    assert len(result["artifacts"]["turnaround_images"]) == 2
    assert result["capability_policy"]["actor_ready"] is False


def test_creation_config_rejects_missing_workflow(tmp_path):
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "comfyui": {"workflow": "missing.json", "prompt_node_id": "6"}
    }), encoding="utf-8")
    from character_factory.creation_workflow import WorkflowError
    import pytest
    with pytest.raises(WorkflowError, match="does not exist"):
        run_creation_workflow(tmp_path / "run", prompt="A fox", config_path=config)



def test_reference_input_uses_configured_turnaround_from_preserved_original(tmp_path, monkeypatch):
    import base64
    from character_factory import comfyui_provider

    source = tmp_path / "reference.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    workflow = tmp_path / "turnaround.json"
    workflow.write_text("{}", encoding="utf-8")
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "comfyui": {
            "turnaround": {
                "workflow": "turnaround.json",
                "prompt_node_id": "6",
                "image_node_id": "LoadImage",
                "views": ["front", "back"]
            }
        }
    }), encoding="utf-8")

    def fake_turnaround(prompt, reference_image, workflow_path, output_dir, prompt_node_id, image_node_id, *args):
        assert Path(reference_image).is_file()
        assert Path(reference_image).parent.name == "0000"
        output_dir.mkdir(parents=True)
        views = []
        for view in ("front", "back"):
            image = output_dir / (view + ".png")
            image.write_bytes(b"fake-image")
            views.append({"view": view, "image": str(image)})
        manifest = output_dir / "turnaround.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"views": views, "manifest": str(manifest)}

    monkeypatch.setattr(comfyui_provider, "generate_turnaround", fake_turnaround)
    result = run_creation_workflow(
        tmp_path / "run", input_path=source, config_path=config
    )
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["turnaround_generation"]["status"] == "completed"
    assert stages["concept_and_turnaround_approval"]["status"] == "blocked"
    assert stages["semantic_vision"]["status"] == "blocked"
    assert result["capability_policy"]["actor_ready"] is False

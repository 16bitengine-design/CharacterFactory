import json
from pathlib import Path

import pytest

from character_factory.creation_workflow import run_creation_workflow, WorkflowError


def test_prompt_workflow_writes_integrated_report(tmp_path):
    result = run_creation_workflow(tmp_path / "run", prompt="A six-legged brass fox with glass wings")
    assert result["source_mode"] == "text_prompt"
    assert result["stages"][0]["status"] == "completed"
    assert result["stages"][1]["status"] == "blocked"
    assert result["capability_policy"]["actor_ready"] is False
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["audio_phoneme_alignment"]["status"] == "blocked"
    assert stages["reusable_actor_package"]["status"] == "blocked"
    assert stages["viseme_timeline_compilation"]["status"] == "blocked"
    assert stages["blender_lipsync_action_generation"]["status"] == "blocked"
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



def test_reconstruction_is_blocked_without_explicit_reference_override(tmp_path):
    import base64
    source = tmp_path / "reference.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "reconstruction": {"model_id": "test-model", "model_license": "test-license"}
    }), encoding="utf-8")
    result = run_creation_workflow(tmp_path / "run", input_path=source, config_path=config)
    stage = next(item for item in result["stages"] if item["stage"] == "3d_reconstruction")
    assert stage["status"] == "blocked"
    assert "approval is required" in stage["reason"]


def test_reconstruction_runs_only_with_explicit_unreviewed_override(tmp_path, monkeypatch):
    import base64
    from character_factory import hunyuan3d_provider
    source = tmp_path / "reference.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "reconstruction": {
            "server_url": "http://localhost:8080",
            "model_id": "test-model",
            "model_license": "test-license",
            "texture": False,
            "seed": 42,
            "allow_unreviewed_reference": True
        }
    }), encoding="utf-8")
    calls = []

    def fake_reconstruct(image_path, output_dir, **kwargs):
        calls.append((Path(image_path), kwargs))
        output_dir.mkdir(parents=True)
        model = output_dir / "character.glb"
        model.write_bytes(b"mock-glb")
        manifest = output_dir / "report.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"model": str(model), "manifest": str(manifest),
                "status": "geometry_generated_needs_review",
                "inspection": {"features": {"meshes": 1}}}

    monkeypatch.setattr(hunyuan3d_provider, "reconstruct_image_to_3d", fake_reconstruct)
    result = run_creation_workflow(tmp_path / "run", input_path=source, config_path=config)
    stage = next(item for item in result["stages"] if item["stage"] == "3d_reconstruction")
    assert stage["status"] == "completed"
    assert stage["approval_override"] is True
    assert stage["review_status"] == "unreviewed"
    assert result["artifacts"]["reconstructed_glb"].endswith("character.glb")
    assert calls[0][1]["model_id"] == "test-model"
    assert calls[0][1]["texture"] is False


def test_identity_conflict_cannot_be_bypassed_by_reconstruction_override(tmp_path, monkeypatch):
    import base64
    import character_factory.creation_workflow as workflow_module
    source = tmp_path / "reference.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "reconstruction": {"model_id": "test-model", "model_license": "test-license",
                           "allow_unreviewed_reference": True}
    }), encoding="utf-8")
    monkeypatch.setattr(workflow_module, "run_semantic_analysis",
                        lambda brief_path, provider: {"status": "needs_review", "observations": []})
    monkeypatch.setattr(workflow_module, "assert_semantics_ready",
                        lambda brief: (_ for _ in ()).throw(ValueError("identity conflict detected")))
    result = run_creation_workflow(tmp_path / "run", input_path=source,
                                   config_path=config, vision_provider="fake")
    stage = next(item for item in result["stages"] if item["stage"] == "3d_reconstruction")
    assert stage["status"] == "blocked"
    assert "identity evidence" in stage["reason"]



def test_create_runs_configured_anatomy_specific_rigging_and_export(tmp_path, monkeypatch):
    import base64
    import character_factory.rig_builder as rig_builder
    import character_factory.rig_export as rig_export
    from character_factory import hunyuan3d_provider

    source = tmp_path / "test-actor.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    spec = tmp_path / "rig.json"
    spec.write_text(json.dumps({
        "schema_version": "1.0", "character_id": "test-actor", "anatomy_type": "quadruped",
        "bones": [
            {"name": "root", "parent": None, "head": [0, 0, 0], "tail": [0, 0, 0.2], "deform": False},
            {"name": "body", "parent": "root", "head": [0, 0, 0.2], "tail": [0, 0, 1]}
        ]
    }), encoding="utf-8")
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "reconstruction": {"model_id": "mock-model", "model_license": "mock-license",
                           "allow_unreviewed_reference": True},
        "rigging": {"spec": "rig.json", "generate_weights": True, "blender": "blender"}
    }), encoding="utf-8")

    def fake_reconstruct(image_path, output_dir, **kwargs):
        output_dir.mkdir(parents=True)
        model = output_dir / "reconstructed.glb"
        model.write_bytes(b"mock-glb")
        manifest = output_dir / "reconstruction.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"model": str(model), "manifest": str(manifest),
                "inspection": {"features": {"meshes": 1}}}

    def fake_rig(spec_path, output_path, **kwargs):
        output_path.parent.mkdir(parents=True)
        output_path.write_bytes(b"mock-blend")
        report = output_path.with_suffix(".rig-report.json")
        report.write_text(json.dumps({
            "status": "succeeded", "character_id": "test-actor",
            "anatomy_type": "quadruped", "bone_count": 2
        }), encoding="utf-8")
        return 0

    def fake_export(blend_file, output_glb, **kwargs):
        Path(output_glb).parent.mkdir(parents=True, exist_ok=True)
        Path(output_glb).write_bytes(b"mock-rigged-glb")
        report = Path(output_glb).with_suffix(".export-report.json")
        report.write_text("{}", encoding="utf-8")
        return {"glb": str(output_glb), "report": str(report),
                "inspection": {"features": {"skins": 1, "skinned_nodes": 1,
                                            "weighted_mesh_primitives": 1}},
                "status": "structural_skin_export_passed_needs_deformation_review"}

    monkeypatch.setattr(hunyuan3d_provider, "reconstruct_image_to_3d", fake_reconstruct)
    monkeypatch.setattr(rig_builder, "run_rig_build", fake_rig)
    monkeypatch.setattr(rig_export, "run_rigged_glb_export", fake_export)
    result = run_creation_workflow(tmp_path / "run", input_path=source, config_path=config)
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["3d_reconstruction"]["status"] == "completed"
    assert stages["anatomy_rigging_and_skinning"]["status"] == "completed"
    assert stages["anatomy_rigging_and_skinning"]["anatomy_type"] == "quadruped"
    assert stages["anatomy_rigging_and_skinning"]["skinning_quality"] == "heuristic_needs_visual_deformation_review"
    assert result["artifacts"]["rigged_glb"].endswith("test-actor-rigged.glb")



def test_create_runs_configured_facial_and_lipsync_pipeline(tmp_path, monkeypatch):
    import base64
    from character_factory import hunyuan3d_provider, rig_builder, rig_export
    from character_factory import blender_facial, phoneme_aligner, lipsync, blender_lipsync

    source = tmp_path / "actor.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    rig_spec = tmp_path / "rig.json"
    rig_spec.write_text(json.dumps({
        "schema_version": "1.0", "character_id": "actor", "anatomy_type": "avian",
        "bones": [
            {"name": "root", "parent": None, "head": [0, 0, 0], "tail": [0, 0, 0.2], "deform": False},
            {"name": "body", "parent": "root", "head": [0, 0, 0.2], "tail": [0, 0, 1]}
        ]
    }), encoding="utf-8")
    facial_manifest = {
        "schema_version": "1.0", "character_id": "actor",
        "anatomy": {"family": "avian"},
        "features": [{"id": "beak", "type": "beak"}],
        "controls": [{"id": "aperture", "feature_id": "beak", "target_type": "bone",
                      "target": "BeakLower", "min": 0, "max": 1, "neutral": 0}],
        "expressions": [{"id": "curious", "pose": {"aperture": 0.2}}],
        "visemes": {"closed": {"aperture": 0}, "open": {"aperture": 1},
                    "wide": {"aperture": 0.7}, "rounded": {"aperture": 0.4},
                    "teeth": {"aperture": 0.1}},
        "phoneme_map": {"M": "closed", "AA": "open"}
    }
    facial_path = tmp_path / "facial.json"
    facial_path.write_text(json.dumps(facial_manifest), encoding="utf-8")
    audio_path = tmp_path / "dialogue.wav"
    audio_path.write_bytes(b"mock-audio")
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "reconstruction": {"model_id": "mock", "model_license": "test",
                           "allow_unreviewed_reference": True},
        "rigging": {"spec": "rig.json", "generate_weights": True},
        "facial_rig": {"manifest": "facial.json"},
        "lipsync": {"audio": "dialogue.wav", "provider": "fake-aligner",
                    "fps": 24, "blend_frames": 2}
    }), encoding="utf-8")

    def fake_reconstruct(image_path, output_dir, **kwargs):
        output_dir.mkdir(parents=True)
        model = output_dir / "mesh.glb"
        model.write_bytes(b"glb")
        manifest = output_dir / "manifest.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"model": str(model), "manifest": str(manifest), "inspection": {}}

    def fake_rig(spec_path, output_path, **kwargs):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"blend")
        output_path.with_suffix(".rig-report.json").write_text(json.dumps({
            "status": "succeeded", "anatomy_type": "avian", "bone_count": 2
        }), encoding="utf-8")
        return 0

    def fake_export(blend_file, output_glb, **kwargs):
        Path(output_glb).parent.mkdir(parents=True, exist_ok=True)
        Path(output_glb).write_bytes(b"rigged-glb")
        report = Path(output_glb).with_suffix(".export-report.json")
        report.write_text("{}", encoding="utf-8")
        return {"glb": str(output_glb), "report": str(report), "inspection": {},
                "status": "structural_skin_export_passed_needs_deformation_review"}

    def fake_facial(blend_file, manifest, report_path, blender="blender"):
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("{}", encoding="utf-8")
        return {"status": "passed", "neutral_state_restored": True}

    def fake_align(audio, character_id, provider, output, options):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text("{}", encoding="utf-8")
        return {"phonemes": [{"symbol": "M"}, {"symbol": "AA"}],
                "audio": {"duration_seconds": 1.0}}

    def fake_compile(alignment, facial, output, fps, blend_frames):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text("{}", encoding="utf-8")
        return {"cue_count": 2, "anatomy_family": "avian"}

    def fake_apply(blend, timeline, facial, output, report, blender="blender", replace_active_action=False):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"lip-sync blend")
        report.write_text("{}", encoding="utf-8")
        return {"actions": [{"name": "CF_LIPSYNC"}], "audio": {"attached": True}}

    monkeypatch.setattr(hunyuan3d_provider, "reconstruct_image_to_3d", fake_reconstruct)
    monkeypatch.setattr(rig_builder, "run_rig_build", fake_rig)
    monkeypatch.setattr(rig_export, "run_rigged_glb_export", fake_export)
    monkeypatch.setattr(blender_facial, "run_facial_validation", fake_facial)
    monkeypatch.setattr(phoneme_aligner, "run_phoneme_aligner", fake_align)
    monkeypatch.setattr(lipsync, "compile_lipsync_files", fake_compile)
    monkeypatch.setattr(blender_lipsync, "run_lipsync_application", fake_apply)

    result = run_creation_workflow(tmp_path / "run", input_path=source, config_path=config)
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["facial_rig_and_viseme_manifest"]["status"] == "completed"
    assert stages["audio_phoneme_alignment"]["status"] == "completed"
    assert stages["viseme_timeline_compilation"]["status"] == "completed"
    assert stages["blender_lipsync_action_generation"]["status"] == "completed"
    assert stages["deformation_facial_motion_and_lipsync_qa"]["status"] == "completed"
    assert result["capability_policy"]["actor_ready"] is False
    assert Path(result["artifacts"]["lipsync_blend"]).is_file()


def test_create_rejects_lipsync_without_audio_file(tmp_path):
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "lipsync": {"audio": "missing.wav", "provider": "not-installed"}
    }), encoding="utf-8")
    with pytest.raises(WorkflowError, match="audio is missing"):
        run_creation_workflow(tmp_path / "run", prompt="A singing mechanical moth", config_path=config)



def test_create_cross_validates_reusable_motion_actions(tmp_path, monkeypatch):
    import base64
    from character_factory import hunyuan3d_provider, rig_builder, rig_export, blender_animation, motion_authoring

    source = tmp_path / "actor.png"
    source.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pXcAAAAASUVORK5CYII="
    ))
    rig_spec = tmp_path / "rig.json"
    rig_spec.write_text(json.dumps({
        "schema_version": "1.0", "character_id": "actor", "anatomy_type": "quadruped",
        "bones": [
            {"name": "root", "parent": None, "head": [0, 0, 0], "tail": [0, 0, 0.2], "deform": False},
            {"name": "body", "parent": "root", "head": [0, 0, 0.2], "tail": [0, 0, 1]}
        ]
    }), encoding="utf-8")
    clips = [
        ("walk", "Walk", "locomotion", 25, 12),
        ("gesture", "Gesture", "gesture", 20, 8),
        ("expression", "Alert", "expression", 16, 6),
        ("interaction", "Interact", "interaction", 32, 10)
    ]
    library = {
        "schema_version": "1.0", "character_id": "actor",
        "anatomy_families": ["quadruped"],
        "clips": [
            {"id": cid, "action_name": name, "category": category,
             "frame_start": 1, "frame_end": end, "fps": 24, "keyframe_count": keys,
             "loop": {"enabled": False}, "root_motion": {"enabled": False},
             "anatomy_families": ["quadruped"]}
            for cid, name, category, end, keys in clips
        ],
        "retarget_profiles": []
    }
    library_path = tmp_path / "motion.json"
    library_path.write_text(json.dumps(library), encoding="utf-8")
    authoring_path = tmp_path / "grammar.json"
    authoring_path.write_text(json.dumps({
        "schema_version": "1.0", "character_id": "actor", "anatomy_type": "quadruped",
        "roles": {"tail": {"bone": "body", "channel": "rotation_euler", "axis": 2, "amplitude": 0.2}},
        "intents": [{"id": "tail", "action_name": "Tail", "category": "gesture",
                     "pattern": "pulse", "roles": ["tail"], "duration_frames": 8, "samples": 3}]
    }), encoding="utf-8")
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "reconstruction": {"model_id": "mock", "model_license": "test",
                           "allow_unreviewed_reference": True},
        "rigging": {"spec": "rig.json", "generate_weights": True},
        "motion_grammar": {"manifest": "grammar.json", "blender": "blender"},
        "motion_library": {"manifest": "motion.json", "blender": "blender"}
    }), encoding="utf-8")

    def fake_reconstruct(image_path, output_dir, **kwargs):
        output_dir.mkdir(parents=True)
        model = output_dir / "mesh.glb"
        model.write_bytes(b"glb")
        manifest = output_dir / "manifest.json"
        manifest.write_text("{}", encoding="utf-8")
        return {"model": str(model), "manifest": str(manifest), "inspection": {}}

    def fake_rig(spec_path, output_path, **kwargs):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"blend")
        output_path.with_suffix(".rig-report.json").write_text(json.dumps({
            "status": "succeeded", "anatomy_type": "quadruped", "bone_count": 2
        }), encoding="utf-8")
        return 0

    def fake_export(blend_file, output_glb, **kwargs):
        Path(output_glb).parent.mkdir(parents=True, exist_ok=True)
        Path(output_glb).write_bytes(b"rigged-glb")
        report = Path(output_glb).with_suffix(".export-report.json")
        report.write_text("{}", encoding="utf-8")
        return {"glb": str(output_glb), "report": str(report), "inspection": {},
                "status": "structural_skin_export_passed_needs_deformation_review"}

    def fake_motion_authoring(blend_file, manifest_path, output_blend, report_path, blender="blender", character_id=None):
        output_blend.parent.mkdir(parents=True, exist_ok=True)
        output_blend.write_bytes(b"motion blend")
        report_path.write_text("{}", encoding="utf-8")
        return {"status": "passed", "clip_count": 1, "actions": [{"action_name": "Tail"}], "limitations": []}

    def fake_animation(blend_file, report_path, blender="blender"):
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("{}", encoding="utf-8")
        return {"schema_version": "1.0", "status": "passed", "action_count": len(clips), "actions": [
            {"name": name, "status": "passed", "frame_start": 1.0, "frame_end": float(end),
             "fcurve_count": 3, "keyframe_count": keys,
             "evaluation": {"status": "not_evaluated_no_active_owner", "owner_count": 0,
                            "max_transform_delta": None, "moving_channels": []}}
            for _, name, _, end, keys in clips
        ]}

    monkeypatch.setattr(hunyuan3d_provider, "reconstruct_image_to_3d", fake_reconstruct)
    monkeypatch.setattr(rig_builder, "run_rig_build", fake_rig)
    monkeypatch.setattr(rig_export, "run_rigged_glb_export", fake_export)
    monkeypatch.setattr(blender_animation, "run_animation_validation", fake_animation)
    monkeypatch.setattr(motion_authoring, "run_motion_authoring", fake_motion_authoring)
    result = run_creation_workflow(tmp_path / "run", input_path=source, config_path=config)
    stages = {item["stage"]: item for item in result["stages"]}
    assert stages["anatomy_specific_motion_authoring"]["status"] == "completed"
    assert stages["anatomy_specific_motion_authoring"]["generation_mode"] == "semantic_role_grammar"
    assert result["artifacts"]["generated_motion_authoring_manifest"].endswith("generated-motion-authoring.json")
    assert result["artifacts"]["motion_authoring_blend"].endswith("actor-motion.blend")
    assert stages["reusable_motion_library"]["status"] == "completed"
    assert stages["reusable_motion_library"]["validated_clip_count"] == 4
    assert result["artifacts"]["motion_action_validation"].endswith("blender-action-validation.json")



def test_package_config_requires_existing_manifest_and_acceptance_report(tmp_path):
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "package": {
            "character_manifest": "missing-character.json",
            "validation_report": "missing-acceptance.json",
            "output": "actor.zip"
        }
    }), encoding="utf-8")
    with pytest.raises(WorkflowError, match="character_manifest file does not exist"):
        run_creation_workflow(tmp_path / "run", prompt="A mechanical hummingbird", config_path=config)


def test_package_output_cannot_overwrite_acceptance_inputs(tmp_path):
    manifest = tmp_path / "character.json"
    report = tmp_path / "acceptance.json"
    manifest.write_text("{}", encoding="utf-8")
    report.write_text("{}", encoding="utf-8")
    config = tmp_path / "create.json"
    config.write_text(json.dumps({
        "schema_version": "1.0",
        "package": {
            "character_manifest": "character.json",
            "validation_report": "acceptance.json",
            "output": "character.json"
        }
    }), encoding="utf-8")
    with pytest.raises(WorkflowError, match="must not overwrite"):
        run_creation_workflow(tmp_path / "run", prompt="A mechanical hummingbird", config_path=config)

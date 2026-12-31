"""Headless Blender integration fixture for weighted deformation and rigid attachment."""
from __future__ import annotations

import importlib.util
import json
import hashlib
import math
import sys
import traceback
import wave
from pathlib import Path

import bpy
from mathutils import Vector


def _load_builder():
    path = Path(__file__).with_name("build_rig.py")
    spec = importlib.util.spec_from_file_location("character_factory_blender_build_rig", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _world_vertices(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    evaluated_mesh = evaluated.to_mesh()
    try:
        matrix_world = evaluated.matrix_world.copy()
        return [matrix_world @ vertex.co for vertex in evaluated_mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def _world_origin(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    return evaluated.matrix_world.translation.copy()


def _max_displacement(before, after):
    if len(before) != len(after):
        raise AssertionError("Evaluated mesh vertex count changed during pose test.")
    return max(((a - b).length for a, b in zip(before, after)), default=0.0)


def run(output_path: Path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    body_mesh = bpy.data.meshes.new("SmokeBodyMesh")
    body_mesh.from_pydata(
        [(-0.12, -0.08, 0.15), (0.12, -0.08, 0.15),
         (0.12, 0.08, 0.35), (-0.12, 0.08, 0.35),
         (-0.12, -0.08, 0.65), (0.12, -0.08, 0.65),
         (0.12, 0.08, 0.85), (-0.12, 0.08, 0.85)],
        [], [(0, 1, 2, 3), (4, 5, 6, 7)],
    )
    body_mesh.update()
    body = bpy.data.objects.new("SmokeBody", body_mesh)
    bpy.context.collection.objects.link(body)

    eye_mesh = bpy.data.meshes.new("SmokeEyeMesh")
    eye_mesh.from_pydata(
        [(0.22 + x, y, 0.78 + z)
         for x, y, z in [(-0.04, -0.04, -0.04), (0.04, -0.04, -0.04),
                         (0.04, 0.04, -0.04), (-0.04, 0.04, -0.04),
                         (-0.04, -0.04, 0.04), (0.04, -0.04, 0.04),
                         (0.04, 0.04, 0.04), (-0.04, 0.04, 0.04)]],
        [], [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
             (1, 5, 6, 2), (2, 6, 7, 3), (4, 0, 3, 7)],
    )
    eye_mesh.update()
    eye = bpy.data.objects.new("SmokeEye", eye_mesh)
    bpy.context.collection.objects.link(eye)

    rig_spec = {
        "character_id": "blender-runtime-smoke-test",
        "anatomy_type": "biped",
        "bones": [
            {"name": "lower", "head": [0, 0, 0], "tail": [0, 0, 0.5], "deform": True},
            {"name": "upper", "head": [0, 0, 0.5], "tail": [0, 0, 1.0], "parent": "lower", "deform": True},
            {"name": "head", "head": [0, 0, 1.0], "tail": [0, 0, 1.25], "parent": "upper", "deform": True},
            {"name": "foot.L", "head": [-0.15, 0, 0.02], "tail": [-0.15, 0, 0.16], "parent": "lower", "deform": True},
        ],
    }
    mesh_parts = [
        {"name": body.name, "mode": "weighted", "allowed_bones": ["lower", "upper"]},
        {"name": eye.name, "mode": "rigid", "attach_bone": "head"},
    ]
    builder = _load_builder()
    rig, meshes, part_report = builder.build(
        rig_spec, "SmokeTestRig", generate_weights=True, mesh_parts=mesh_parts
    )
    rig["character_factory_contact_bones"] = json.dumps(["foot.L"])
    rig["character_factory_ground_z"] = 0.02
    rig["character_factory_contact_height_tolerance"] = 0.04
    rig["character_factory_contact_slip_tolerance"] = 0.01
    rig["character_factory_loop_enabled"] = True
    bpy.context.view_layer.update()

    if eye.parent_type != "BONE" or eye.parent_bone != "head":
        raise AssertionError("Rigid eye is not attached to the head bone.")
    if any(mod.type == "ARMATURE" for mod in eye.modifiers):
        raise AssertionError("Rigid eye unexpectedly has an Armature modifier.")
    if not any(mod.type == "ARMATURE" and mod.object == rig for mod in body.modifiers):
        raise AssertionError("Weighted body is missing its Armature modifier.")

    group_indices = {name: body.vertex_groups[name].index for name in ("lower", "upper")}
    bone_weight_totals = {name: 0.0 for name in group_indices}
    for vertex in body.data.vertices:
        total = 0.0
        for assignment in vertex.groups:
            if assignment.group in group_indices.values():
                total += assignment.weight
                group_name = next(name for name, index in group_indices.items() if index == assignment.group)
                bone_weight_totals[group_name] += assignment.weight
        if not math.isclose(total, 1.0, abs_tol=1e-5):
            raise AssertionError("Smoke fixture expected normalized weights across lower and upper bones.")
    if any(value <= 0 for value in bone_weight_totals.values()):
        raise AssertionError("Both deform bones must receive non-zero skinning influence.")

    lower_before = _world_vertices(body)
    eye_before = _world_vertices(eye)
    rig.pose.bones["upper"].rotation_mode = "XYZ"
    rig.pose.bones["upper"].rotation_euler[1] = 0.45
    bpy.context.view_layer.update()
    upper_pose_vertices = _world_vertices(body)
    upper_motion = _max_displacement(lower_before, upper_pose_vertices)
    if upper_motion <= 1e-4:
        raise AssertionError("Upper weighted region did not deform when upper bone was posed.")

    rig.pose.bones["upper"].rotation_euler = (0.0, 0.0, 0.0)
    rig.pose.bones["lower"].rotation_mode = "XYZ"
    rig.pose.bones["lower"].rotation_euler[1] = 0.35
    bpy.context.view_layer.update()
    lower_pose_vertices = _world_vertices(body)
    lower_motion = _max_displacement(lower_before, lower_pose_vertices)
    if lower_motion <= 1e-4:
        raise AssertionError("Lower weighted region did not deform when lower bone was posed.")

    rig.pose.bones["lower"].rotation_euler = (0.0, 0.0, 0.0)
    rig.pose.bones["head"].rotation_mode = "XYZ"
    rig.pose.bones["head"].rotation_euler[1] = 0.4
    bpy.context.view_layer.update()
    eye_after = _world_vertices(eye)
    eye_motion = _max_displacement(eye_before, eye_after)
    if eye_motion <= 1e-4:
        raise AssertionError(f"Rigid eye geometry did not follow its directly posed head bone (max_vertex_displacement={eye_motion}, parent_type={eye.parent_type}, parent_bone={eye.parent_bone}, head_pose={tuple(rig.pose.bones['head'].rotation_euler)}).")

    # Build and exercise anatomy-neutral facial controls against evaluated geometry.
    rig.pose.bones["head"].rotation_euler = (0.0, 0.0, 0.0)
    eye.shape_key_add(name="Basis")
    blink = eye.shape_key_add(name="EyeBlink")
    for vertex in blink.data:
        vertex.co.z -= 0.025
    controller = bpy.data.objects.new("FacialControls", None)
    bpy.context.scene.collection.objects.link(controller)
    controller["eye_offset_driver"] = 0.0
    driver = eye.driver_add("location", 2).driver
    driver.type = "SCRIPTED"
    variable = driver.variables.new()
    variable.name = "offset"
    variable.type = "SINGLE_PROP"
    variable.targets[0].id = controller
    variable.targets[0].data_path = '["eye_offset_driver"]'
    driver.expression = "offset * 0.1"
    bpy.context.view_layer.update()
    facial_manifest = {
        "schema_version": "1.0", "character_id": "blender-runtime-smoke-test",
        "anatomy": {"family": "avian", "articulation": ["beak hinge", "eyelid shape key"]},
        "features": [{"id": "beak", "type": "beak"}, {"id": "eyelid", "type": "eyelid"}],
        "controls": [
            {"id": "beak-open", "feature_id": "beak", "target_type": "bone",
             "target": "head", "channel": "rotation_euler", "axis": 1,
             "min": 0.0, "max": 0.25, "neutral": 0.0},
            {"id": "eye-squint", "feature_id": "eyelid", "target_type": "shape_key",
             "target": "EyeBlink", "min": 0.0, "max": 1.0, "neutral": 0.0},
            {"id": "eye-offset-driver", "feature_id": "eyelid", "target_type": "custom_property",
             "target": "eye_offset_driver", "object": "FacialControls", "min": 0.0, "max": 1.0, "neutral": 0.0},
        ],
        "expressions": [
            {"id": "curious", "pose": {"beak-open": 0.12, "eye-squint": 0.2, "eye-offset-driver": 0.3}},
            {"id": "alarmed", "pose": {"beak-open": 0.25, "eye-squint": 0.05, "eye-offset-driver": 0.1}},
        ],
        "visemes": {
            "closed": {"beak-open": 0.0, "eye-squint": 0.0, "eye-offset-driver": 0.0},
            "open": {"beak-open": 0.25, "eye-squint": 0.0},
            "wide": {"beak-open": 0.18, "eye-squint": 0.6, "eye-offset-driver": 0.8},
            "rounded": {"beak-open": 0.10, "eye-squint": 0.1, "eye-offset-driver": 0.2},
            "teeth": {"beak-open": 0.05, "eye-squint": 0.0},
        },
        "phoneme_map": {"M": "closed", "AA": "open", "IY": "wide", "UW": "rounded", "F": "teeth"},
        "symmetry": {"control_pairs": []},
    }
    facial_manifest_path = output_path.with_suffix(".facial-manifest.json")
    facial_report_path = output_path.with_suffix(".facial-validation.json")
    facial_manifest_path.write_text(json.dumps(facial_manifest, indent=2) + "\n", encoding="utf-8")
    facial_script = Path(__file__).with_name("validate_facial_rig.py")
    facial_spec = importlib.util.spec_from_file_location("character_factory_validate_facial_rig", facial_script)
    facial_module = importlib.util.module_from_spec(facial_spec)
    facial_spec.loader.exec_module(facial_module)
    facial_report = facial_module.validate(facial_manifest_path, facial_report_path)
    if facial_report.get("status") != "passed":
        raise AssertionError("Blender facial control geometry validation failed: " + str(facial_report.get("errors")))
    if not facial_report.get("neutral_state_restored"):
        raise AssertionError("Blender facial controls did not restore their original neutral state.")

    # Create a real action using the active Blender version's keyframe API,
    # then inspect its stored F-curves through the same runtime inspector used
    # by the user-facing CLI.
    action_bone = rig.pose.bones["upper"]
    action_bone.rotation_mode = "XYZ"
    for frame, angle in ((1, 0.0), (2, -0.03), (12, 0.3), (23, 0.03), (24, 0.0)):
        bpy.context.scene.frame_set(frame)
        action_bone.rotation_euler[1] = angle
        action_bone.keyframe_insert(data_path="rotation_euler", frame=frame, group="Upper")
    bpy.context.scene.frame_set(1)
    animation_script = Path(__file__).with_name("validate_animation.py")
    animation_spec = importlib.util.spec_from_file_location("character_factory_validate_animation", animation_script)
    animation_module = importlib.util.module_from_spec(animation_spec)
    animation_spec.loader.exec_module(animation_module)
    for curve in animation_module._all_fcurves(rig.animation_data.action):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    animation_report = animation_module.inspect_actions()
    if animation_report.get("status") != "passed" or animation_report.get("action_count", 0) < 1:
        raise AssertionError(f"Blender action-curve inspection failed: {animation_report.get('failures')}")
    if not any(item.get("keyframe_count", 0) >= 3 for item in animation_report["actions"]):
        raise AssertionError("Blender action inspector did not find the three inserted keyframes.")
    evaluated_action = next((item for item in animation_report["actions"]
                             if item.get("evaluation", {}).get("owner_count", 0) > 0), None)
    if evaluated_action is None or evaluated_action["evaluation"].get("status") != "passed":
        raise AssertionError("Blender action was not evaluated against its animated rig.")
    if not evaluated_action["evaluation"].get("moving_channels"):
        raise AssertionError("Blender action keyframes did not produce evaluated bone movement.")
    action_meshes = evaluated_action["evaluation"].get("deforming_meshes", [])
    if not any(mesh.get("deformed") for mesh in action_meshes):
        raise AssertionError("Animated upper-bone action did not deform the weighted body mesh.")
    owner_evidence = evaluated_action["evaluation"]["owners"][0]
    if owner_evidence["loop_continuity"].get("status") != "passed":
        raise AssertionError("Declared looping action has discontinuous sampled endpoints.")
    if owner_evidence["foot_contact"].get("status") != "passed" or not owner_evidence["foot_contact"].get("bones"):
        raise AssertionError("Configured foot-contact bone did not pass contact/sliding inspection.")
    action_pose_metrics = {
        "sample_frames": evaluated_action["evaluation"]["sample_frames"],
        "max_transform_delta": evaluated_action["evaluation"]["max_transform_delta"],
        "moving_channels": evaluated_action["evaluation"]["moving_channels"],
        "deforming_meshes": action_meshes,
        "max_mesh_vertex_displacement": evaluated_action["evaluation"].get("max_mesh_vertex_displacement"),
        "loop_continuity": owner_evidence["loop_continuity"],
        "foot_contact": owner_evidence["foot_contact"],
    }

    # Exercise CharacterFactory's real reusable-motion authoring script in Blender.
    motion_script = Path(__file__).with_name("author_motion_library.py")
    motion_spec = importlib.util.spec_from_file_location("character_factory_author_motion", motion_script)
    motion_module = importlib.util.module_from_spec(motion_spec)
    motion_spec.loader.exec_module(motion_module)
    motion_manifest = {
        "schema_version": "1.0", "character_id": "blender-runtime-smoke-test",
        "anatomy_type": "biped",
        "clips": [{
            "id": "runtime-head-turn", "action_name": "CF_RuntimeHeadTurn",
            "category": "gesture", "loop": False,
            "frames": [
                {"frame": 1, "bones": {"head": {"rotation_euler": [0.0, 0.0, 0.0]}}},
                {"frame": 8, "bones": {"head": {"rotation_euler": [0.0, 0.0, 0.3]}}},
                {"frame": 16, "bones": {"head": {"rotation_euler": [0.0, 0.0, 0.0]}}},
            ],
        }],
    }
    motion_blend_path = output_path.with_suffix(".motion-authoring.blend")
    motion_report_path = output_path.with_suffix(".motion-authoring.json")
    motion_authoring_report = motion_module.author_motion(
        motion_manifest, motion_blend_path, motion_report_path)
    if motion_authoring_report.get("status") != "passed" or motion_authoring_report.get("created_action_count") != 1:
        raise AssertionError("Blender did not create the declared reusable motion action.")
    motion_action = bpy.data.actions.get("CF_RuntimeHeadTurn")
    if motion_action is None or not motion_module.action_curves(motion_action):
        raise AssertionError("Reusable motion action has no stored Blender F-curves.")
    if motion_authoring_report["actions"][0]["keyframe_count"] < 6:
        raise AssertionError("Reusable motion action has insufficient transform keyframes.")

    # Compile supplied phoneme timing and apply it as native Blender actions.
    from character_factory.lipsync import compile_lipsync_timeline
    dialogue_audio_path = output_path.with_suffix(".dialogue.wav")
    with wave.open(str(dialogue_audio_path), "wb") as audio_file:
        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(24000)
        audio_file.writeframes(b"\x00\x00" * int(24000 * 0.8))
    alignment = {
        "schema_version": "1.0", "character_id": "blender-runtime-smoke-test",
        "audio": {"path": str(dialogue_audio_path.resolve()), "duration_seconds": 0.8,
                  "sha256": hashlib.sha256(dialogue_audio_path.read_bytes()).hexdigest(),
                  "size_bytes": dialogue_audio_path.stat().st_size},
        "provider": {"name": "fixture", "version": "1"},
        "phonemes": [
            {"symbol": "M", "start_seconds": 0.0, "end_seconds": 0.18, "confidence": 1.0},
            {"symbol": "IY", "start_seconds": 0.18, "end_seconds": 0.6, "confidence": 0.98},
        ],
    }
    timeline = compile_lipsync_timeline(alignment, facial_manifest, fps=24.0)
    timeline_path = output_path.with_suffix(".lipsync-timeline.json")
    # Persist the exact compiled timeline before handing it to Blender action generation.
    timeline_path.write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
    apply_script = Path(__file__).with_name("apply_lipsync_timeline.py")
    apply_spec = importlib.util.spec_from_file_location("character_factory_apply_lipsync", apply_script)
    apply_module = importlib.util.module_from_spec(apply_spec)
    apply_spec.loader.exec_module(apply_module)
    lipsync_report = apply_module.apply_timeline(timeline_path, facial_manifest_path, None,
                                                  replace_active_action=True)
    if lipsync_report.get("status") != "passed" or len(lipsync_report.get("actions", [])) < 2:
        raise AssertionError("Blender did not create separate armature and shape-key lip-sync actions.")
    if not lipsync_report.get("audio", {}).get("attached"):
        raise AssertionError("Dialogue audio was not attached to the Blender sequence editor.")
    if lipsync_report["audio"].get("sha256") != alignment["audio"]["sha256"]:
        raise AssertionError("Attached dialogue audio hash differs from the alignment source.");
    bad_timeline = dict(timeline)
    bad_timeline["audio"] = dict(timeline["audio"])
    bad_timeline["audio"]["sha256"] = "0" * 64
    bad_timeline_path = output_path.with_suffix(".lipsync-timeline-bad-hash.json")
    bad_timeline_path.write_text(json.dumps(bad_timeline, indent=2) + "\n", encoding="utf-8")
    try:
        apply_module.apply_timeline(bad_timeline_path, facial_manifest_path, None, replace_active_action=True)
    except ValueError as exc:
        if "SHA-256" not in str(exc):
            raise
    else:
        raise AssertionError("Blender accepted a dialogue audio file with the wrong SHA-256.")
    wide_frame = next(cue["start_frame"] for cue in timeline["cues"] if cue["viseme"] == "wide")
    bpy.context.scene.frame_set(timeline["keyframes"][0]["frame"])
    neutral_eye = _world_vertices(eye)
    bpy.context.scene.frame_set(wide_frame)
    animated_eye = _world_vertices(eye)
    lipsync_displacement = _max_displacement(neutral_eye, animated_eye)
    if lipsync_displacement <= 1e-4:
        raise AssertionError("Applied lip-sync timeline did not animate facial geometry.")
    action_curve_counts = {item["owner"]: item["fcurve_count"] for item in lipsync_report["actions"]}
    if any(count < 1 for count in action_curve_counts.values()):
        raise AssertionError("Lip-sync action has no F-curves.")

    body_object_name = body.name
    body_vertex_count = len(body.data.vertices)
    weighted_vertex_count = part_report[body_object_name]["weighted_vertices"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    glb_path = output_path.with_suffix(".roundtrip.glb")
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    body.select_set(True)
    eye.select_set(True)
    bpy.context.view_layer.objects.active = rig
    export_result = bpy.ops.export_scene.gltf(
        filepath=str(glb_path), export_format="GLB", use_selection=True,
        export_skins=True, export_animations=False,
    )
    if "FINISHED" not in export_result or not glb_path.is_file() or glb_path.stat().st_size == 0:
        raise AssertionError("Blender glTF exporter failed to create a non-empty GLB.")

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    import_result = bpy.ops.import_scene.gltf(filepath=str(glb_path))
    if "FINISHED" not in import_result:
        raise AssertionError("Blender glTF importer failed to re-import the smoke-test GLB.")
    imported_armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    imported_meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    if len(imported_armatures) != 1:
        raise AssertionError(f"Expected one imported armature, found {len(imported_armatures)}.")
    imported_rig = imported_armatures[0]
    imported_body = next((obj for obj in imported_meshes if obj.name.startswith("SmokeBody")), None)
    if imported_body is None:
        raise AssertionError("Round-trip GLB is missing the weighted body mesh.")
    if not any(mod.type == "ARMATURE" and mod.object == imported_rig for mod in imported_body.modifiers):
        raise AssertionError("Round-trip body is not connected to the imported armature.")
    if not {"lower", "upper", "head"}.issubset({bone.name for bone in imported_rig.data.bones}):
        raise AssertionError("Round-trip armature lost one or more expected bones.")
    if not {"lower", "upper"}.issubset(set(imported_body.vertex_groups.keys())):
        raise AssertionError("Round-trip body lost one or more expected vertex groups.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "passed",
        "blender_version": bpy.app.version_string,
        "checks": {
            "weighted_body_has_armature_modifier": True,
            "weighted_body_vertices_have_normalized_weights": True,
            "lower_and_upper_bones_both_influence_body": True,
            "lower_bone_pose_deforms_body": True,
            "upper_bone_pose_deforms_body": True,
            "rigid_eye_is_bone_parented": True,
            "rigid_eye_has_no_armature_modifier": True,
            "rigid_eye_moves_under_pose": True,
            "glb_export_created_nonempty_file": True,
            "glb_roundtrip_restored_armature": True,
            "glb_roundtrip_restored_skinned_body": True,
            "glb_roundtrip_preserved_bone_names": True,
            "glb_roundtrip_preserved_vertex_groups": True,
            "action_curves_have_keyframes": True,
            "action_evaluates_pose_change": True,
            "action_evaluates_skinned_mesh_deformation": True,
            "action_loop_endpoints_are_continuous": True,
            "configured_foot_contact_has_no_sliding": True,
            "facial_bone_and_shape_key_controls_deform_geometry": True,
            "facial_expressions_and_visemes_deform_geometry": True,
            "facial_controls_restore_neutral_state": True,
            "facial_custom_property_controls_drive_geometry": True,
            "phoneme_timeline_creates_blender_actions": True,
            "explicit_anatomy_specific_motion_actions_created": True,
            "applied_lipsync_action_animates_facial_geometry": True,
            "dialogue_audio_attached_to_blender_timeline": True,
            "dialogue_audio_hash_mismatch_is_rejected": True,
        },
        "measurements": {
            "lower_bone_max_vertex_displacement": lower_motion,
            "upper_bone_max_vertex_displacement": upper_motion,
            "eye_max_vertex_displacement": eye_motion,
            "body_vertex_count": body_vertex_count,
            "weighted_vertex_count": weighted_vertex_count,
            "bone_weight_totals": bone_weight_totals,
            "glb_size_bytes": glb_path.stat().st_size,
            "roundtrip_armature_count": len(imported_armatures),
            "roundtrip_mesh_count": len(imported_meshes),
        },
        "animation_inspection": animation_report,
        "action_pose_metrics": action_pose_metrics,
        "facial_validation": facial_report,
        "lipsync_application": lipsync_report,
        "motion_authoring": motion_authoring_report,
        "lipsync_geometry_displacement": lipsync_displacement,
        "mesh_parts": part_report,
        "glb_roundtrip_file": str(glb_path),
        "scope": "synthetic Blender API integration fixture; not evidence of production anatomical skinning quality",
    }
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    report_path = Path(args.report).resolve()
    try:
        run(report_path)
    except Exception as exc:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({
            "status": "failed", "error": str(exc),
            "traceback": traceback.format_exc(),
            "blender_version": bpy.app.version_string,
        }, indent=2) + "\n", encoding="utf-8")
        raise


if __name__ == "__main__":
    main()

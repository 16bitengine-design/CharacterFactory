"""Launch and validate the Blender weighted/rigid attachment runtime fixture."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


def build_rig_smoke_test_command(blender: str, script: Path, report: Path) -> list[str]:
    candidate = Path(blender)
    executable = str(candidate) if candidate.is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    return [
        str(executable), "--background", "--python", str(script.resolve()),
        "--", "--report", str(report.resolve()),
    ]


def run_rig_smoke_test(report_path: Path, blender: str = "blender") -> int:
    script = Path(__file__).resolve().parents[2] / "blender" / "smoke_test_rig_builder.py"
    command = build_rig_smoke_test_command(blender, script, report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        return completed.returncode
    if not report_path.is_file():
        raise RuntimeError("Blender exited successfully but did not create the smoke-test report.")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("status") != "passed":
        raise RuntimeError("Blender smoke test did not report status=passed.")
    required = {
        "weighted_body_has_armature_modifier",
        "weighted_body_vertices_have_normalized_weights",
        "lower_and_upper_bones_both_influence_body",
        "lower_bone_pose_deforms_body",
        "upper_bone_pose_deforms_body",
        "rigid_eye_is_bone_parented",
        "rigid_eye_has_no_armature_modifier",
        "rigid_eye_moves_under_pose",
        "glb_export_created_nonempty_file",
        "glb_roundtrip_restored_armature",
        "glb_roundtrip_restored_skinned_body",
        "glb_roundtrip_preserved_bone_names",
        "glb_roundtrip_preserved_vertex_groups",
        "action_curves_have_keyframes",
        "action_evaluates_pose_change",
        "action_evaluates_skinned_mesh_deformation",
        "action_loop_endpoints_are_continuous",
        "configured_foot_contact_has_no_sliding",
        "facial_bone_and_shape_key_controls_deform_geometry",
        "facial_expressions_and_visemes_deform_geometry",
        "facial_controls_restore_neutral_state",
        "facial_custom_property_controls_drive_geometry",
        "phoneme_timeline_creates_blender_actions",
        "explicit_anatomy_specific_motion_actions_created",
        "applied_lipsync_action_animates_facial_geometry",
        "dialogue_audio_attached_to_blender_timeline",
        "dialogue_audio_hash_mismatch_is_rejected",
    }
    checks = report.get("checks")
    if not isinstance(checks, dict) or not required.issubset(checks) or not all(checks[key] is True for key in required):
        raise RuntimeError("Blender smoke-test report is missing passing runtime checks.")
    return 0

"""Run Blender facial-rig geometry validation in background mode."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class BlenderFacialRigError(RuntimeError):
    """Blender facial-rig validation failed or produced incomplete evidence."""


def validate_facial_report(report: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(report, dict) or report.get("schema_version") != "1.0":
        raise BlenderFacialRigError("Blender facial report has an unsupported schema.")
    if report.get("status") != "passed":
        raise BlenderFacialRigError("Blender facial geometry validation did not pass.")
    controls, poses = report.get("controls"), report.get("poses")
    if not isinstance(controls, list) or not controls or not isinstance(poses, list) or not poses:
        raise BlenderFacialRigError("Blender facial report lacks control or pose evidence.")
    if any(not item.get("geometry_changed") and not item.get("neutral_equivalent") for item in controls + poses):
        raise BlenderFacialRigError("A facial control, expression or viseme produced no measurable geometry change.")
    if report.get("neutral_state_restored") is not True:
        raise BlenderFacialRigError("Blender facial controls did not restore the original neutral state.")
    return {"status": "passed", "character_id": report.get("character_id"),
            "anatomy_family": report.get("anatomy_family"), "control_count": len(controls),
            "pose_count": len(poses), "neutral_state_restored": True,
            "controls": controls, "poses": poses, "limitations": report.get("scope", [])}


def run_facial_validation(blend_file: Path, manifest: Path, report_path: Path,
                          blender: str = "blender") -> dict[str, Any]:
    executable = str(Path(blender)) if Path(blender).is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    if not blend_file.is_file():
        raise FileNotFoundError(f"Blender project not found: {blend_file}")
    if not manifest.is_file():
        raise FileNotFoundError(f"Facial rig manifest not found: {manifest}")
    script = Path(__file__).resolve().parents[2] / "blender" / "validate_facial_rig.py"
    if not script.is_file():
        raise FileNotFoundError(f"Facial validation script not found: {script}")
    command = [executable, "--background", str(blend_file.resolve()), "--python", str(script.resolve()),
               "--", "--manifest", str(manifest.resolve()), "--report", str(report_path.resolve())]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise BlenderFacialRigError(f"Blender facial validation exited with code {completed.returncode}.")
    if not report_path.is_file():
        raise BlenderFacialRigError("Blender exited successfully but did not create a facial report.")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BlenderFacialRigError(f"Cannot read Blender facial report: {exc}") from exc
    return validate_facial_report(report)

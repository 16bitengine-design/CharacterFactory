"""Run headless Blender action-curve inspection and validate its report."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class BlenderAnimationError(RuntimeError):
    """Blender action inspection failed or produced incomplete evidence."""


def build_animation_validation_command(blender: str, blend_file: Path, script: Path, report: Path) -> list[str]:
    candidate = Path(blender)
    executable = str(candidate) if candidate.is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    if not blend_file.is_file():
        raise FileNotFoundError(f"Blender project not found: {blend_file}")
    if not script.is_file():
        raise FileNotFoundError(f"Animation validation script not found: {script}")
    return [
        executable, "--background", str(blend_file.resolve()),
        "--python", str(script.resolve()), "--", "--report", str(report.resolve()),
    ]


def validate_animation_report(report: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(report, dict) or report.get("schema_version") != "1.0":
        raise BlenderAnimationError("Blender animation report has an unsupported schema.")
    if report.get("status") != "passed":
        raise BlenderAnimationError("Blender action inspection did not pass.")
    actions = report.get("actions")
    if not isinstance(actions, list) or not actions:
        raise BlenderAnimationError("Blender report contains no inspected actions.")
    names = set()
    for action in actions:
        if not isinstance(action, dict) or not isinstance(action.get("name"), str):
            raise BlenderAnimationError("Blender report contains a malformed action record.")
        if action["name"] in names:
            raise BlenderAnimationError("Blender report contains duplicate action names.")
        names.add(action["name"])
        if action.get("status") != "passed":
            raise BlenderAnimationError(f"Action {action['name']} did not pass.")
        evaluation = action.get("evaluation")
        if evaluation is not None:
            if not isinstance(evaluation, dict):
                raise BlenderAnimationError(f"Action {action['name']} has malformed evaluation evidence.")
            if evaluation.get("owner_count", 0) > 0:
                if evaluation.get("status") != "passed":
                    raise BlenderAnimationError(f"Action {action['name']} failed sampled playback evaluation.")
                if not isinstance(evaluation.get("max_transform_delta"), (int, float)) or evaluation["max_transform_delta"] <= 1e-5:
                    raise BlenderAnimationError(f"Action {action['name']} produced no measurable transform change.")
        if not isinstance(action.get("fcurve_count"), int) or action["fcurve_count"] < 1:
            raise BlenderAnimationError(f"Action {action['name']} has no inspected F-curves.")
        if not isinstance(action.get("keyframe_count"), int) or action["keyframe_count"] < 2:
            raise BlenderAnimationError(f"Action {action['name']} has insufficient keyframes.")
    return {
        "schema_version": "1.0",
        "status": "passed",
        "action_count": len(actions),
        "actions": [{"name": item["name"], "status": item.get("status"), "frame_start": item.get("frame_start"),
                     "frame_end": item.get("frame_end"), "fcurve_count": item["fcurve_count"],
                     "keyframe_count": item["keyframe_count"],
                     "evaluation": item.get("evaluation", {"status": "not_reported"})} for item in actions],
        "limitations": report.get("scope", []),
    }


def run_animation_validation(blend_file: Path, report_path: Path, blender: str = "blender") -> dict[str, Any]:
    script = Path(__file__).resolve().parents[2] / "blender" / "validate_animation.py"
    command = build_animation_validation_command(blender, blend_file, script, report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise BlenderAnimationError(f"Blender action inspection exited with code {completed.returncode}.")
    if not report_path.is_file():
        raise BlenderAnimationError("Blender exited successfully but did not create an animation report.")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BlenderAnimationError(f"Cannot read Blender animation report: {exc}") from exc
    return validate_animation_report(report)

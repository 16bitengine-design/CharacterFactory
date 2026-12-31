"""Launch Blender to apply a phoneme-to-viseme timeline as native actions."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class BlenderLipSyncError(RuntimeError):
    """Blender lip-sync action generation failed."""


def run_lipsync_application(blend_file: Path, timeline: Path, facial_rig: Path,
                            output_blend: Path, report_path: Path,
                            blender: str = "blender", replace_active_action: bool = False) -> dict:
    executable = str(Path(blender)) if Path(blender).is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    input_paths = {blend_file.resolve(), timeline.resolve(), facial_rig.resolve()}
    if output_blend.resolve() in input_paths:
        raise ValueError("Output blend must not overwrite any input file.")
    if report_path.resolve() in input_paths | {output_blend.resolve()}:
        raise ValueError("Report path must be separate from all input and output files.")
    for label, path in (("Blender project", blend_file), ("Timeline", timeline), ("Facial rig", facial_rig)):
        if not path.is_file():
            raise FileNotFoundError(f"{label} not found: {path}")
    script = Path(__file__).resolve().parents[2] / "blender" / "apply_lipsync_timeline.py"
    command = [executable, "--background", str(blend_file.resolve()), "--python", str(script.resolve()),
               "--", "--timeline", str(timeline.resolve()), "--manifest", str(facial_rig.resolve()),
               "--output", str(output_blend.resolve()), "--report", str(report_path.resolve())]
    if replace_active_action:
        command.append("--replace-active-action")
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise BlenderLipSyncError(f"Blender lip-sync action generation exited with code {completed.returncode}.")
    if not output_blend.is_file() or output_blend.stat().st_size == 0:
        raise BlenderLipSyncError("Blender did not save a non-empty lip-sync actor project.")
    if not report_path.is_file():
        raise BlenderLipSyncError("Blender did not create a lip-sync validation report.")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BlenderLipSyncError(f"Cannot read Blender lip-sync report: {exc}") from exc
    if report.get("schema_version") != "1.0" or report.get("status") != "passed":
        raise BlenderLipSyncError("Blender lip-sync report did not pass schema/status validation.")
    actions = report.get("actions")
    if not isinstance(actions, list) or not actions:
        raise BlenderLipSyncError("Blender lip-sync report contains no generated actions.")
    if any(not isinstance(item, dict) or item.get("fcurve_count", 0) < 1 or
           item.get("keyframe_count", 0) < 2 for item in actions):
        raise BlenderLipSyncError("One or more Blender lip-sync actions lack F-curves or keyframes.")
    report.update({"input_blend": str(blend_file.resolve()), "timeline": str(timeline.resolve()),
                   "facial_rig": str(facial_rig.resolve()), "output_blend": str(output_blend.resolve()),
                   "output_size_bytes": output_blend.stat().st_size})
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report

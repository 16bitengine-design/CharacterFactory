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
    # The Blender script prints a report to stdout; a durable JSON sidecar is written
    # by the wrapper to bind the output file and inputs for downstream provenance.
    report = {"schema_version": "1.0", "status": "passed",
              "input_blend": str(blend_file.resolve()), "timeline": str(timeline.resolve()),
              "facial_rig": str(facial_rig.resolve()), "output_blend": str(output_blend.resolve()),
              "output_size_bytes": output_blend.stat().st_size}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report

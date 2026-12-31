"""Run a Blender rigged-GLB export and verify its skin structure."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from character_factory.glb_inspector import inspect_glb, check_requirements


class RigExportError(RuntimeError):
    """Rigged export did not produce a verified skinned GLB."""


def run_rigged_glb_export(
    blend_file: str | Path,
    output_glb: str | Path,
    *,
    blender: str = "blender",
) -> dict[str, Any]:
    blend = Path(blend_file).expanduser().resolve()
    output = Path(output_glb).expanduser().resolve()
    if not blend.is_file():
        raise FileNotFoundError(f"Blender project not found: {blend}")
    candidate = Path(blender)
    executable = str(candidate) if candidate.is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    script = Path(__file__).resolve().parents[2] / "blender" / "export_rigged_glb.py"
    if not script.is_file():
        raise FileNotFoundError(f"Rigged GLB export script not found: {script}")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(executable), "--background", "--python", str(script),
        "--", "--blend", str(blend), "--output", str(output),
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RigExportError(
            "Blender rigged GLB export failed: " + (completed.stderr or completed.stdout)[-4000:]
        )
    report_path = output.with_suffix(".export-report.json")
    if not output.is_file() or output.stat().st_size == 0 or not report_path.is_file():
        raise RigExportError("Blender exited without producing the GLB and export report.")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        inspection = inspect_glb(output)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise RigExportError(f"Could not validate rigged GLB export: {exc}") from exc
    if report.get("status") != "passed":
        raise RigExportError("Blender rigged export report did not pass.")
    missing = check_requirements(inspection, require_skin=True)
    if missing:
        raise RigExportError("Rigged GLB failed structural skin checks: " + " ".join(missing))
    return {
        "glb": str(output),
        "report": str(report_path),
        "blender_report": report,
        "inspection": inspection,
        "status": "structural_skin_export_passed_needs_deformation_review",
    }

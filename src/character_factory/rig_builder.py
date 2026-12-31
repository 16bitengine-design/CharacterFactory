"""Validated launcher for the Blender anatomy rig builder."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from character_factory.rig_spec import validate_rig_spec


def build_rig_command(blender: str, script: Path, spec: Path, output: Path,
                      mesh_name: str = "", armature_name: str = "CharacterFactory_Rig",\n                      generate_weights: bool = False, max_influences: int = 4,\n                      falloff_power: float = 2.0, max_distance: float | None = None) -> list[str]:
    executable = shutil.which(blender) if not Path(blender).exists() else blender
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    return [str(executable), "--background", "--python", str(script),
            "--", "--spec", str(spec.resolve()), "--output", str(output.resolve()),
            "--armature-name", armature_name] + (["--mesh-name", mesh_name] if mesh_name else []) + (\n                ["--generate-weights", "--max-influences", str(max_influences),\n                 "--falloff-power", str(falloff_power)] +\n                (["--max-distance", str(max_distance)] if max_distance is not None else [])\n                if generate_weights else []\n            )


def run_rig_build(spec_path: Path, output_path: Path, blender: str = "blender",
                  mesh_name: str = "", armature_name: str = "CharacterFactory_Rig",\n                  generate_weights: bool = False, max_influences: int = 4,\n                  falloff_power: float = 2.0, max_distance: float | None = None) -> int:
    raw: Any = json.loads(spec_path.read_text(encoding="utf-8"))
    validate_rig_spec(raw)
    script = Path(__file__).resolve().parents[2] / "blender" / "build_rig.py"
    command = build_rig_command(blender, script, spec_path, output_path, mesh_name, armature_name,\n                                generate_weights, max_influences, falloff_power, max_distance)
    return subprocess.run(command, check=False).returncode

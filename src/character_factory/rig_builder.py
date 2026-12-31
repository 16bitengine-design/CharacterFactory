"""Validated launcher for the Blender anatomy rig builder."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from character_factory.rig_spec import validate_rig_spec
from character_factory.mesh_parts import validate_mesh_parts_config


def build_rig_command(
    blender: str, script: Path, spec: Path, output: Path,
    mesh_name: str = "", armature_name: str = "CharacterFactory_Rig",
    generate_weights: bool = False, max_influences: int = 4,
    falloff_power: float = 2.0, max_distance: float | None = None,
    input_glb: Path | None = None, input_blend: Path | None = None,
    allowed_bones: list[str] | None = None, mesh_config: Path | None = None,
    smooth_iterations: int = 0, smooth_factor: float = 0.5,
) -> list[str]:
    candidate = Path(blender)
    executable = str(candidate) if candidate.is_file() else shutil.which(blender)
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    command = [
        str(executable), "--background", "--python", str(script),
        "--", "--spec", str(spec.resolve()), "--output", str(output.resolve()),
        "--armature-name", armature_name,
    ]
    if mesh_name:
        command.extend(["--mesh-name", mesh_name])
    if mesh_config is not None:
        command.extend(["--mesh-config", str(mesh_config.resolve())])
    if input_glb is not None:
        command.extend(["--input-glb", str(input_glb.resolve())])
    if input_blend is not None:
        command.extend(["--input-blend", str(input_blend.resolve())])
    if allowed_bones is not None:
        if not allowed_bones or any(not isinstance(name, str) or not name.strip() for name in allowed_bones):
            raise ValueError("allowed_bones must contain non-empty bone names.")
        command.extend(["--allowed-bones", ",".join(allowed_bones)])
    if smooth_iterations < 0 or not 0.0 <= smooth_factor <= 1.0:
        raise ValueError("Weight smoothing requires non-negative iterations and a factor from 0 to 1.")
    if smooth_iterations and not generate_weights:
        raise ValueError("Weight smoothing requires --generate-weights.")
    if generate_weights:
        command.extend(["--smooth-iterations", str(smooth_iterations), "--smooth-factor", str(smooth_factor),

            "--generate-weights",
            "--max-influences", str(max_influences),
            "--falloff-power", str(falloff_power),
        ])
        if max_distance is not None:
            command.extend(["--max-distance", str(max_distance)])
    return command


def run_rig_build(
    spec_path: Path, output_path: Path, blender: str = "blender",
    mesh_name: str = "", armature_name: str = "CharacterFactory_Rig",
    generate_weights: bool = False, max_influences: int = 4,
    falloff_power: float = 2.0, max_distance: float | None = None,
    input_glb: Path | None = None, input_blend: Path | None = None,
    allowed_bones: list[str] | None = None, mesh_config: Path | None = None,
    smooth_iterations: int = 0, smooth_factor: float = 0.5,
) -> int:
    if input_glb is not None and input_blend is not None:
        raise ValueError("Choose only one source: input_glb or input_blend.")
    if mesh_config is not None and not mesh_config.is_file():
        raise FileNotFoundError(f"Mesh-part config not found: {mesh_config}")
    if mesh_config is not None:
        validate_mesh_parts_config(json.loads(mesh_config.read_text(encoding="utf-8")))
    if mesh_config is not None and input_glb is None and input_blend is None:
        raise ValueError("A mesh-part config requires --input-glb or --input-blend.")
    if mesh_config is not None and mesh_name:
        raise ValueError("Use either --mesh-config or --mesh-name, not both.")
    if mesh_config is not None and allowed_bones is not None:
        raise ValueError("Use per-part allowed_bones in --mesh-config instead of global allowed_bones.")
    for source in (input_glb, input_blend):
        if source is not None and not source.is_file():
            raise FileNotFoundError(f"Blender mesh source not found: {source}")
    raw: Any = json.loads(spec_path.read_text(encoding="utf-8"))
    validate_rig_spec(raw)
    script = Path(__file__).resolve().parents[2] / "blender" / "build_rig.py"
    command = build_rig_command(
        blender, script, spec_path, output_path, mesh_name, armature_name,
        generate_weights, max_influences, falloff_power, max_distance,
        input_glb, input_blend, allowed_bones, mesh_config, smooth_iterations, smooth_factor,
    )
    return subprocess.run(command, check=False).returncode

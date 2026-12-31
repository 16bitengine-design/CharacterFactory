"""Launch Blender in background mode to validate and package an authored actor scene."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def build_command(blender: str, script: Path, spec: Path, output_dir: Path) -> list[str]:
    executable = shutil.which(blender) if not Path(blender).exists() else blender
    if not executable:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    return [
        str(executable), "--background", "--python", str(script), "--",
        "--spec", str(spec.resolve()), "--output-dir", str(output_dir.resolve()),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="character-factory blender-export")
    parser.add_argument("spec", type=Path, help="JSON export specification")
    parser.add_argument("--blender", default="blender", help="Blender executable or full path")
    parser.add_argument("--output-dir", type=Path, default=Path("build/character"))
    args = parser.parse_args(argv)
    if not args.spec.is_file():
        print(f"ERROR: export spec not found: {args.spec}", file=sys.stderr)
        return 2
    script = Path(__file__).resolve().parents[2] / "blender" / "export_character.py"
    try:
        command = build_command(args.blender, script, args.spec, args.output_dir)
        completed = subprocess.run(command, check=False)
    except (FileNotFoundError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())

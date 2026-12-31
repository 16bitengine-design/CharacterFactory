"""Hunyuan3D-compatible image-to-3D HTTP adapter.

The caller supplies a running inference server. Model weights and GPU compute
are never downloaded or provisioned automatically by CharacterFactory.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any

from character_factory.glb_inspector import inspect_glb


class ReconstructionError(RuntimeError):
    """The image-to-3D service failed or returned an invalid asset."""


def reconstruct_image_to_3d(
    image_path: str | Path,
    output_dir: str | Path,
    *,
    server_url: str | None = None,
    model_id: str,
    model_license: str,
    texture: bool = True,
    seed: int = 1234,
    timeout: float = 1800,
    max_image_bytes: int = 20 * 1024 * 1024,
) -> dict[str, Any]:
    """Send one reference image to a Hunyuan3D-compatible /generate endpoint."""
    source = Path(image_path)
    if not source.is_file():
        raise ReconstructionError(f"Reference image not found: {source}")
    if not model_id.strip() or not model_license.strip():
        raise ValueError("Record both --model-id and --model-license; do not omit model provenance.")
    if timeout <= 0 or max_image_bytes <= 0:
        raise ValueError("Timeout and maximum image size must be positive.")
    image_bytes = source.read_bytes()
    if not image_bytes:
        raise ReconstructionError("Reference image is empty.")
    if len(image_bytes) > max_image_bytes:
        raise ReconstructionError(f"Reference image exceeds the {max_image_bytes}-byte limit.")
    # Restrict to common raster inputs accepted by the upstream image pipeline.
    signatures = (
        image_bytes.startswith(bytes.fromhex("89504e470d0a1a0a")),
        image_bytes.startswith(bytes.fromhex("ffd8ff")),
        image_bytes.startswith((b"GIF87a", b"GIF89a")),
        image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP",
    )
    if not any(signatures):
        raise ReconstructionError("Input must be a PNG, JPEG, GIF or WebP raster image.")
    base = (server_url or os.environ.get("CHARACTER_FACTORY_HUNYUAN3D_URL", "http://127.0.0.1:8080")).rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("Reconstruction server URL must start with http:// or https://.")
    payload = {
        "image": base64.b64encode(image_bytes).decode("ascii"),
        "texture": bool(texture),
        "seed": int(seed),
        "type": "glb",
    }
    request = Request(
        base + "/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "model/gltf-binary, application/octet-stream"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            glb_bytes = response.read()
            content_type = response.headers.get("Content-Type", "") if getattr(response, "headers", None) else ""
    except HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise ReconstructionError(f"3D reconstruction server returned HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ReconstructionError(f"Could not reach 3D reconstruction server at {base}: {exc}") from exc
    if not glb_bytes:
        raise ReconstructionError("3D reconstruction server returned an empty response.")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    model_path = output / "reconstructed-character.glb"
    model_path.write_bytes(glb_bytes)
    try:
        report = inspect_glb(model_path)
    except (OSError, ValueError) as exc:
        model_path.unlink(missing_ok=True)
        raise ReconstructionError(f"Reconstruction response is not a valid GLB 2.0 asset: {exc}") from exc
    if report["features"]["meshes"] < 1 or report["features"]["mesh_primitives"] < 1:
        model_path.unlink(missing_ok=True)
        raise ReconstructionError("Reconstruction GLB contains no mesh primitives.")
    features = report["features"]
    manifest = {
        "schema_version": "1.0",
        "stage": "image_to_3d_reconstruction",
        "status": "geometry_generated_needs_review",
        "source_image": str(source),
        "model": {
            "provider": "Hunyuan3D-compatible HTTP API",
            "model_id": model_id,
            "license_reference": model_license,
            "license_status": "review_required",
            "commercial_use_authorized": None,
        },
        "generation": {"server_url": base, "texture_requested": bool(texture), "seed": int(seed)},
        "output": {"glb": str(model_path), "content_type": content_type, "file_bytes": len(glb_bytes)},
        "inspection": report,
        "actor_readiness": {
            "mesh_geometry": True,
            "rigged": features["skins"] > 0 and features["skinned_nodes"] > 0,
            "animated": features["animations"] > 0,
            "facial_morph_targets": features["morph_targets_total"] > 0,
            "ready_for_animation": False,
        },
        "limitations": [
            "Image-to-3D output is a generated static asset unless the inspection explicitly finds actor features.",
            "A single image cannot reveal hidden anatomy reliably; generated backside geometry must be reviewed.",
            "Topology, proportions, material quality, and character identity require visual review.",
            "No skeleton, skin weights, facial controls, visemes, motion library, or audio lip-sync are generated by this adapter.",
            "Model and dataset licenses must be reviewed before commercial or public production use.",
            "GLB inspection is structural and does not prove mesh quality or successful playback in Blender.",
        ],
        "next_stage": "Blender mesh cleanup, anatomy-specific rigging, skinning and deformation validation",
    }
    manifest_path = output / "reconstruction-report.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"model": str(model_path), "manifest": str(manifest_path), "status": manifest["status"], "inspection": report}


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(prog="character-factory reconstruct-3d")
    parser.add_argument("image", type=Path, help="Approved character concept or reference image")
    parser.add_argument("--output-dir", type=Path, default=Path("build/reconstruction"))
    parser.add_argument("--server-url", help="Hunyuan3D API server URL")
    parser.add_argument("--model-id", required=True, help="Exact model/checkpoint identifier used by the server")
    parser.add_argument("--model-license", required=True, help="License name or URL supplied by the model operator")
    parser.add_argument("--no-texture", action="store_true", help="Request geometry without texture generation")
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--timeout", type=float, default=1800)
    args = parser.parse_args(argv)
    try:
        result = reconstruct_image_to_3d(
            args.image, args.output_dir, server_url=args.server_url,
            model_id=args.model_id, model_license=args.model_license,
            texture=not args.no_texture, seed=args.seed, timeout=args.timeout,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, ReconstructionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

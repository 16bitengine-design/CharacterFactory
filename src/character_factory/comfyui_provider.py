"""ComfyUI image generation adapter using its documented HTTP queue/history/view API.

The user supplies an API-format workflow exported from ComfyUI. No model,
checkpoint, custom node or paid service is bundled or implied.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from character_factory.prompt_preview import build_prompt_preview


class ComfyUIError(RuntimeError):
    pass


def _json_request(url: str, payload: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST" if data else "GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise ComfyUIError(f"ComfyUI HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ComfyUIError(f"ComfyUI request failed at {url}: {exc}") from exc
    if not isinstance(result, dict):
        raise ComfyUIError("ComfyUI returned an unexpected non-object response.")
    return result


def _image_outputs(history_item: dict[str, Any]) -> list[dict[str, str]]:
    outputs = history_item.get("outputs", {})
    images: list[dict[str, str]] = []
    if not isinstance(outputs, dict):
        return images
    for node_id, node_output in outputs.items():
        if not isinstance(node_output, dict):
            continue
        for image in node_output.get("images", []):
            if isinstance(image, dict) and all(isinstance(image.get(k), str) for k in ("filename", "subfolder", "type")):
                images.append({
                    "node_id": str(node_id),
                    "filename": image["filename"],
                    "subfolder": image["subfolder"],
                    "type": image["type"],
                })
    return images


def generate_concept(
    prompt: str,
    workflow_path: str | Path,
    output_dir: str | Path,
    prompt_node_id: str,
    negative_prompt_node_id: str | None = None,
    server_url: str | None = None,
    timeout: float = 600,
    poll_interval: float = 2,
) -> dict[str, Any]:
    """Run one ComfyUI workflow and save all images exposed by its output nodes."""
    if not prompt.strip():
        raise ValueError("Character prompt must not be empty.")
    if timeout <= 0 or poll_interval <= 0:
        raise ValueError("Timeout and poll interval must be positive.")
    base = (server_url or os.environ.get("CHARACTER_FACTORY_COMFYUI_URL", "http://127.0.0.1:8188")).rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("ComfyUI URL must start with http:// or https://.")
    try:
        workflow = json.loads(Path(workflow_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ComfyUIError(f"Could not read ComfyUI API workflow: {exc}") from exc
    if not isinstance(workflow, dict):
        raise ComfyUIError("ComfyUI workflow must be a JSON object exported in API format.")
    workflow = json.loads(json.dumps(workflow))
    positive = workflow.get(str(prompt_node_id))
    if not isinstance(positive, dict) or not isinstance(positive.get("inputs"), dict) or "text" not in positive["inputs"]:
        raise ComfyUIError(f"Prompt node {prompt_node_id!r} must exist and expose inputs.text.")
    # The instruction wrapper protects exact character identity without inventing details.
    positive["inputs"]["text"] = (
        "Create a single high-quality character concept image based faithfully on this description. "
        "Preserve every specified feature and do not add conflicting anatomy or accessories. "
        "Show the complete character clearly, with a readable silhouette, cinematic studio lighting, "
        "professional 3D animated-film concept quality, and a simple neutral background.\n\n"
        "USER CHARACTER DESCRIPTION:\n" + prompt.strip()
    )
    if negative_prompt_node_id:
        negative = workflow.get(str(negative_prompt_node_id))
        if not isinstance(negative, dict) or not isinstance(negative.get("inputs"), dict) or "text" not in negative["inputs"]:
            raise ComfyUIError(f"Negative prompt node {negative_prompt_node_id!r} must expose inputs.text.")
        negative["inputs"]["text"] = (
            "missing limbs, extra limbs, duplicated body parts, cropped character, multiple characters, "
            "text, watermark, logo, inconsistent design, malformed anatomy"
        )
    queued = _json_request(base + "/prompt", {"prompt": workflow})
    prompt_id = queued.get("prompt_id")
    if not isinstance(prompt_id, str) or not prompt_id:
        raise ComfyUIError("ComfyUI did not return a prompt_id: " + json.dumps(queued)[:1000])
    deadline = time.monotonic() + timeout
    history_item: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        history = _json_request(base + "/history/" + prompt_id)
        candidate = history.get(prompt_id)
        if isinstance(candidate, dict):
            status = candidate.get("status", {})
            if isinstance(status, dict) and status.get("status_str") == "error":
                raise ComfyUIError("ComfyUI workflow failed: " + json.dumps(status)[:2000])
            if _image_outputs(candidate):
                history_item = candidate
                break
            if isinstance(status, dict) and status.get("completed") is True:
                history_item = candidate
                break
        time.sleep(poll_interval)
    if history_item is None:
        raise ComfyUIError(f"Timed out waiting for ComfyUI job {prompt_id}.")
    images = _image_outputs(history_item)
    if not images:
        raise ComfyUIError(f"ComfyUI job {prompt_id} completed without image outputs.")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for index, item in enumerate(images, start=1):
        query = urlencode({key: item[key] for key in ("filename", "subfolder", "type")})
        request = Request(base + "/view?" + query)
        try:
            with urlopen(request, timeout=60) as response:
                data = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise ComfyUIError(f"Could not retrieve generated image {item['filename']}: {exc}") from exc
        if not data:
            raise ComfyUIError(f"ComfyUI returned an empty image: {item['filename']}")
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(item["filename"]).name).strip(".-") or f"concept-{index}.png"
        destination = output / f"{index:02d}-{safe_name}"
        destination.write_bytes(data)
        saved.append(str(destination))
    preview = build_prompt_preview(prompt)
    preview["output_status"] = "concept_image_generated"
    preview["generation"] = {
        "provider": "ComfyUI",
        "prompt_id": prompt_id,
        "server_url": base,
        "workflow_file": str(workflow_path),
        "images": saved,
        "note": "Concept image generated by the configured local/remote ComfyUI workflow. 3D reconstruction and rigging are separate stages."
    }
    manifest_path = output / "character-design-preview.json"
    manifest_path.write_text(json.dumps(preview, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"prompt_id": prompt_id, "images": saved, "manifest": str(manifest_path), "output_status": preview["output_status"]}


def _upload_reference_image(base: str, image_path: str | Path) -> str:
    """Upload a local image to ComfyUI input storage and return its LoadImage name."""
    path = Path(image_path)
    if not path.is_file():
        raise ComfyUIError(f"Reference image not found: {path}")
    content = path.read_bytes()
    if not content:
        raise ComfyUIError(f"Reference image is empty: {path}")
    boundary = "----CharacterFactoryBoundary7MA4YWxkTrZu0gW"
    filename = re.sub(r"[^A-Za-z0-9._-]+", "-", path.name) or "reference.png"
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode(),
        content,
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    request = Request(
        base + "/upload/image",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ComfyUIError(f"Could not upload reference image to ComfyUI: {exc}") from exc
    if not isinstance(result, dict) or not isinstance(result.get("name"), str):
        raise ComfyUIError("ComfyUI image upload did not return a usable image name.")
    subfolder = result.get("subfolder", "")
    if subfolder and not isinstance(subfolder, str):
        raise ComfyUIError("ComfyUI returned an invalid image subfolder.")
    return f"{subfolder}/{result['name']}" if subfolder else result["name"]


def generate_turnaround(
    prompt: str,
    reference_image: str | Path,
    workflow_path: str | Path,
    output_dir: str | Path,
    prompt_node_id: str,
    image_node_id: str,
    negative_prompt_node_id: str | None = None,
    server_url: str | None = None,
    views: tuple[str, ...] = ("front", "left_side", "back", "three_quarter"),
    timeout: float = 600,
    poll_interval: float = 2,
) -> dict[str, Any]:
    """Generate image-conditioned character views from one approved concept image.

    Identity consistency is encouraged by passing the same uploaded reference to
    every view, but remains model/workflow dependent and must be reviewed.
    """
    if not prompt.strip():
        raise ValueError("Character prompt must not be empty.")
    if not views or any(view not in {"front", "left_side", "right_side", "back", "three_quarter", "detail"} for view in views):
        raise ValueError("Views must be selected from front, left_side, right_side, back, three_quarter, detail.")
    if timeout <= 0 or poll_interval <= 0:
        raise ValueError("Timeout and poll interval must be positive.")
    base = (server_url or os.environ.get("CHARACTER_FACTORY_COMFYUI_URL", "http://127.0.0.1:8188")).rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("ComfyUI URL must start with http:// or https://.")
    try:
        template = json.loads(Path(workflow_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ComfyUIError(f"Could not read ComfyUI API workflow: {exc}") from exc
    if not isinstance(template, dict):
        raise ComfyUIError("ComfyUI workflow must be a JSON object exported in API format.")
    prompt_node = template.get(str(prompt_node_id))
    image_node = template.get(str(image_node_id))
    if not isinstance(prompt_node, dict) or not isinstance(prompt_node.get("inputs"), dict) or "text" not in prompt_node["inputs"]:
        raise ComfyUIError(f"Prompt node {prompt_node_id!r} must expose inputs.text.")
    if not isinstance(image_node, dict) or not isinstance(image_node.get("inputs"), dict) or "image" not in image_node["inputs"]:
        raise ComfyUIError(f"Image node {image_node_id!r} must expose inputs.image (normally LoadImage).")
    if negative_prompt_node_id:
        negative = template.get(str(negative_prompt_node_id))
        if not isinstance(negative, dict) or not isinstance(negative.get("inputs"), dict) or "text" not in negative["inputs"]:
            raise ComfyUIError(f"Negative prompt node {negative_prompt_node_id!r} must expose inputs.text.")
    uploaded_name = _upload_reference_image(base, reference_image)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, str]] = []
    for view in views:
        workflow = json.loads(json.dumps(template))
        workflow[str(image_node_id)]["inputs"]["image"] = uploaded_name
        workflow[str(prompt_node_id)]["inputs"]["text"] = (
            "Recreate the exact same character shown in the supplied reference image. "
            "Preserve identity, anatomy, proportions, silhouette, colours, materials, markings, "
            "clothing, accessories and every distinctive feature. Do not redesign or embellish. "
            f"Render a clear full-character {view.replace('_', ' ')} view on the same neutral studio background. "
            "Maintain a consistent orthographic-style character reference presentation.\n\n"
            "CHARACTER DESCRIPTION:\n" + prompt.strip()
        )
        if negative_prompt_node_id:
            workflow[str(negative_prompt_node_id)]["inputs"]["text"] = (
                "different character, changed anatomy, changed proportions, missing features, "
                "extra limbs, duplicated parts, inconsistent colours, cropped body, multiple characters, text, watermark"
            )
        queued = _json_request(base + "/prompt", {"prompt": workflow})
        prompt_id = queued.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id:
            raise ComfyUIError(f"ComfyUI did not queue the {view} view: {json.dumps(queued)[:1000]}")
        deadline = time.monotonic() + timeout
        history_item = None
        while time.monotonic() < deadline:
            history = _json_request(base + "/history/" + prompt_id)
            candidate = history.get(prompt_id)
            if isinstance(candidate, dict):
                status = candidate.get("status", {})
                if isinstance(status, dict) and status.get("status_str") == "error":
                    raise ComfyUIError(f"ComfyUI {view} view failed: {json.dumps(status)[:2000]}")
                if _image_outputs(candidate):
                    history_item = candidate
                    break
                if isinstance(status, dict) and status.get("completed") is True:
                    history_item = candidate
                    break
            time.sleep(poll_interval)
        if history_item is None:
            raise ComfyUIError(f"Timed out waiting for ComfyUI {view} view ({prompt_id}).")
        images = _image_outputs(history_item)
        if not images:
            raise ComfyUIError(f"ComfyUI completed {view} view without an image.")
        item = images[0]
        query = urlencode({key: item[key] for key in ("filename", "subfolder", "type")})
        try:
            with urlopen(Request(base + "/view?" + query), timeout=60) as response:
                data = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise ComfyUIError(f"Could not retrieve {view} view: {exc}") from exc
        if not data:
            raise ComfyUIError(f"ComfyUI returned an empty {view} image.")
        suffix = Path(item["filename"]).suffix or ".png"
        destination = output / f"{len(results) + 1:02d}-{view}{suffix}"
        destination.write_bytes(data)
        results.append({"view": view, "image": str(destination), "prompt_id": prompt_id})
    manifest = build_prompt_preview(prompt)
    manifest["output_status"] = "turnaround_views_generated"
    manifest["generation"] = {
        "provider": "ComfyUI",
        "reference_image": str(reference_image),
        "uploaded_reference": uploaded_name,
        "workflow_file": str(workflow_path),
        "views": results,
        "identity_consistency": "reference-conditioned; must be visually reviewed; not guaranteed by the model",
        "next_stage": "approve views and run image-to-3D reconstruction"
    }
    manifest_path = output / "character-turnaround.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
    return {"views": results, "manifest": str(manifest_path), "output_status": manifest["output_status"]}

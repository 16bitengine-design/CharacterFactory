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

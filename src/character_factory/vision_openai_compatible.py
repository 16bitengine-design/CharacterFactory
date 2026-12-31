"""Built-in multi-image vision adapter for OpenAI-compatible chat APIs.

Works with hosted APIs and local servers that implement the chat-completions
image URL format. Credentials and endpoint are supplied only through env vars.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from character_factory.semantic_analysis import SemanticAnalysisError


SYSTEM_PROMPT = """You are a careful character-reference analyst. Inspect ALL supplied
views as one character, not separate designs. Return JSON only:
{"observations":[{"feature":"...","value":"...","evidence_type":"observed|inferred|unknown",
"confidence":0.0,"source_reference_ids":["ref-0001"],"scope":"identity_invariant|view_dependent",
"uncertainty":"..."}]}.
Use identity_invariant only for stable properties that should remain true across
views (species/body plan/limb count/eye count/core proportions). Use view_dependent
for camera-side visibility, pose, occlusion, lighting, visible markings and
perspective. Attribute each claim only to images that actually support it.
Never infer hidden anatomy as fact. Mark unseen/ambiguous features unknown with
confidence 0. Use inferred for plausible but not directly visible geometry and
explain the uncertainty. Do not invent a species, limb, accessory, colour or
feature to fill gaps. Prefer specific, concise observations. If views conflict,
report the alternatives as separate observations attributed to their respective
source images; do not silently reconcile them."""


class OpenAICompatibleVisionProvider:
    """Multi-image vision provider for OpenAI-compatible chat-completions APIs."""

    name = "openai-compatible"

    def __init__(self) -> None:
        self.base_url = os.environ.get("CHARACTER_FACTORY_VISION_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = os.environ.get("CHARACTER_FACTORY_VISION_MODEL", "").strip()
        self.api_key = os.environ.get("CHARACTER_FACTORY_VISION_API_KEY", "").strip()
        self.timeout = float(os.environ.get("CHARACTER_FACTORY_VISION_TIMEOUT", "120"))
        self.max_image_bytes = int(os.environ.get("CHARACTER_FACTORY_VISION_MAX_IMAGE_BYTES", str(15 * 1024 * 1024)))

    def _image_part(self, brief: dict[str, Any], reference: dict[str, Any]) -> dict[str, Any]:
        workspace = Path(brief.get("workspace", ".")).resolve()
        relative = reference.get("workspace_path")
        if not isinstance(relative, str) or not relative:
            raise SemanticAnalysisError(f"Reference {reference.get('reference_id')} has no workspace_path.")
        path = (workspace / relative).resolve()
        if workspace not in path.parents:
            raise SemanticAnalysisError(f"Reference image path escapes workspace: {relative}")
        if not path.is_file():
            raise SemanticAnalysisError(f"Reference image is missing: {relative}")
        size = path.stat().st_size
        if size <= 0 or size > self.max_image_bytes:
            raise SemanticAnalysisError(f"Reference image size is invalid or exceeds limit ({self.max_image_bytes} bytes): {relative}")
        mime, _ = mimetypes.guess_type(path.name)
        if not mime or not mime.startswith("image/") or mime == "image/svg+xml":
            raise SemanticAnalysisError(f"Unsupported semantic image type for vision provider: {relative}")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        label = f"Reference {reference.get('reference_id')} | view={reference.get('view_label', 'unspecified')} | file={path.name}"
        return {
            "type": "image_url",
            "image_url": {"url": f"data:{mime};base64,{encoded}", "detail": "high"},
            "_label": label,
        }

    def analyze(self, brief: dict[str, Any]) -> dict[str, Any]:
        if not self.model:
            raise SemanticAnalysisError("Set CHARACTER_FACTORY_VISION_MODEL to a vision-capable model name.")
        references = brief.get("references")
        if not isinstance(references, list) or not references:
            raise SemanticAnalysisError("Reference brief has no images to analyze.")
        if not isinstance(brief.get("workspace"), str):
            raise SemanticAnalysisError("Reference brief must include workspace before semantic analysis.")
        parts = []
        labels = []
        for reference in references:
            if not isinstance(reference, dict):
                raise SemanticAnalysisError("Reference entries must be objects.")
            image_part = self._image_part(brief, reference)
            labels.append(image_part.pop("_label"))
            parts.append(image_part)
        user_content = [{
            "type": "text",
            "text": "Analyze these views together as one character. Preserve the reference IDs exactly.\n"
                    + "\n".join(labels)
                    + "\nCharacter ID: " + str(brief.get("character_id", "unspecified")),
        }, *parts]
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        url = self.base_url + "/chat/completions"
        request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                response_data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read(2000).decode("utf-8", errors="replace")
            raise SemanticAnalysisError(f"Vision API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise SemanticAnalysisError(f"Could not reach vision API at {url}: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SemanticAnalysisError(f"Vision API returned invalid JSON: {exc}") from exc
        try:
            content = response_data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SemanticAnalysisError("Vision API response is missing choices[0].message.content.") from exc
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        if not isinstance(content, str):
            raise SemanticAnalysisError("Vision API message content must be text or text-content parts.")
        content = re.sub(r"^\s*\x60{3}(?:json)?\s*|\s*\x60{3}\s*$", "", content, flags=re.IGNORECASE)
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise SemanticAnalysisError(f"Vision model did not return valid JSON: {exc}") from exc
        if not isinstance(result, dict):
            raise SemanticAnalysisError("Vision model result must be a JSON object.")
        return result


def create_provider() -> OpenAICompatibleVisionProvider:
    return OpenAICompatibleVisionProvider()

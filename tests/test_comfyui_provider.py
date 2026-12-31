import json
from pathlib import Path

import pytest

from character_factory.comfyui_provider import ComfyUIError, generate_concept


def _workflow(path):
    path.write_text(json.dumps({
        "10": {"class_type": "CLIPTextEncode", "inputs": {"text": "old positive"}},
        "11": {"class_type": "CLIPTextEncode", "inputs": {"text": "old negative"}},
        "12": {"class_type": "SaveImage", "inputs": {"filename_prefix": "test"}}
    }))
    return path


def test_generate_concept_submits_prompt_and_saves_returned_image(monkeypatch, tmp_path):
    workflow = _workflow(tmp_path / "workflow.json")
    calls = []
    class Response:
        def __init__(self, data): self.data = data
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self): return self.data

    def fake_urlopen(request, timeout=30):
        calls.append(request.full_url)
        if request.full_url.endswith("/prompt"):
            payload = json.loads(request.data)
            assert "mysterious fox" in payload["prompt"]["10"]["inputs"]["text"]
            assert "missing limbs" in payload["prompt"]["11"]["inputs"]["text"]
            return Response(b'{"prompt_id":"job-123"}')
        if request.full_url.endswith("/history/job-123"):
            return Response(json.dumps({"job-123": {"outputs": {"12": {"images": [
                {"filename": "fox.png", "subfolder": "", "type": "output"}
            ]}}}}).encode())
        if "/view?" in request.full_url:
            return Response(b"fake-png")
        raise AssertionError(request.full_url)

    monkeypatch.setattr("character_factory.comfyui_provider.urlopen", fake_urlopen)
    result = generate_concept(
        "A mysterious fox", workflow, tmp_path / "out", "10", "11",
        server_url="http://localhost:8188", poll_interval=0.001
    )
    assert Path(result["images"][0]).read_bytes() == b"fake-png"
    manifest = json.loads(Path(result["manifest"]).read_text())
    assert manifest["output_status"] == "concept_image_generated"
    assert "A mysterious fox" == manifest["input"]["prompt"]


def test_generate_concept_rejects_missing_prompt_node(tmp_path):
    workflow = _workflow(tmp_path / "workflow.json")
    with pytest.raises(ComfyUIError, match="Prompt node"):
        generate_concept("Fox", workflow, tmp_path / "out", "missing")


def test_generate_concept_rejects_invalid_server_scheme(tmp_path):
    workflow = _workflow(tmp_path / "workflow.json")
    with pytest.raises(ValueError, match="http"):
        generate_concept("Fox", workflow, tmp_path / "out", "10", server_url="file:///tmp")


def test_generate_concept_requires_workflow(tmp_path):
    with pytest.raises(ComfyUIError, match="Could not read"):
        generate_concept("Fox", tmp_path / "missing.json", tmp_path / "out", "10")


def test_generate_turnaround_uploads_reference_and_generates_requested_views(monkeypatch, tmp_path):
    from character_factory.comfyui_provider import generate_turnaround

    workflow = _workflow(tmp_path / "turnaround.json")
    workflow_data = json.loads(workflow.read_text())
    workflow_data["13"] = {"class_type": "LoadImage", "inputs": {"image": "placeholder.png"}}
    workflow.write_text(json.dumps(workflow_data))
    reference = tmp_path / "approved.png"
    reference.write_bytes(b"reference-bytes")

    class Response:
        def __init__(self, data): self.data = data
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self): return self.data

    uploads = []
    def fake_urlopen(request, timeout=30):
        if request.full_url.endswith("/upload/image"):
            uploads.append(request.data)
            return Response(b'{"name":"approved.png","subfolder":"character_factory"}')
        if "/view?" in request.full_url:
            return Response(b"view-image")
        raise AssertionError(request.full_url)

    prompts = []
    def fake_json_request(url, payload=None, timeout=30):
        if url.endswith("/prompt"):
            prompts.append(payload["prompt"])
            return {"prompt_id": f"job-{len(prompts)}"}
        if "/history/" in url:
            job = url.rsplit("/", 1)[-1]
            return {job: {"outputs": {"12": {"images": [
                {"filename": f"{job}.png", "subfolder": "", "type": "output"}
            ]}}}}
        raise AssertionError(url)

    monkeypatch.setattr("character_factory.comfyui_provider.urlopen", fake_urlopen)
    monkeypatch.setattr("character_factory.comfyui_provider._json_request", fake_json_request)
    result = generate_turnaround(
        "A copper mechanical fox", reference, workflow, tmp_path / "turnaround-out",
        "10", "13", server_url="http://localhost:8188",
        views=("front", "left_side"), poll_interval=0.001
    )
    assert len(uploads) == 1
    assert len(result["views"]) == 2
    assert "front view" in prompts[0]["10"]["inputs"]["text"]
    assert "left side view" in prompts[1]["10"]["inputs"]["text"]
    assert prompts[0]["13"]["inputs"]["image"] == "character_factory/approved.png"
    manifest = json.loads(Path(result["manifest"]).read_text())
    assert manifest["output_status"] == "turnaround_views_generated"
    assert manifest["generation"]["identity_consistency"].startswith("reference-conditioned")


def test_generate_turnaround_rejects_missing_load_image_node(tmp_path):
    from character_factory.comfyui_provider import generate_turnaround
    workflow = _workflow(tmp_path / "turnaround.json")
    reference = tmp_path / "approved.png"
    reference.write_bytes(b"reference")
    with pytest.raises(ComfyUIError, match="Image node"):
        generate_turnaround("Fox", reference, workflow, tmp_path / "out", "10", "missing")

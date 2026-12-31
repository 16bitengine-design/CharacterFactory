import base64
import json
import struct
from pathlib import Path

import pytest

from character_factory.hunyuan3d_provider import ReconstructionError, reconstruct_image_to_3d


def make_glb(document):
    payload = json.dumps(document, separators=(",", ":")).encode()
    payload += b" " * ((4 - len(payload) % 4) % 4)
    total = 12 + 8 + len(payload)
    return struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(payload), 0x4E4F534A) + payload


class Response:
    def __init__(self, data):
        self.data = data
        self.headers = {"Content-Type": "model/gltf-binary"}
    def __enter__(self): return self
    def __exit__(self, *args): return None
    def read(self): return self.data


def test_reconstruct_posts_image_and_saves_inspected_glb(monkeypatch, tmp_path):
    image = tmp_path / "fox.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"pixels")
    glb = make_glb({
        "asset": {"version": "2.0"},
        "nodes": [{"name": "GeneratedCharacter", "mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
    })
    captured = {}
    def fake_urlopen(request, timeout=30):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        return Response(glb)
    monkeypatch.setattr("character_factory.hunyuan3d_provider.urlopen", fake_urlopen)
    result = reconstruct_image_to_3d(
        image, tmp_path / "out", server_url="http://localhost:8080",
        model_id="test-model", model_license="test-license"
    )
    assert captured["url"] == "http://localhost:8080/generate"
    assert base64.b64decode(captured["payload"]["image"]).startswith(b"\x89PNG")
    assert captured["payload"]["texture"] is True
    assert Path(result["model"]).read_bytes() == glb
    manifest = json.loads(Path(result["manifest"]).read_text())
    assert manifest["status"] == "geometry_generated_needs_review"
    assert manifest["actor_readiness"]["mesh_geometry"] is True
    assert manifest["actor_readiness"]["ready_for_animation"] is False
    assert manifest["model"]["license_status"] == "review_required"


def test_reconstruct_rejects_non_raster_input(tmp_path):
    source = tmp_path / "model.obj"
    source.write_text("v 0 0 0")
    with pytest.raises(ReconstructionError, match="PNG, JPEG"):
        reconstruct_image_to_3d(source, tmp_path / "out", model_id="m", model_license="license")


def test_reconstruct_requires_model_license_provenance(tmp_path):
    source = tmp_path / "image.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"pixels")
    with pytest.raises(ValueError, match="model-id"):
        reconstruct_image_to_3d(source, tmp_path / "out", model_id="", model_license="license")


def test_reconstruct_rejects_invalid_glb_response(monkeypatch, tmp_path):
    source = tmp_path / "image.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"pixels")
    monkeypatch.setattr(
        "character_factory.hunyuan3d_provider.urlopen",
        lambda request, timeout=30: Response(b"not a glb")
    )
    with pytest.raises(ReconstructionError, match="valid GLB"):
        reconstruct_image_to_3d(source, tmp_path / "out", model_id="m", model_license="license")
    assert not (tmp_path / "out" / "reconstructed-character.glb").exists()


def test_reconstruct_rejects_empty_mesh(monkeypatch, tmp_path):
    source = tmp_path / "image.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"pixels")
    empty = make_glb({"asset": {"version": "2.0"}})
    monkeypatch.setattr(
        "character_factory.hunyuan3d_provider.urlopen",
        lambda request, timeout=30: Response(empty)
    )
    with pytest.raises(ReconstructionError, match="no mesh primitives"):
        reconstruct_image_to_3d(source, tmp_path / "out", model_id="m", model_license="license")

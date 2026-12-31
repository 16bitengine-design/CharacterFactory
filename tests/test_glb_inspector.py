import json
import struct

import pytest

from character_factory.glb_inspector import (
    GlbInspectionError,
    check_requirements,
    inspect_glb,
)

def make_glb(tmp_path, document):
    encoded = json.dumps(document, separators=(",", ":")).encode()
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    total = 12 + 8 + len(encoded)
    path = tmp_path / "actor.glb"
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, total)
                     + struct.pack("<II", len(encoded), 0x4E4F534A) + encoded)
    return path


def test_inspects_actor_features(tmp_path):
    path = make_glb(tmp_path, {
        "asset": {"version": "2.0"},
        "nodes": [{"name": "Root"}, {"name": "Pelvis"}],
        "meshes": [{"primitives": [{"targets": [{}, {}]}]}],
        "materials": [{"name": "Paint"}],
        "skins": [{"joints": [0, 1]}],
        "animations": [{"samplers": [], "channels": []}],
    })
    report = inspect_glb(path)
    assert report["valid_glb2_container"]
    assert report["features"]["skin_joints_total"] == 2
    assert report["features"]["morph_targets_total"] == 2
    assert report["node_names"] == ["Root", "Pelvis"]
    assert check_requirements(
        report, require_skin=True, require_animation=True,
        require_morph_targets=True, require_materials=True,
    ) == []


def test_reports_missing_actor_features(tmp_path):
    report = inspect_glb(make_glb(tmp_path, {"asset": {"version": "2.0"}}))
    assert check_requirements(
        report, require_skin=True, require_animation=True,
        require_morph_targets=True, require_materials=True,
    ) == [
        "No skin/skeleton found.",
        "No animation clips found.",
        "No morph targets found.",
        "No materials found.",
    ]


@pytest.mark.parametrize("payload, message", [
    (b"not a glb", "too small"),
    (struct.pack("<III", 0, 2, 20) + b"12345678", "magic"),
    (struct.pack("<III", 0x46546C67, 1, 20) + b"12345678", "version"),
])
def test_rejects_invalid_header(tmp_path, payload, message):
    path = tmp_path / "bad.glb"
    path.write_bytes(payload)
    with pytest.raises(GlbInspectionError, match=message):
        inspect_glb(path)


def test_rejects_declared_length_mismatch(tmp_path):
    path = make_glb(tmp_path, {"asset": {"version": "2.0"}})
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(GlbInspectionError, match="length header"):
        inspect_glb(path)

import json
import pytest
from character_factory.prompt_preview import build_prompt_preview, write_prompt_preview

PROMPT = ("Create a mysterious mechanical fox with six articulated tail segments, "
          "glowing turquoise eyes, a brass muzzle, and a small notch in its left ear. "
          "It should look cinematic, original and suitable for a 3D animated film.")

def test_preview_preserves_prompt_and_classifies_anatomy():
    result = build_prompt_preview(PROMPT)
    assert result["input"]["prompt"] == PROMPT
    assert result["design_specification"]["anatomy"]["type"] == "quadruped"
    assert result["output_status"] == "prompt_preview_only"
    assert result["pipeline_plan"][1]["status"] == "provider_required"

def test_preview_rejects_empty_prompt():
    with pytest.raises(ValueError, match="non-empty"):
        build_prompt_preview(" ")

def test_preview_accepts_custom_id_and_abstract_anatomy():
    result = build_prompt_preview("A floating crystal creature", "crystal-being")
    assert result["character_id"] == "crystal-being"
    assert result["design_specification"]["anatomy"]["type"] == "abstract"

def test_write_preview_creates_json(tmp_path):
    output = tmp_path / "design" / "preview.json"
    result = write_prompt_preview(PROMPT, output)
    assert json.loads(output.read_text())["input"]["prompt"] == PROMPT
    assert result["output_path"] == str(output)

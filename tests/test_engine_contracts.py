from pathlib import Path
import pytest
from character_factory.engines.contracts import Stage, StageResult, StageStatus, verify_result
from character_factory.anatomy import get_profile

def test_success_requires_existing_outputs(tmp_path: Path):
    missing = tmp_path / "missing.glb"
    result = StageResult(Stage.EXPORT, StageStatus.SUCCEEDED, "test", "1", (missing,))
    with pytest.raises(ValueError, match="outputs are missing"):
        verify_result(result)

def test_success_with_existing_output_passes(tmp_path: Path):
    output = tmp_path / "actor.glb"
    output.write_bytes(b"placeholder-test-file")
    result = StageResult(Stage.EXPORT, StageStatus.SUCCEEDED, "test", "1", (output,))
    verify_result(result)

def test_anatomy_profiles_are_not_humanoid_only():
    assert get_profile("quadruped").supports_quadruped_locomotion
    assert get_profile("avian").supports_wings
    assert get_profile("serpentine").supports_tail
    assert get_profile("mechanical").supports_custom_appendages

def test_unknown_anatomy_is_actionable():
    with pytest.raises(ValueError, match="Unknown anatomy profile"):
        get_profile("unknown-creature")

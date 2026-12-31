import pytest

from character_factory.motion_grammar import MotionGrammarError, synthesize_motion_manifest
from character_factory.motion_authoring import validate_motion_authoring


def _grammar():
    return {
        "schema_version": "1.0", "character_id": "creature-01",
        "anatomy_type": "quadruped",
        "roles": {
            "tail": {"bone": "tail.base", "channel": "rotation_euler", "axis": 2,
                     "amplitude": 0.35, "phase": 0.0},
            "ear": {"bone": "ear.L", "channel": "rotation_euler", "axis": 1,
                    "amplitude": 0.2, "phase": 1.57},
        },
        "intents": [{
            "id": "alert", "action_name": "Alert", "category": "expression",
            "pattern": "pulse", "roles": ["ear"], "duration_frames": 16, "samples": 5,
        }, {
            "id": "tail-cycle", "action_name": "TailCycle", "category": "gesture",
            "pattern": "oscillate", "roles": ["tail"], "duration_frames": 24,
            "samples": 9, "cycles": 1, "loop": True,
        }],
    }


def test_synthesizes_deterministic_explicit_bone_keyframes():
    result = synthesize_motion_manifest(_grammar(), "creature-01")
    assert result["generation"]["method"] == "deterministic_semantic_role_grammar"
    assert result["clips"][0]["frames"][0]["bones"]["ear.L"]["rotation_euler"] == [0.0, 0.0, 0.0]
    assert len(result["clips"][1]["frames"]) == 9
    assert result["clips"][1]["frames"][0]["bones"]["tail.base"]["rotation_euler"] == pytest.approx(
        result["clips"][1]["frames"][-1]["bones"]["tail.base"]["rotation_euler"]
    )


def test_rejects_implicit_or_unknown_bone_roles():
    data = _grammar()
    data["intents"][0]["roles"] = ["head"]
    with pytest.raises(MotionGrammarError, match="known semantic bone roles"):
        synthesize_motion_manifest(data)


def test_rejects_duplicate_role_channel_axis_mapping():
    data = _grammar()
    data["roles"]["tail_copy"] = dict(data["roles"]["tail"])
    with pytest.raises(MotionGrammarError, match="same bone/channel/axis"):
        synthesize_motion_manifest(data)


def test_rejects_non_integer_loop_cycles():
    data = _grammar()
    data["intents"][1]["cycles"] = 1.5
    with pytest.raises(MotionGrammarError, match="integer cycle"):
        synthesize_motion_manifest(data)


def test_rejects_character_identity_mismatch():
    with pytest.raises(MotionGrammarError, match="does not match"):
        synthesize_motion_manifest(_grammar(), "other")


def test_rejects_invalid_sample_count():
    data = _grammar()
    data["intents"][0]["samples"] = 2
    with pytest.raises(MotionGrammarError, match="3 to 121"):
        synthesize_motion_manifest(data)



def test_generated_manifest_satisfies_motion_authoring_contract():
    generated = synthesize_motion_manifest(_grammar())
    contract = validate_motion_authoring(generated, "creature-01")
    assert contract["clip_count"] == 2


def test_scale_role_defaults_to_identity_neutral():
    data = _grammar()
    data["roles"] = {"gear": {"bone": "gear", "channel": "scale", "axis": 0,
                               "amplitude": 0.1}}
    data["intents"] = [{"id": "gear", "action_name": "GearCycle", "category": "interaction",
                        "pattern": "pulse", "roles": ["gear"], "duration_frames": 12,
                        "samples": 3}]
    generated = synthesize_motion_manifest(data)
    assert generated["clips"][0]["frames"][0]["bones"]["gear"]["scale"] == [1.0, 0.0, 0.0]

"""Deterministic, anatomy-role-driven starter motion synthesis."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


class MotionGrammarError(ValueError):
    """A motion grammar cannot be safely converted into bone keyframes."""


def synthesize_motion_manifest(grammar: Any, character_id: str | None = None) -> dict[str, Any]:
    if not isinstance(grammar, dict) or grammar.get("schema_version") != "1.0":
        raise MotionGrammarError("Motion grammar must be an object with schema_version 1.0.")
    identity = grammar.get("character_id")
    anatomy = grammar.get("anatomy_type")
    if not isinstance(identity, str) or not identity.strip():
        raise MotionGrammarError("Motion grammar requires a character_id.")
    if character_id is not None and identity != character_id:
        raise MotionGrammarError("Motion grammar character_id does not match the actor.")
    if not isinstance(anatomy, str) or not anatomy.strip():
        raise MotionGrammarError("Motion grammar requires an explicit anatomy_type.")
    roles = grammar.get("roles")
    if not isinstance(roles, dict) or not roles:
        raise MotionGrammarError("Motion grammar requires explicit semantic bone roles.")
    normalized_roles = {}
    occupied = set()
    for role_id, role in roles.items():
        if not isinstance(role_id, str) or not role_id.strip() or not isinstance(role, dict):
            raise MotionGrammarError("Every motion role must have a non-empty ID and object definition.")
        bone, channel, axis = role.get("bone"), role.get("channel", "rotation_euler"), role.get("axis")
        if not isinstance(bone, str) or not bone.strip():
            raise MotionGrammarError(f"Role {role_id!r} requires an explicit target bone.")
        if channel not in {"location", "rotation_euler", "scale"}:
            raise MotionGrammarError(f"Role {role_id!r} uses an unsupported transform channel.")
        if isinstance(axis, bool) or not isinstance(axis, int) or axis not in (0, 1, 2):
            raise MotionGrammarError(f"Role {role_id!r}.axis must be 0, 1 or 2.")
        neutral_default = 1.0 if channel == "scale" else 0.0
        neutral, amplitude, phase = role.get("neutral", neutral_default), role.get("amplitude", 0.0), role.get("phase", 0.0)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
               for value in (neutral, amplitude, phase)):
            raise MotionGrammarError(f"Role {role_id!r} neutral, amplitude and phase must be finite numbers.")
        target = (bone, channel, axis)
        if target in occupied:
            raise MotionGrammarError(f"Multiple roles target the same bone/channel/axis: {target}.")
        occupied.add(target)
        normalized_roles[role_id] = {"bone": bone, "channel": channel, "axis": axis,
                                     "neutral": float(neutral), "amplitude": float(amplitude),
                                     "phase": float(phase)}
    intents = grammar.get("intents")
    if not isinstance(intents, list) or not intents:
        raise MotionGrammarError("Motion grammar requires at least one action intent.")
    clips, ids, actions = [], set(), set()
    for index, intent in enumerate(intents):
        label = f"intents[{index}]"
        if not isinstance(intent, dict):
            raise MotionGrammarError(f"{label} must be an object.")
        clip_id, action_name = intent.get("id"), intent.get("action_name")
        category, pattern = intent.get("category"), intent.get("pattern")
        if not isinstance(clip_id, str) or not clip_id.strip() or clip_id in ids:
            raise MotionGrammarError(f"{label}.id must be non-empty and unique.")
        if not isinstance(action_name, str) or not action_name.strip() or action_name in actions:
            raise MotionGrammarError(f"{label}.action_name must be non-empty and unique.")
        if category not in {"locomotion", "gesture", "expression", "interaction"}:
            raise MotionGrammarError(f"{label}.category is unsupported.")
        if pattern not in {"oscillate", "pulse", "gait_cycle"}:
            raise MotionGrammarError(f"{label}.pattern must be oscillate, pulse or gait_cycle.")
        if pattern == "gait_cycle" and category != "locomotion":
            raise MotionGrammarError(f"{label}: gait_cycle is only valid for locomotion intents.")
        duty_factor = intent.get("duty_factor", 0.62)
        if isinstance(duty_factor, bool) or not isinstance(duty_factor, (int, float)) or not math.isfinite(duty_factor) or not 0.3 <= duty_factor <= 0.9:
            raise MotionGrammarError(f"{label}.duty_factor must be between 0.3 and 0.9.")
        role_ids = intent.get("roles")
        if not isinstance(role_ids, list) or not role_ids or any(role_id not in normalized_roles for role_id in role_ids):
            raise MotionGrammarError(f"{label}.roles must reference known semantic bone roles.")
        if len(set(role_ids)) != len(role_ids):
            raise MotionGrammarError(f"{label}.roles must not contain duplicates.")
        duration = intent.get("duration_frames", 24)
        samples = intent.get("samples", 9)
        cycles = intent.get("cycles", 1.0)
        loop = intent.get("loop", False)
        if isinstance(duration, bool) or not isinstance(duration, int) or duration < 2:
            raise MotionGrammarError(f"{label}.duration_frames must be an integer >= 2.")
        if isinstance(samples, bool) or not isinstance(samples, int) or not 3 <= samples <= 121:
            raise MotionGrammarError(f"{label}.samples must be an integer from 3 to 121.")
        if isinstance(cycles, bool) or not isinstance(cycles, (int, float)) or not math.isfinite(cycles) or cycles <= 0:
            raise MotionGrammarError(f"{label}.cycles must be a positive finite number.")
        if not isinstance(loop, bool):
            raise MotionGrammarError(f"{label}.loop must be boolean.")
        if loop and not math.isclose(float(cycles), round(float(cycles)), abs_tol=1e-8):
            raise MotionGrammarError(f"{label} looping oscillation requires an integer cycle count.")
        frames = []
        for sample in range(samples):
            t = sample / (samples - 1)
            frame_number = 1 + t * duration
            bones: dict[str, dict[str, list[float]]] = {}
            for role_id in role_ids:
                role = normalized_roles[role_id]
                if pattern == "oscillate":
                    wave = math.sin(2 * math.pi * float(cycles) * t + role["phase"])
                elif pattern == "pulse":
                    wave = math.sin(math.pi * t) ** 2
                else:
                    # Explicit semantic phase offsets produce staggered limb cycles.
                    # The stance interval remains neutral; the swing interval uses a
                    # smooth half-sine excursion and returns to neutral at touchdown.
                    cycle_phase = (float(cycles) * t + role["phase"] / (2 * math.pi)) % 1.0
                    swing = (cycle_phase - float(duty_factor)) / (1.0 - float(duty_factor))
                    wave = math.sin(math.pi * swing) if cycle_phase >= float(duty_factor) else 0.0
                value = role["neutral"] + role["amplitude"] * wave
                vector = [1.0, 1.0, 1.0] if role["channel"] == "scale" else [0.0, 0.0, 0.0]
                vector[role["axis"]] = value
                bone_channels = bones.setdefault(role["bone"], {})
                existing = bone_channels.get(role["channel"], [1.0, 1.0, 1.0] if role["channel"] == "scale" else [0.0, 0.0, 0.0])
                existing[role["axis"]] = value
                bone_channels[role["channel"]] = existing
            frames.append({"frame": round(frame_number, 6), "bones": bones})
        clips.append({"id": clip_id, "action_name": action_name, "category": category,
                      "loop": loop, "frames": frames})
        ids.add(clip_id)
        actions.add(action_name)
    return {"schema_version": "1.0", "character_id": identity,
            "anatomy_type": anatomy, "clips": clips,
            "generation": {"method": "deterministic_semantic_role_grammar",
                           "role_count": len(normalized_roles),
                           "limitations": [
                               "Motion is a procedural starter based on user-supplied bone-role mappings, amplitudes, phases and action intents.",
                               "gait_cycle provides staggered stance/swing timing from explicit role phase offsets and a duty factor; it is not a contact, balance or ground-reaction solver.",
                               "The generator does not infer anatomy, solve contacts, preserve balance, or guarantee physically plausible locomotion.",
                               "Visual acting review and Blender runtime deformation/contact validation remain mandatory.",
                           ]}}


def synthesize_motion_file(input_path: str | Path, output_path: str | Path,
                           character_id: str | None = None) -> dict[str, Any]:
    try:
        grammar = json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MotionGrammarError(f"Cannot read motion grammar JSON: {exc}") from exc
    result = synthesize_motion_manifest(grammar, character_id)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"status": "generated", "character_id": result["character_id"],
            "anatomy_type": result["anatomy_type"], "clip_count": len(result["clips"]),
            "output": str(output), "limitations": result["generation"]["limitations"]}

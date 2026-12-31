"""Composable anatomy families used to select rigging strategies."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class AnatomyProfile:
    name: str
    description: str
    supports_biped_locomotion: bool = False
    supports_quadruped_locomotion: bool = False
    supports_wings: bool = False
    supports_tail: bool = False
    supports_custom_appendages: bool = False

PROFILES = {
    "biped": AnatomyProfile("biped", "Two-legged upright anatomy", supports_biped_locomotion=True, supports_custom_appendages=True),
    "quadruped": AnatomyProfile("quadruped", "Four-legged anatomy", supports_quadruped_locomotion=True, supports_tail=True, supports_custom_appendages=True),
    "avian": AnatomyProfile("avian", "Bird-like anatomy", supports_biped_locomotion=True, supports_wings=True, supports_tail=True, supports_custom_appendages=True),
    "winged": AnatomyProfile("winged", "Winged anatomy with configurable body plan", supports_wings=True, supports_custom_appendages=True),
    "serpentine": AnatomyProfile("serpentine", "Long continuous or segmented body", supports_tail=True, supports_custom_appendages=True),
    "multi_limb": AnatomyProfile("multi_limb", "More than four articulated limbs", supports_custom_appendages=True),
    "mechanical": AnatomyProfile("mechanical", "Rigid or jointed mechanical construction", supports_custom_appendages=True),
    "abstract": AnatomyProfile("abstract", "Non-standard or non-biological actor", supports_custom_appendages=True),
}

def get_profile(name: str) -> AnatomyProfile:
    try:
        return PROFILES[name]
    except KeyError as exc:
        raise ValueError(f"Unknown anatomy profile: {name}. Available: {', '.join(sorted(PROFILES))}") from exc

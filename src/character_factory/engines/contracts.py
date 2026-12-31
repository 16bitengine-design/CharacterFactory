"""Stable contracts shared by 2D, 3D, rigging, speech, and export engines.

Adapters are deliberately provider-neutral. A provider must report outputs and
warnings; a zero exit code alone never marks a production stage complete.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Mapping, Protocol, Sequence

class Stage(StrEnum):
    DESIGN_2D = "design_2d"
    RECONSTRUCT_3D = "reconstruct_3d"
    RIG_BODY = "rig_body"
    RIG_FACE = "rig_face"
    PREPARE_SPEECH = "prepare_speech"
    PREPARE_MOTION = "prepare_motion"
    EXPORT = "export"

class StageStatus(StrEnum):
    SUCCEEDED = "succeeded"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"

@dataclass(frozen=True)
class EngineContext:
    character_id: str
    manifest_path: Path
    workspace: Path
    input_assets: tuple[Path, ...] = ()
    settings: Mapping[str, object] = field(default_factory=dict)

@dataclass(frozen=True)
class StageResult:
    stage: Stage
    status: StageStatus
    provider: str
    provider_version: str
    output_assets: tuple[Path, ...] = ()
    warnings: tuple[str, ...] = ()
    details: Mapping[str, object] = field(default_factory=dict)

    def validate_outputs(self) -> tuple[str, ...]:
        """Return missing output paths; successful stages must create real files."""
        return tuple(str(path) for path in self.output_assets if not path.is_file())

class EngineAdapter(Protocol):
    name: str
    version: str
    stage: Stage

    def run(self, context: EngineContext) -> StageResult:
        """Execute one stage and return an auditable result."""


def verify_result(result: StageResult) -> None:
    """Reject false success claims when declared outputs are absent."""
    missing = result.validate_outputs()
    if result.status == StageStatus.SUCCEEDED and missing:
        raise ValueError("Engine reported success but outputs are missing: " + ", ".join(missing))
    if not result.provider.strip() or not result.provider_version.strip():
        raise ValueError("Engine results must identify provider and version.")

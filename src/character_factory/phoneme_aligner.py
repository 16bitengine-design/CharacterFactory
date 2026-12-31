"""Pluggable phoneme/forced-alignment provider discovery and execution."""
from __future__ import annotations

import json
import hashlib
import math
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Protocol

from character_factory.lipsync import LipSyncError, validate_alignment
from character_factory.content_adapters import extract_content


class PhonemeAlignerError(RuntimeError):
    """An audio alignment provider is unavailable or returned invalid data."""


class PhonemeAligner(Protocol):
    name: str

    def align(self, audio_path: Path, character_id: str, options: dict[str, Any]) -> dict[str, Any]:
        """Return a schema_version 1.0 phoneme alignment document."""


def available_phoneme_aligners() -> list[str]:
    return sorted(point.name for point in entry_points(group="character_factory.phoneme_aligners"))


def _load_provider(name: str) -> PhonemeAligner:
    matches = [point for point in entry_points(group="character_factory.phoneme_aligners") if point.name == name]
    if not matches:
        choices = ", ".join(available_phoneme_aligners()) or "none installed"
        raise PhonemeAlignerError(f"Phoneme aligner '{name}' is not installed. Available providers: {choices}.")
    provider = matches[0].load()()
    if not callable(getattr(provider, "align", None)):
        raise PhonemeAlignerError(f"Phoneme aligner '{name}' must implement align(audio_path, character_id, options).")
    return provider


def run_phoneme_aligner(audio_path: str | Path, character_id: str, provider_name: str,
                        output_path: str | Path, options: dict[str, Any] | None = None) -> dict[str, Any]:
    audio = Path(audio_path).resolve()
    if not audio.is_file() or audio.stat().st_size <= 0:
        raise FileNotFoundError(f"Audio input is missing or empty: {audio}")
    if not isinstance(character_id, str) or not character_id.strip():
        raise PhonemeAlignerError("character_id must be a non-empty string.")
    if options is not None and not isinstance(options, dict):
        raise PhonemeAlignerError("Provider options must be a JSON object.")
    target = Path(output_path).resolve()
    if target == audio:
        raise PhonemeAlignerError("Alignment output must not overwrite the audio input.")
    provider = _load_provider(provider_name)
    result = provider.align(audio, character_id, options or {})
    if not isinstance(result, dict):
        raise PhonemeAlignerError("Phoneme aligner must return a JSON object.")
    result.setdefault("schema_version", "1.0")
    result.setdefault("character_id", character_id)
    audio_metadata = result.setdefault("audio", {})
    provider_metadata = result.setdefault("provider", {"name": provider_name})
    if not isinstance(audio_metadata, dict) or not isinstance(provider_metadata, dict):
        raise PhonemeAlignerError("Provider audio and provider metadata must be JSON objects.")
    audio_metadata["path"] = str(audio)
    measured = extract_content(audio)
    if measured.get("parse_status") == "metadata_extracted" and isinstance(measured.get("duration_seconds"), (int, float)):
        measured_duration = float(measured["duration_seconds"])
        supplied_duration = audio_metadata.get("duration_seconds")
        if supplied_duration is not None:
            if (isinstance(supplied_duration, bool) or not isinstance(supplied_duration, (int, float))
                    or not math.isfinite(supplied_duration) or supplied_duration <= 0):
                raise PhonemeAlignerError("Provider audio.duration_seconds must be a finite positive number.")
            if abs(float(supplied_duration) - measured_duration) > max(0.05, 1.0 / 24.0):
                raise PhonemeAlignerError(
                    f"Provider alignment duration ({float(supplied_duration):.4f}s) does not match WAV duration ({measured_duration:.4f}s)."
                )
        audio_metadata["duration_seconds"] = measured_duration
    digest = hashlib.sha256()
    with audio.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    audio_metadata["sha256"] = digest.hexdigest()
    audio_metadata["size_bytes"] = audio.stat().st_size
    provider_metadata["name"] = provider_name
    try:
        validate_alignment(result, character_id)
    except (LipSyncError, AttributeError, TypeError) as exc:
        raise PhonemeAlignerError(f"Phoneme aligner returned an invalid alignment: {exc}") from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result

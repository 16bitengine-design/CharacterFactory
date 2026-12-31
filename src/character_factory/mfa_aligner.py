"""Montreal Forced Aligner adapter for local phoneme-level alignment.

The adapter invokes an already-installed MFA executable and uses explicitly
supplied transcript and explicit model configuration. Legacy modes use local
dictionary/acoustic-model paths; Hugging Face mode delegates model retrieval
to MFA itself. CharacterFactory never silently selects a model or license.
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


class MontrealForcedAligner:
    name = "montreal-forced-aligner"

    def align(self, audio_path: Path, character_id: str, options: dict[str, Any]) -> dict[str, Any]:
        transcript = options.get("transcript")
        dictionary = options.get("dictionary")
        acoustic_model = options.get("acoustic_model")
        command_name = options.get("command", "align")
        model_id = options.get("model_id")
        executable = options.get("executable", "mfa")
        output_format = options.get("output_format", "long_textgrid")
        phone_tier = options.get("phone_tier", "phones")
        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError("MFA requires options.transcript with the exact spoken words.")
        if command_name not in {"align", "align_legacy", "align_hf"}:
            raise ValueError("MFA command must be align, align_legacy or align_hf.")
        if command_name == "align_hf":
            if not isinstance(model_id, str) or not model_id.strip():
                raise ValueError("MFA align_hf requires options.model_id.")
            dictionary_path = None
            model_path = None
        else:
            if not isinstance(dictionary, str) or not dictionary.strip():
                raise ValueError("Legacy MFA alignment requires options.dictionary.")
            if not isinstance(acoustic_model, str) or not acoustic_model.strip():
                raise ValueError("Legacy MFA alignment requires options.acoustic_model.")
            dictionary_path = Path(dictionary).expanduser().resolve()
            model_path = Path(acoustic_model).expanduser().resolve()
            if not dictionary_path.exists():
                raise FileNotFoundError(f"MFA dictionary does not exist: {dictionary_path}")
            if not model_path.exists():
                raise FileNotFoundError(f"MFA acoustic model does not exist: {model_path}")
        if output_format != "long_textgrid":
            raise ValueError("Only MFA long_textgrid output is currently supported.")
        if not isinstance(executable, str) or not executable.strip():
            raise ValueError("MFA executable must be a non-empty command.")
        resolved_executable = shutil.which(executable)
        if resolved_executable is None:
            raise FileNotFoundError(f"Montreal Forced Aligner executable was not found: {executable}")

        timeout_seconds = options.get("timeout_seconds", 1800)
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be a positive number.")

        num_jobs = options.get("num_jobs", 1)
        if isinstance(num_jobs, bool) or not isinstance(num_jobs, int) or num_jobs < 1:
            raise ValueError("num_jobs must be a positive integer.")

        with tempfile.TemporaryDirectory(prefix="character-factory-mfa-") as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            output = root / "aligned"
            corpus.mkdir()
            shutil.copy2(audio_path, corpus / ("utterance" + audio_path.suffix.lower()))
            (corpus / "utterance.lab").write_text(transcript.strip() + "\n", encoding="utf-8")
            if command_name == "align_hf":
                command = [resolved_executable, "align_hf", "--num_jobs", str(num_jobs), "--output_format", output_format,
                           str(corpus), model_id, str(output)]
            else:
                command = [resolved_executable, command_name, "--num_jobs", str(num_jobs), "--output_format", output_format,
                           str(corpus), str(dictionary_path), str(model_path), str(output)]
            try:
                completed = subprocess.run(
                    command, capture_output=True, text=True, check=False,
                    timeout=float(timeout_seconds),
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("MFA alignment exceeded timeout_seconds.") from exc
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or "no diagnostic output").strip()
                raise RuntimeError(f"MFA alignment failed (exit {completed.returncode}): {detail[-4000:]}")
            grids = sorted(output.rglob("*.TextGrid")) + sorted(output.rglob("*.textgrid"))
            if not grids:
                raise RuntimeError("MFA completed without producing a TextGrid file.")
            phonemes = parse_phone_tier(grids[0].read_text(encoding="utf-8-sig"), phone_tier)
            if not phonemes:
                raise RuntimeError(f"MFA TextGrid has no non-silence intervals in tier '{phone_tier}'.")
            return {
                "schema_version": "1.0",
                "character_id": character_id,
                "audio": {},
                "provider": {
                    "name": self.name,
                    "executable": resolved_executable,
                    "alignment_engine": "Montreal Forced Aligner",
                    "command": command_name,
                    "model_id": model_id if command_name == "align_hf" else None,
                    "output_format": output_format,
                    "phone_tier": phone_tier,
                    "transcript": transcript.strip(),
                },
                "phonemes": phonemes,
            }


def parse_phone_tier(textgrid: str, tier_name: str = "phones") -> list[dict[str, Any]]:
    """Parse a Praat long TextGrid interval tier without third-party packages."""
    items = re.split(r"(?m)^\s*item\s*\[\d+\]\s*:", textgrid)
    for item in items[1:]:
        name_match = re.search(r'(?m)^\s*name\s*=\s*"([^"]*)"', item)
        if not name_match or name_match.group(1) != tier_name:
            continue
        intervals = re.split(r"(?m)^\s*intervals\s*\[\d+\]\s*:", item)
        cues = []
        for interval in intervals[1:]:
            start = re.search(r"(?m)^\s*xmin\s*=\s*([-+0-9.eE]+)", interval)
            end = re.search(r"(?m)^\s*xmax\s*=\s*([-+0-9.eE]+)", interval)
            label = re.search(r'(?m)^\s*text\s*=\s*"([^"]*)"', interval)
            if not start or not end or not label:
                continue
            symbol = label.group(1).strip()
            if not symbol or symbol.casefold() in {"sil", "sp", "spn", "<eps>"}:
                continue
            cues.append({
                "symbol": symbol.upper(),
                "start_seconds": float(start.group(1)),
                "end_seconds": float(end.group(1)),
            })
        return cues
    raise ValueError(f"TextGrid does not contain an interval tier named '{tier_name}'.")


def create_provider() -> MontrealForcedAligner:
    """Entry-point factory for the local MFA adapter."""
    return MontrealForcedAligner()

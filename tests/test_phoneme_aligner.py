import json
import wave
from pathlib import Path

import pytest

from character_factory.phoneme_aligner import (
    PhonemeAlignerError, available_phoneme_aligners, run_phoneme_aligner,
)


def test_missing_provider_is_reported(tmp_path, monkeypatch):
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    monkeypatch.setattr("character_factory.phoneme_aligner.entry_points", lambda **kwargs: [])
    with pytest.raises(PhonemeAlignerError, match="none installed"):
        run_phoneme_aligner(audio, "actor-1", "missing", tmp_path / "out.json")


def test_requires_existing_audio(tmp_path):
    with pytest.raises(FileNotFoundError, match="missing or empty"):
        run_phoneme_aligner(tmp_path / "missing.wav", "actor-1", "missing", tmp_path / "out.json")


def test_provider_registry_is_sorted(monkeypatch):
    class Point:
        def __init__(self, name): self.name = name
    monkeypatch.setattr("character_factory.phoneme_aligner.entry_points",
                        lambda **kwargs: [Point("z-provider"), Point("a-provider")])
    assert available_phoneme_aligners() == ["a-provider", "z-provider"]


def test_runs_provider_and_persists_validated_alignment(tmp_path, monkeypatch):
    audio = tmp_path / "voice.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(bytes(24000))
    class Point:
        name = "fixture"
        def load(self):
            class Provider:
                def align(self, audio_path, character_id, options):
                    return {
                        "audio": {"duration_seconds": 0.5},
                        "phonemes": [{"symbol": "M", "start_seconds": 0, "end_seconds": 0.2}],
                    }
            return lambda: Provider()
    monkeypatch.setattr("character_factory.phoneme_aligner.entry_points", lambda **kwargs: [Point()])
    output = tmp_path / "alignment.json"
    result = run_phoneme_aligner(audio, "actor-1", "fixture", output, {"language": "en"})
    assert result["character_id"] == "actor-1"
    assert result["audio"]["path"] == str(audio.resolve())
    assert result["audio"]["sha256"]
    assert result["provider"]["name"] == "fixture"
    assert json.loads(output.read_text())["phonemes"][0]["symbol"] == "M"

def test_rejects_alignment_output_overwriting_audio(tmp_path, monkeypatch):
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    with pytest.raises(PhonemeAlignerError, match="overwrite the audio"):
        run_phoneme_aligner(audio, "actor-1", "fixture", audio)


def test_rejects_provider_duration_mismatch_with_wav(tmp_path, monkeypatch):
    audio = tmp_path / "voice.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(bytes(24000))

    class Point:
        name = "fixture"
        def load(self):
            class Provider:
                def align(self, audio_path, character_id, options):
                    return {
                        "audio": {"duration_seconds": 0.9},
                        "phonemes": [{"symbol": "M", "start_seconds": 0, "end_seconds": 0.2}],
                    }
            return lambda: Provider()

    monkeypatch.setattr("character_factory.phoneme_aligner.entry_points", lambda **kwargs: [Point()])
    with pytest.raises(PhonemeAlignerError, match="does not match WAV duration"):
        run_phoneme_aligner(audio, "actor-1", "fixture", tmp_path / "out.json")



def test_mfa_provider_runs_through_generic_alignment_pipeline(tmp_path, monkeypatch):
    import character_factory.mfa_aligner as mfa_module
    import character_factory.phoneme_aligner as adapter_module

    audio = tmp_path / "voice.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(bytes(24000))
    dictionary = tmp_path / "dict.txt"
    dictionary.write_text("HELLO HH AH0 L OW1")
    model = tmp_path / "model.zip"
    model.write_bytes(b"model")
    monkeypatch.setattr(mfa_module.shutil, "which", lambda executable: "/usr/bin/mfa")

    grid = """File type = "ooTextFile"
Object class = "TextGrid"
xmin = 0
xmax = 1
tiers? <exists>
size = 1
item []:
    item [1]:
        class = "IntervalTier"
        name = "phones"
        xmin = 0
        xmax = 1
        intervals: size = 1
        intervals [1]:
            xmin = 0.1
            xmax = 0.3
            text = "M"
"""

    class Completed:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(command, **kwargs):
        output = Path(command[-1])
        output.mkdir(parents=True)
        (output / "utterance.TextGrid").write_text(grid)
        return Completed()

    monkeypatch.setattr(mfa_module.subprocess, "run", fake_run)

    class Point:
        name = "montreal-forced-aligner"
        def load(self):
            return lambda: mfa_module.create_provider()

    monkeypatch.setattr(adapter_module, "entry_points", lambda **kwargs: [Point()])
    result = run_phoneme_aligner(
        audio, "actor-mfa", "montreal-forced-aligner", tmp_path / "alignment.json",
        {"transcript": "hello", "dictionary": str(dictionary), "acoustic_model": str(model)},
    )
    assert result["phonemes"][0]["symbol"] == "M"
    assert result["audio"]["duration_seconds"] == 1.0
    assert result["audio"]["sha256"]
    from character_factory.lipsync import validate_alignment
    assert validate_alignment(result)["confidence_min"] is None

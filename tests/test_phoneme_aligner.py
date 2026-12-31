import json
import wave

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
        wav.writeframes(b"\\x00\\x00" * 12000)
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
        wav.writeframes(b"\\x00\\x00" * 12000)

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

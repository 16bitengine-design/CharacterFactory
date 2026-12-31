import json
from pathlib import Path

import pytest

from character_factory.mfa_aligner import MontrealForcedAligner, parse_phone_tier
from character_factory.phoneme_aligner import available_phoneme_aligners


GRID = """File type = "ooTextFile"
Object class = "TextGrid"

xmin = 0
xmax = 0.8
tiers? <exists>
size = 1
item []:
    item [1]:
        class = "IntervalTier"
        name = "phones"
        xmin = 0
        xmax = 0.8
        intervals: size = 4
        intervals [1]:
            xmin = 0
            xmax = 0.1
            text = "sil"
        intervals [2]:
            xmin = 0.1
            xmax = 0.25
            text = "M"
        intervals [3]:
            xmin = 0.25
            xmax = 0.5
            text = "AE1"
        intervals [4]:
            xmin = 0.5
            xmax = 0.8
            text = "sp"
"""


def test_parse_mfa_phone_tier_skips_silence():
    cues = parse_phone_tier(GRID)
    assert [cue["symbol"] for cue in cues] == ["M", "AE1"]
    assert cues[0]["start_seconds"] == 0.1
    assert cues[1]["end_seconds"] == 0.5


def test_missing_phone_tier_is_rejected():
    with pytest.raises(ValueError, match="does not contain"):
        parse_phone_tier(GRID, "words")


def test_mfa_provider_requires_explicit_transcript_and_models(tmp_path):
    provider = MontrealForcedAligner()
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"not-used-before-validation")
    with pytest.raises(ValueError, match="exact spoken words"):
        provider.align(audio, "actor", {})


def test_mfa_provider_invokes_cli_and_returns_phone_alignment(tmp_path, monkeypatch):
    import character_factory.mfa_aligner as module

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"fake wav")
    dictionary = tmp_path / "dict.txt"
    dictionary.write_text("HELLO HH AH0 L OW1\\n")
    model = tmp_path / "model.zip"
    model.write_bytes(b"model")
    monkeypatch.setattr(module.shutil, "which", lambda executable: "/usr/bin/mfa")
    commands = []
    observed_transcript = []

    class Completed:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(command, **kwargs):
        commands.append(command)
        corpus = Path(command[-4])
        observed_transcript.append((corpus / "utterance.lab").read_text())
        output = Path(command[-1])
        output.mkdir(parents=True)
        (output / "utterance.TextGrid").write_text(GRID)
        return Completed()

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    result = module.MontrealForcedAligner().align(
        audio, "actor-1",
        {"transcript": "hello", "dictionary": str(dictionary), "acoustic_model": str(model)},
    )
    assert [cue["symbol"] for cue in result["phonemes"]] == ["M", "AE1"]
    assert result["provider"]["alignment_engine"] == "Montreal Forced Aligner"
    assert commands[0][0] == "/usr/bin/mfa"
    assert commands[0][1] == "align"
    assert observed_transcript == ["hello\n"]


def test_mfa_provider_reports_cli_failure(tmp_path, monkeypatch):
    import character_factory.mfa_aligner as module

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    dictionary = tmp_path / "dict.txt"
    dictionary.write_text("HELLO HH AH0 L OW1")
    model = tmp_path / "model.zip"
    model.write_bytes(b"model")
    monkeypatch.setattr(module.shutil, "which", lambda executable: "/usr/bin/mfa")

    class Failed:
        returncode = 1
        stdout = ""
        stderr = "bad model"

    monkeypatch.setattr(module.subprocess, "run", lambda *args, **kwargs: Failed())
    with pytest.raises(RuntimeError, match="bad model"):
        module.MontrealForcedAligner().align(
            audio, "actor", {"transcript": "hello", "dictionary": str(dictionary), "acoustic_model": str(model)}
        )



def test_mfa_huggingface_command_does_not_require_legacy_dictionary(tmp_path, monkeypatch):
    import character_factory.mfa_aligner as module

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    monkeypatch.setattr(module.shutil, "which", lambda executable: "/usr/bin/mfa")
    captured = []

    class Completed:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(command, **kwargs):
        captured.extend(command)
        output = Path(command[-1])
        output.mkdir(parents=True)
        (output / "utterance.TextGrid").write_text(GRID)
        return Completed()

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    result = module.MontrealForcedAligner().align(
        audio, "actor-2",
        {"transcript": "hello", "command": "align_hf", "model_id": "org/model"},
    )
    assert captured[1] == "align_hf"
    assert "org/model" in captured
    assert result["provider"]["command"] == "align_hf"


def test_mfa_rejects_unknown_command(tmp_path):
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    with pytest.raises(ValueError, match="command must be"):
        MontrealForcedAligner().align(audio, "actor", {"transcript": "hello", "command": "unknown"})



def test_mfa_rejects_non_finite_timeout(tmp_path, monkeypatch):
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    dictionary = tmp_path / "dict.txt"
    dictionary.write_text("HELLO HH AH0 L OW1")
    model = tmp_path / "model.zip"
    model.write_bytes(b"model")
    import character_factory.mfa_aligner as module
    monkeypatch.setattr(module.shutil, "which", lambda executable: "/usr/bin/mfa")
    with pytest.raises(ValueError, match="timeout_seconds"):
        MontrealForcedAligner().align(
            audio, "actor",
            {"transcript": "hello", "dictionary": str(dictionary), "acoustic_model": str(model),
             "timeout_seconds": float("nan")},
        )


def test_mfa_rejects_invalid_worker_count(tmp_path, monkeypatch):
    import character_factory.mfa_aligner as module

    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"audio")
    dictionary = tmp_path / "dict.txt"
    dictionary.write_text("HELLO HH AH0 L OW1")
    model = tmp_path / "model.zip"
    model.write_bytes(b"model")
    monkeypatch.setattr(module.shutil, "which", lambda executable: "/usr/bin/mfa")
    with pytest.raises(ValueError, match="num_jobs"):
        module.MontrealForcedAligner().align(
            audio, "actor",
            {"transcript": "hello", "dictionary": str(dictionary), "acoustic_model": str(model),
             "num_jobs": 0},
        )



def test_builtin_mfa_provider_is_registered_as_package_entry_point():
    assert "montreal-forced-aligner" in available_phoneme_aligners()

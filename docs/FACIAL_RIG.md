# Facial rig manifest

CharacterFactory facial rigs are anatomy-neutral. A feature can be a lip, beak, muzzle, mandible, tongue, eyelid, mechanical face plate or another declared expressive feature. Controls bind to Blender bones, shape keys or custom properties; no control is inferred from a human template.

Validate a manifest:

```bash
character-factory validate-facial-rig examples/facial-rig-avian.json --character-id sample-avian-01
```

The schema requires:
- Unique facial feature and control IDs, explicit target type/name, feature binding, finite neutral/range values.
- Expression poses composed from declared controls and constrained to their ranges.
- Five baseline articulation labels: `closed`, `open`, `wide`, `rounded`, `teeth`. These labels describe articulation intent; an avian actor may express them through beak aperture rather than human lips.
- Optional symmetry pairs only where bilateral symmetry is authored.

This is a manifest-level gate. It does not yet inspect a Blender file to prove that named bones or shape keys exist, that controls deform the intended vertices, or that a rendered performance reads clearly. Audio-to-phoneme alignment and playback are also separate stages.

## Audio-driven viseme timeline input

A facial manifest may define an anatomy-specific `phoneme_map`, for example mapping `M/B/P` to `closed`, `AA/AH` to `open`, and `F/V` to `teeth`. The mapping values must reference declared visemes. The phonetic groups are examples, not universal anatomy rules.

A phoneme alignment provider supplies time-coded cues; CharacterFactory validates those timestamps and compiles them into control-pose keyframes:

```bash
character-factory compile-lipsync examples/phoneme-alignment-example.json examples/facial-rig-avian.json --fps 24 --output build/lipsync-timeline.json
```

Alignment records contain the character ID, audio duration, provider provenance and ordered non-overlapping phoneme intervals with confidence. This compiler does **not** transcribe speech or calculate phoneme timestamps. Those tasks belong to a pluggable speech/forced-alignment provider. The generated timeline is an intermediate artifact; Blender action creation, audio playback synchronization, coarticulation and perceptual QA remain separate work.

### Installing a speech-alignment provider

Third-party Python packages can register an entry point in the `character_factory.phoneme_aligners` group. The entry point must load a zero-argument factory that returns an object implementing:

```python
class MyAligner:
    def align(self, audio_path, character_id, options):
        return {
            "audio": {"duration_seconds": 2.4},
            "phonemes": [
                {"symbol": "M", "start_seconds": 0.0, "end_seconds": 0.12, "confidence": 0.98}
            ],
        }
```

Run an installed provider with `character-factory align-audio voice.wav --character-id actor-01 --provider provider-name`. CharacterFactory adds provider/audio provenance, validates the returned timestamps and writes the alignment JSON. No speech-recognition or forced-alignment provider is bundled by default; this avoids silently choosing a paid service or downloading large speech models.

## Applying the timeline in Blender

After a compatible actor has a saved `.blend` project and a compiled timeline, create native Blender actions:

```bash
character-factory blender-apply-lipsync actor.blend build/lipsync-timeline.json facial-rig.json --output build/actor-lipsync.blend --report build/lipsync-application.json
```

The applier creates separate actions for armature bone controls, shape-key datablocks and custom-property owners. It refuses to overwrite an existing active action unless `--replace-active-action` is explicitly supplied. The source project is never overwritten. It verifies that actions contain F-curves and keyframes, then writes a JSON report. This stage does not embed or play the audio file, and linear interpolation is only a baseline; coarticulation and rendered speech-quality evaluation are still outstanding.

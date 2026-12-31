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

This manifest gate is complemented by a Blender runtime geometry test. It resolves bone, shape-key and numeric custom-property targets (including driver-backed custom properties), measures evaluated mesh displacement for each control/expression/viseme, and confirms the original facial state is restored. A closed viseme may explicitly be neutral-equivalent. This does not prove perceptual readability or rendered performance quality.

## Audio-driven viseme timeline input

A facial manifest may define an anatomy-specific `phoneme_map`, for example mapping `M/B/P` to `closed`, `AA/AH` to `open`, and `F/V` to `teeth`. The mapping values must reference declared visemes. The phonetic groups are examples, not universal anatomy rules.

A phoneme alignment provider supplies time-coded cues; CharacterFactory validates those timestamps and compiles them into control-pose keyframes:

```bash
character-factory compile-lipsync examples/phoneme-alignment-example.json examples/facial-rig-avian.json --fps 24 --blend-frames 2 --output build/lipsync-timeline.json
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

Run an installed provider with `character-factory align-audio voice.wav --character-id actor-01 --provider provider-name`. CharacterFactory adds provider/audio provenance, validates the returned timestamps and writes the alignment JSON. For WAV inputs it independently reads the PCM header and rejects provider duration metadata that differs from the file duration beyond the frame tolerance. No speech-recognition or forced-alignment provider is bundled by default; this avoids silently choosing a paid service or downloading large speech models.

## Applying the timeline in Blender

After a compatible actor has a saved `.blend` project and a compiled timeline, create native Blender actions:

```bash
character-factory blender-apply-lipsync actor.blend build/lipsync-timeline.json facial-rig.json --output build/actor-lipsync.blend --report build/lipsync-application.json
```

The applier creates separate actions for armature bone controls, shape-key datablocks and custom-property owners. When the timeline includes an audio path, it attaches that dialogue file as a Blender Video Sequence Editor sound strip and checks its decoded duration against the alignment metadata. It refuses to overwrite an existing active action unless `--replace-active-action` is explicitly supplied. The source project is never overwritten. It verifies that actions contain F-curves and keyframes, then writes a JSON report. Linear interpolation is only a baseline; coarticulation, playback drift and rendered speech-quality evaluation are still outstanding.

## Blender facial runtime validation

Run the runtime validator against a saved actor project and its facial manifest. CI's synthetic fixture exercises all three target types, including a custom property that drives a shape key:

```bash
character-factory blender-validate-facial-rig actor.blend facial-rig.json \
  --report build/facial-runtime-report.json
```

The validator fails closed if a target cannot be resolved, a control or non-neutral pose does not move any evaluated scene mesh, or the original geometry is not restored. Bone controls can specify `object`, `channel` (`location`, `rotation_euler` or `scale`) and `axis` (0–2); custom-property controls require an `object` name and a numeric property. A custom property only passes when its drivers/dependencies actually change evaluated geometry.

Reusable actor packaging requires this report as the `facial_runtime_report` asset role. It must match character identity and anatomy, contain evidence for every control and pose, and prove neutral-state restoration. The report is evidence of geometry response, not artistic or perceptual quality.

### Local Montreal Forced Aligner adapter

CharacterFactory includes a provider adapter for an already-installed [Montreal Forced Aligner](https://montreal-forced-aligner.readthedocs.io/). It runs the local `mfa align` command against a temporary corpus, writes the supplied transcript to the matching `.lab` file, and parses the requested Praat TextGrid phone tier. Silence labels are omitted. No network download or model installation is performed by CharacterFactory.

Example provider options file:

```json
{
  "transcript": "the exact words spoken in the recording",
  "dictionary": "/models/english_dictionary.dict",
  "acoustic_model": "/models/english_acoustic_model.zip",
  "command": "align",
  "executable": "mfa",
  "phone_tier": "phones",
  "timeout_seconds": 1800,
  "num_jobs": 1
}
```

Run it after installing MFA and obtaining compatible dictionary/acoustic-model assets:

```bash
character-factory align-audio dialogue.wav --character-id actor-01 --provider montreal-forced-aligner --options mfa-options.json --output build/phoneme-alignment.json
```

The transcript must match the recording. For legacy models, the dictionary and acoustic model must be compatible with its language/accent and with each other. For MFA 3.4+ Hugging Face models, set `command` to `align_hf` and provide `model_id` instead; this mode may retrieve model assets from Hugging Face, so it is not an offline-only operation. For older releases use `align`; for MFA 4.x legacy bundles use `align_legacy`. MFA phone labels are preserved as emitted by the selected model (including stress suffixes such as `AE1`); the character facial rig phoneme map must use those exact labels or a deliberate normalization layer must be added. The upstream MFA Python project declares MIT licensing ([upstream package metadata](https://github.com/MontrealCorpusTools/Montreal-Forced-Aligner/blob/main/setup.cfg)); this does not automatically cover separately distributed dictionaries, acoustic models or Hugging Face assets. Check the exact release and each model asset license before commercial use or redistribution. MFA 3.4 documents `align_hf` as the new Hugging Face model path and schedules the legacy `align` signature to move to `align_legacy` in MFA 4.0; see the [MFA alignment command reference](https://montreal-forced-aligner.readthedocs.io/en/latest/user_guide/workflows/alignment.html) and [model-version notes](https://montreal-forced-aligner.readthedocs.io/en/stable/user_guide/models/model_versions.html). The adapter does not download models, transcribe audio, or guarantee alignment quality. Inspect the resulting timestamps and confidence metadata (MFA intervals currently use a neutral placeholder confidence of 1.0 because standard TextGrid phone intervals do not provide calibrated per-phone confidence).

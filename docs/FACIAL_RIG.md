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

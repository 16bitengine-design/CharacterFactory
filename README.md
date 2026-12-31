# CharacterFactory

**Create once. Rig once. Animate endlessly. Reuse across movies.**

CharacterFactory is an open-source-first production pipeline for creating reusable digital actors from either a text brief or existing 2D references. Its target deliverable is a documented, validated character package with body and facial controls, speech/lip-sync support, animation-ready actions, and portable exports.

## Production stages

1. **2D design** — character brief, identity record, turnaround/reference views, and visual consistency checks.
2. **3D reconstruction** — image/brief-to-mesh adapter, topology and material checks, and editable source scene.
3. **Body rigging** — anatomy-specific skeletons, skinning, deformation checks, and retargeting profile.
4. **Face and speech** — facial controls or morph targets, viseme set, audio-to-viseme timing, and expression library.
5. **Performance library** — reusable locomotion, gestures, reactions, interaction actions, and animation naming conventions.
6. **Validation and export** — automated test report plus source and interchange formats.

A character is **not complete** just because a mesh and armature exist. Completion requires configured tests for body movement, facial expression, speech/viseme coverage, export, and identity/continuity metadata.

## Current status

Both text-to-character creation and existing-image-to-character reconstruction are core product routes, converging on one automated actor pipeline. The repository currently validates character manifests and rig specifications, launches Blender to validate/export authored scenes, and builds an anatomy-aware Blender armature hierarchy from a rig specification. The rig builder can attach an existing mesh with an Armature modifier, but it does **not** generate skin weights. Text-driven design generation, image-to-3D reconstruction, automatic skinning, end-to-end orchestration, and audio-driven lip-sync remain unimplemented.

## Quick start

Requires Python 3.11 or newer.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"
character-factory validate examples/character-minimal.json
pytest
```

## Build a rig hierarchy in Blender

With Blender installed:

```bash
character-factory blender-build-rig examples/rigs/quadruped-basic.json --blender blender --output build/quadruped-rig.blend
```

This creates the armature and a `.rig-report.json` report. It does not generate vertex weights. See [the Blender rig builder guide](docs/BLENDER_RIG_BUILDER.md).

## Design principles

- Support humans, animals, machines, multi-limbed, winged, serpentine, and abstract anatomy.
- Preserve stable character IDs and approved visual identity across productions.
- Keep editable source assets alongside interchange exports.
- Use replaceable adapters; no single vendor lock-in.
- Prefer free/open-source components; document hardware, model-weight, license, and service constraints.
- Never silently substitute a paid API or upload private assets to an external provider.
- Record provenance and licenses for models, textures, and audio.

## Planned interfaces

- Blender Python API for procedural scene work, rig operations, validation, and exports.
- GLB/glTF and FBX interchange exports where feature support permits.
- Facial animation via rig controls and/or morph targets.
- Audio-driven lip-sync as a replaceable adapter; users may supply recorded dialogue.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Input modes and automated pipeline](docs/INPUTS_AND_PIPELINE.md)
- [Character package contract](docs/CHARACTER_PACKAGE.md)
- [Blender workflow](docs/BLENDER_WORKFLOW.md)
- [Blender rig builder](docs/BLENDER_RIG_BUILDER.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## Important limitations

Image-to-3D reconstruction quality, topology, anatomy detection, and auto-rigging depend on the selected models and compute. A single flat image cannot reliably reveal hidden anatomy; multiple consistent views are preferred. The pipeline must expose uncertainty and validation failures rather than label uncertain outputs production-ready.

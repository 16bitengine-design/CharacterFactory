# CharacterFactory

**Create once. Rig once. Animate endlessly. Reuse across movies.**

CharacterFactory is an open-source-first production pipeline for creating reusable digital actors from either a text brief or an existing 2D reference. Its target deliverable is a documented, validated character package with body and facial controls, speech/lip-sync support, animation-ready actions, and portable exports.

## Production stages

1. **2D design** — character brief, identity record, turnaround/reference views, and visual consistency checks.
2. **3D reconstruction** — image/brief-to-mesh adapter, topology and material checks, and editable source scene.
3. **Body rigging** — anatomy-specific skeleton templates, skinning, deformation checks, and retargeting profile.
4. **Face and speech** — facial controls or morph targets, viseme set, audio-to-viseme timing, and expression library.
5. **Performance library** — reusable locomotion, gestures, reactions, interaction actions, and animation naming conventions.
6. **Validation and export** — automated test report plus source and interchange formats.

A character is **not complete** just because a mesh and armature exist. Completion requires configured tests for body movement, facial expression, speech/viseme coverage, export, and identity/continuity metadata.

## Current status

The product contract supports both text-to-character creation and existing-image-to-character reconstruction, with both paths converging on one automated actor pipeline. The current implementation is still foundational: it validates manifests and rig definitions and exports already-authored Blender scenes. Text-driven design generation, image-to-3D reconstruction, automatic rig construction/skinning, end-to-end orchestration, and audio-driven lip-sync are not yet implemented.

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
- [Character package contract](docs/CHARACTER_PACKAGE.md)\n- [Blender workflow](docs/BLENDER_WORKFLOW.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## Blender integration\n\nThe current `blender-export` command validates configured mesh/armature links, required bones, required facial shape keys, and animation-data presence before exporting editable `.blend`, `.glb`, and `.fbx` files plus a JSON report. See [the Blender workflow](docs/BLENDER_WORKFLOW.md) for the export specification and exact requirements. Blender must be installed separately.\n\n## Important limitations

Image-to-3D reconstruction quality, topology, anatomy detection, and auto-rigging depend on the selected models and compute. A single flat image cannot reliably reveal hidden anatomy; multiple consistent views are preferred. The pipeline must expose uncertainty and validation failures rather than label uncertain outputs production-ready.

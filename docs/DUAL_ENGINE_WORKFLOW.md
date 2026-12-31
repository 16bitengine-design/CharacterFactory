# Dual-engine workflow: Blender + Bloodshot

## Purpose

CharacterFactory uses Blender and Bloodshot together. Neither is a universal replacement for the other, and neither is mandatory for every stage.

## Responsibility map

| Work | Default engine | Notes |
|---|---|---|
| Character mesh, topology, UVs and detailed materials | Blender | Preserve editable source. |
| Anatomy-specific armature, skinning and corrective deformation | Blender | Validate weights and deformation before hand-off. |
| Facial controls, morph targets and reusable actor rig | Blender | Export only after target-format tests. |
| Procedural props, environments and stylized geometry | Bloodshot or Blender | Choose by complexity and downstream needs. |
| Shot-time acting, deterministic motion and camera work | Bloodshot | Prefer time-addressable code and seeded variation. |
| Cloth, particles, fluids, destruction and other effects | Either | Select by supported solver, quality and performance. |
| Lighting, path tracing and rendering | Either | Benchmark the actual scene. |
| Compositing, editing, sound design and mix | Bloodshot | Blender remains available for specialist scene work. |
| Actor package, validation policy and orchestration | CharacterFactory | Engine-neutral source of truth. |

## Actor hand-off

1. CharacterFactory creates or receives the character identity record and approved references.
2. The selected design/reconstruction provider creates geometry and materials.
3. Blender prepares the reusable actor: anatomy-specific rig, skin weights, face controls, visemes or a documented non-human speech mechanism, and reusable actions.
4. Blender exports a candidate GLB/glTF interchange asset while preserving the editable Blender source.
5. A Bloodshot import fixture verifies the exact features required: hierarchy, transforms, skinning, animation clips, morph targets, materials, scale and coordinate conventions.
6. Bloodshot authors or renders the shot using the validated actor, adding procedural scene elements, motion, effects, edit and sound.
7. CharacterFactory collects engine logs, versions, licenses, validation reports and deliverables.

A failed or unsupported feature must stop the hand-off or trigger a declared fallback. Never silently flatten a skeleton, drop morph targets, bake away needed controls, or replace a material with an unreported approximation.

## Capability-driven selection

Each engine adapter must expose its exact version/commit, OS and architecture, CPU/GPU backend, runtime requirements, supported formats and feature-level support, known limitations, deterministic settings, output paths, logs and validation evidence.

The orchestrator chooses an engine per stage only after probing the installed build. A documented feature is not production-compatible until a fixture passes on the target worker.

## Platform and maturity

Bloodshot is early-stage software. Its v0.1.1 release notes list standalone builds for macOS arm64 and Linux x86-64; Windows x64 is described as experimental and source-build based. CharacterFactory should target a tested Linux x86-64 worker for the first automated dual-engine path. Do not promise a turnkey Windows setup until it has been tested on the actual Windows version and hardware.

## First interoperability fixture

Create a deliberately small test actor containing a root and two deform bones, a skinned mesh with known weights, one short animation clip, two facial morph targets if supported, one textured material, and known scale/axis markers.

Export from Blender, load and render in Bloodshot, then compare the result and report every preserved, transformed, or unsupported feature. Passing this fixture is the gate before using the interchange path for production characters.

## Sources of truth

- Character identity, stable IDs, provenance and stage status: CharacterFactory manifest.
- Editable character geometry and rig source: Blender source scene plus linked assets.
- Shot logic, time-based performance, edit and sound: Bloodshot source project.
- Interchange GLB/glTF: generated bridge asset, never the sole editable source.

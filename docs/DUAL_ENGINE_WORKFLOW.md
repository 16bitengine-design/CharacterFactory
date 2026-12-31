# Dual-engine workflow: Blender + Bloodshot

## Purpose

CharacterFactory uses Blender and Bloodshot together. Neither is a universal replacement for the other, and neither is mandatory for every stage.

## Responsibility map

| Work | Default engine | Notes |
|---|---|---|
| Character mesh, topology, UVs and detailed materials | Blender | Preserve editable source. |
| Anatomy-specific armature, skinning and corrective deformation | Blender by default; Bloodshot for supported native rigs | Validate weights and deformation; do not force every anatomy into Bloodshot's documented humanoid performance rig. |
| Facial controls, morph targets and reusable actor rig | Blender | Export only after target-format tests. |
| Procedural props, environments and stylized geometry | Bloodshot or Blender | Choose by complexity and downstream needs. |
| Shot-time acting, deterministic motion and camera work | Bloodshot | Prefer time-addressable code and seeded variation. Bloodshot also has native character rigging, visemes, skinning and performance-capture systems. |
| Cloth, particles, fluids, destruction and other effects | Either | Select by supported solver, quality and performance. |
| Lighting, path tracing and rendering | Either | Benchmark the actual scene. |
| Compositing, editing, sound design and mix | Bloodshot | Blender remains available for specialist scene work. |
| Actor package, validation policy and orchestration | CharacterFactory | Engine-neutral source of truth. |

## Actor hand-off

1. CharacterFactory creates or receives the character identity record and approved references.
2. The selected design/reconstruction provider creates geometry and materials.
3. CharacterFactory selects the rigging route per anatomy. Blender is the default for custom anatomy and detailed facial controls. Bloodshot's native character rig/performance pipeline is an alternative where its supported rig model and motion representation fit.
4. Export a candidate GLB/glTF actor and preserve the editable Blender source or Bloodshot source project. Bloodshot documents GLB/glTF scene import and a character-performance path that produces skinned GLB plus a motion track.
5. A Bloodshot fixture verifies the exact features required: hierarchy, transforms, skinning, animation clips, morph targets/visemes, materials, scale and coordinate conventions.
6. Bloodshot authors or renders the shot using the validated actor, adding procedural scene elements, motion, effects, edit and sound.
7. CharacterFactory collects engine logs, versions, licenses, validation reports and deliverables.

A failed or unsupported feature must stop the hand-off or trigger a declared fallback. Never silently flatten a skeleton, drop morph targets, bake away needed controls, or replace a material with an unreported approximation.

## Capability-driven selection

Each engine adapter must expose its exact version/commit, OS and architecture, CPU/GPU backend, runtime requirements, supported formats and feature-level support, known limitations, deterministic settings, output paths, logs and validation evidence.

The orchestrator chooses an engine per stage only after probing the installed build. A documented feature is not production-compatible until a fixture passes on the target worker.

## Platform and maturity

Bloodshot is early-stage software and changes quickly before 1.0. The current public release notes describe a standalone macOS arm64 CLI; Linux x86-64 and Windows x64 are supported through source/headless builds, with Windows still experimental. The source setup guide documents Linux and Windows toolchain setup. CharacterFactory should probe the installed build rather than infer availability from OS alone. Bloodshot's architecture documents native character rigging, visemes, skinning, locomotion/dynamics and performance capture; its performance path exports a default 21-joint skin, while the motion stream uses a 22-joint carry-rig vocabulary (18 body joints, Root, two clavicles and Box); use this humanoid system selectively rather than treating it as a universal anatomy system. Do not promise a turnkey Windows setup until it has been tested on the actual Windows version and hardware.

## Bloodshot project runner

`character-factory bloodshot-render --checkout PATH --film NAME --output FILE` invokes the Bloodshot source checkout launcher. It runs `verify NAME` first, stops if verification fails, then runs `render NAME FILE` and requires a non-empty output file. On Windows the default launcher is `scripts/bloodshot.cmd`; on POSIX it is `scripts/bloodshot`. A custom launcher can be supplied with `--launcher`.

This runner proves only that a Bloodshot project verifies and renders. It does not prove that Blender character assets have been imported or that rigging, skinning, morph targets, or animation survive interchange.

## Verified interoperability boundary (2026-12-31)

The current Bloodshot source documents two different capabilities that must not be conflated:

- `Geometry3D.glb(bytes)` loads a local mesh library and `glb_scene(...)` places static scene geometry/materials. The current importer only declares POSITION, NORMAL, TEXCOORD_0, COLOR_0 and _GENERATED vertex attributes; it does not consume JOINTS_0/WEIGHTS_0. More decisively, `glb_scene`'s node-transform path explicitly errors when a node has a `skin`. Therefore the current generic scene importer cannot load a normally skinned Blender actor. It also does not establish animation-clip or morph-target playback.
- Bloodshot's `performance mocap` path produces `capture.glb` with a 21-joint skin and a separate `capture.motion` stream using 22 named joints. Its optional custom-mannequin path accepts a skinned Mixamo T-pose FBX, ignores that FBX's animation and textures, fits the surface/weights to Bloodshot's capture skeleton, and applies a matte finish. It is therefore a retargeted mesh workflow, not a lossless Blender actor importer.

Consequently, CharacterFactory must currently treat Blender-to-Bloodshot actor transfer as **unproven**. Do not mark a Blender actor as Bloodshot-ready merely because its GLB mesh renders. Do not promise preservation of custom skeletons, animation clips, materials, or visemes through the mannequin path.

## First interoperability fixture

Build two separate, explicitly reported tests:

1. **Geometry fixture:** export a small Blender actor with a known mesh, UVs, material, scale and axis markers. Import it through Bloodshot's documented GLB scene/geometry API and render a frame. Compare geometry, transforms, UV/material appearance and coordinate conventions. This fixture says nothing about skeletal playback.
2. **Performance fixture:** exercise Bloodshot's documented 21-joint capture skin and 22-joint motion stream with a supported mannequin input and its separate motion track. Verify the skinned GLB and motion track in Bloodshot's own playback path. Record the fixed-rig mapping and the documented loss of source animation/textures. Do not use this as evidence that Blender custom armatures or visemes survive.

Only add a combined Blender-actor hand-off after a real fixture demonstrates hierarchy, skin weights, animation, morph targets/visemes, materials, scale and coordinate conventions. Report every preserved, transformed, unsupported and untested feature separately. Passing a static geometry fixture is not the gate for production animation.

## Upstream implementation references

These links are pinned to the Bloodshot development source inspected for this boundary; re-check them when updating the adapter because the project is pre-1.0:

- [Generic glTF importer](https://github.com/anomalyco/bloodshot/blob/dev/src/geometry/io/gltf3d.blood) — the `GlbAttributes` declaration and `glb_local` skin rejection define the current static-scene limitation.
- [Performance Studio guide](https://github.com/anomalyco/bloodshot/blob/dev/scripts/performance/README.md) — documents `capture.glb`, `capture.motion`, and the Mixamo T-pose FBX mannequin route.
- [Mannequin rebinding implementation](https://github.com/anomalyco/bloodshot/blob/dev/src/character/mesh/mannequin.blood) — maps Mixamo bones and weights to the fixed carry rig.
- [Carry-rig joint vocabulary](https://github.com/anomalyco/bloodshot/blob/dev/src/character/rig/performance_rig.blood) — declares the 22 named motion joints.

## Sources of truth

- Character identity, stable IDs, provenance and stage status: CharacterFactory manifest.
- Editable character geometry and rig source: Blender source scene plus linked assets.
- Shot logic, time-based performance, edit and sound: Bloodshot source project.
- Interchange GLB/glTF: generated bridge asset, never the sole editable source.

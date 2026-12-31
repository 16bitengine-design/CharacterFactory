# Dual-engine workflow: Blender + Bloodshot

## Purpose

CharacterFactory uses Blender and Bloodshot together. Neither is a universal replacement for the other, and neither is mandatory for every stage.

## Responsibility map

| Work | Default engine | Notes |
|---|---|---|
| Character mesh, topology, UVs and detailed materials | Blender | Preserve editable source. |
| Anatomy-specific armature, skinning and corrective deformation | Blender by default; Bloodshot for supported native rigs | Validate weights and deformation; do not force every anatomy into Bloodshot's documented 21-joint performance rig. |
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

Bloodshot is early-stage software and changes quickly before 1.0. The current public release notes describe a standalone macOS arm64 CLI; Linux x86-64 and Windows x64 are supported through source/headless builds, with Windows still experimental. The source setup guide documents Linux and Windows toolchain setup. CharacterFactory should probe the installed build rather than infer availability from OS alone. Bloodshot's architecture documents native character rigging, visemes, skinning, locomotion/dynamics and performance capture; its performance path currently describes a 21-joint rig, so use it selectively rather than treating it as a universal anatomy system. Do not promise a turnkey Windows setup until it has been tested on the actual Windows version and hardware.

## Bloodshot project runner

`character-factory bloodshot-render --checkout PATH --film NAME --output FILE` invokes the Bloodshot source checkout launcher. It runs `verify NAME` first, stops if verification fails, then runs `render NAME FILE` and requires a non-empty output file. On Windows the default launcher is `scripts/bloodshot.cmd`; on POSIX it is `scripts/bloodshot`. A custom launcher can be supplied with `--launcher`.

This runner proves only that a Bloodshot project verifies and renders. It does not prove that Blender character assets have been imported or that rigging, skinning, morph targets, or animation survive interchange.

## First interoperability fixture

Create a deliberately small test actor containing a root and two deform bones, a skinned mesh with known weights, one short animation clip, two facial morph targets if supported, one textured material, and known scale/axis markers.

Export from Blender, load and render in Bloodshot, then compare the result and report every preserved, transformed, or unsupported feature. Passing this fixture is the gate before using the interchange path for production characters.

## Sources of truth

- Character identity, stable IDs, provenance and stage status: CharacterFactory manifest.
- Editable character geometry and rig source: Blender source scene plus linked assets.
- Shot logic, time-based performance, edit and sound: Bloodshot source project.
- Interchange GLB/glTF: generated bridge asset, never the sole editable source.

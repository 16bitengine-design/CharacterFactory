# Architecture

## Pipeline
Text brief or supplied 2D art → identity/design record → concepts and turnaround → 3D reconstruction → mesh/material QA → anatomy classifier and rig template → body rig and deformation QA → facial rig/morph targets → visemes and expression library → motion/retarget profile → validation and exports.

## Components
- **Core/domain:** stable IDs, manifests, anatomy descriptions, asset provenance, stage states, validation results.
- **2D design adapter:** accepts text briefs or user-provided reference images; emits design records and view sets.
- **3D reconstruction adapter:** creates editable geometry and materials. Multi-view input is preferred; hidden surfaces inferred from a single image must be flagged.
- **Rigging adapter:** selects anatomy-specific skeletons, binds geometry, creates controls, and runs deformation tests.
- **Face/speech adapter:** facial controls or morph targets, viseme vocabulary, expression presets, and audio timing integration.
- **Motion adapter:** reusable actions and retargeting metadata independent of a particular film. The deterministic motion grammar supports explicit semantic role mappings with oscillation, pulse and phase-driven stance/swing gait-cycle patterns. Gait-cycle output is a timing primitive, not a foot-contact, balance or ground-reaction solver; anatomy-specific runtime review remains mandatory. See `examples/motion-grammar-gait-cycle.json` for a quadruped trot starter.
- **Export adapter:** editable source and interchange formats, followed by feature-preservation checks.

## Adapter contract
Each engine records provider/version, model/checkpoint and license, input/output paths, hardware/runtime requirements, confidence/warnings, deterministic settings when supported, and failure reason/logs. Process exit code alone is not proof of success; expected files and stage-specific checks must pass.

## Anatomy
Rig profiles are data-driven, not a single humanoid skeleton. Initial families: biped, quadruped, avian/winged, multi-limbed, serpentine, mechanical, and abstract/custom. Profiles can be composed (e.g. quadruped + wings + articulated tail).

## Movie-readiness
A reusable actor requires approved identity references, editable model/materials, anatomy-appropriate rig, body deformation and motion tests, facial expression controls, visemes or documented speech strategy, reusable actions, retarget metadata, export validation, and machine-readable evidence. Non-human speech may use beak/mandible movement, light patterns, display panels, or other anatomy-appropriate channels.

## Dual-engine execution
Blender and Bloodshot are complementary execution engines behind CharacterFactory adapters.

- **Blender owns detailed reusable character authoring by default:** mesh/topology, materials, anatomy-specific armatures for the full supported anatomy range, skinning, facial rigs, corrective shapes, editable source files, and interchange exports.
- **Bloodshot can also own character performance when its native rig model is appropriate:** its source documents 2D/3D rigs, visemes, skeletal solvers, locomotion/dynamics, skinning, BVH/performance capture, and skinned GLB plus motion-track output. Its default capture GLB carries a 21-joint skin, while its motion stream defines 22 named joints (including Root, clavicles and Box); do not assume that one rig is suitable for every multi-limbed, serpentine, mechanical, or abstract actor.
- **Bloodshot owns film/shot execution:** code-defined time-based acting, procedural geometry/effects, cameras, lighting, simulation, compositing, editorial assembly, audio mixing, deterministic frame rendering, and visual/audio QA.
- **CharacterFactory owns orchestration:** manifests, stable identity, provenance/licensing, capability probes, stage scheduling, validation policy, hand-off metadata, and final packages.

This is a default split, not a rigid restriction. Bloodshot can create procedural actors and 3D elements directly; Blender can handle shots or simulations when Bloodshot lacks a needed feature. The orchestrator selects an engine per stage only after a live capability probe and a tested interchange contract.

GLB/glTF is the first candidate boundary because Blender exports it and Bloodshot documents GLB/glTF mesh/scene import. But the current generic Bloodshot importer only declares POSITION, NORMAL, TEXCOORD_0, COLOR_0 and _GENERATED mesh attributes; it does not consume JOINTS_0/WEIGHTS_0, and its scene placement code explicitly errors when a node has a skin. Thus it is a static geometry/material path, not a skinned actor importer. Bloodshot's separate performance-capture path generates its own `capture.glb` with a 21-joint skin and a separate `capture.motion` stream containing 22 named joints. This does not make the generic GLB importer capable of loading Blender skinning. Its optional custom mannequin path accepts a Mixamo T-pose FBX, ignores source animation and textures, then fits the surface/weights to that fixed rig and applies a matte finish. This is a fixed-rig retargeting path, not lossless Blender interchange. As of 2026-12-31, Blender-to-Bloodshot custom-rig, animation, material and viseme preservation remains unproven. Keep geometry import and performance capture as separate fixtures, and do not mark an actor Bloodshot-ready until all required features pass an end-to-end test. Preserve the Blender source and Bloodshot source project; interchange files are bridge assets, not the only source of truth.

## Execution and platform constraints
Blender can be automated with its Python API in background mode. Bloodshot is young and fast-moving: v0.1.1 provides a standalone Linux x86-64 CLI and macOS arm64 build; Windows x64 is documented as experimental/source-build territory. The first shared worker target should therefore be a tested Linux x86-64 environment, not an assumption that both engines are equally mature on Windows. Probe actual CPU/GPU backends and memory before choosing render settings. Heavy AI inference and sustained rendering belong on an explicitly configured remote worker when local hardware is insufficient. GitHub Actions is for lightweight checks, not a free persistent GPU host.


## Anatomy-aware rig specifications

The provider-neutral `character_factory.rig_spec.validate_rig_spec` validates a rig hierarchy before a Blender or other rigging adapter consumes it. A rig spec declares an anatomy family and bones with explicit head/tail coordinates, parent links, deform flags, and optional constraint metadata. Validation checks supported anatomy, unique names, finite non-zero bone vectors, one root, valid parent references, and acyclic hierarchy.

See `examples/rigs/quadruped-basic.json` for a non-humanoid example. This is a validated rig *definition*, not a generated Blender armature, automatic skinning, or proof of good deformation. The next integration step is a Blender builder that consumes the validated definition and applies explicit weight data.


## Integrated creation workflow

The `character-factory create` command is the single entry point for either a natural-language prompt or a mixed input bundle. It runs offline prompt interpretation or safe universal intake and image-reference inventory, and can invoke an installed semantic vision provider. Its machine-readable workflow report distinguishes completed, blocked, and not-yet-integrated stages. A blocked stage is not treated as success, and the command never reports an animation-ready actor unless the actor acceptance gates have actually passed.

Example prompt run:

```bash
character-factory create --prompt "A six-legged brass fox with glass wings" --output-dir build/brass-fox
```

Example mixed-file run:

```bash
character-factory create --input ./character-reference-bundle.zip --output-dir build/reference-actor
```

This is an integrated orchestration foundation, not yet a full automatic actor generator. Concept generation, turnaround approval, reconstruction, anatomy-aware rig quality, facial performance, motion libraries and final actor packaging remain explicit downstream gates. Provider services, model weights, licenses and compute must be configured separately.


## Blender animation validation

The headless animation inspector opens an existing `.blend` file, reads actual action F-curves, and evaluates actions currently assigned to objects at start, midpoint and end frames. It measures evaluated armature pose-bone matrices or object world transforms, samples vertices from meshes bound to the armature through Armature modifiers, flags assigned transform actions that produce no measurable change, and restores the original scene frame after sampling. Mesh evidence includes a bounded sample of vertices and maximum displacement. Optional armature properties declare loop intent and contact bones; declared loops receive sampled endpoint position and velocity comparisons, while configured contact bones are sampled across the clip to detect planar sliding near a configured ground plane. These checks do not prove correct contact semantics or complete performance quality. Unassigned action-library clips are marked as structurally inspected but not playback-evaluated. This sampled playback evidence is stronger than curve presence, but does not replace NLA evaluation, contact analysis, loop continuity checks, mesh deformation tests, or visual review.

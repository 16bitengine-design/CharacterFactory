# Architecture

## Pipeline
Text brief or supplied 2D art → identity/design record → concepts and turnaround → 3D reconstruction → mesh/material QA → anatomy classifier and rig template → body rig and deformation QA → facial rig/morph targets → visemes and expression library → motion/retarget profile → validation and exports.

## Components
- **Core/domain:** stable IDs, manifests, anatomy descriptions, asset provenance, stage states, validation results.
- **2D design adapter:** accepts text briefs or user-provided reference images; emits design records and view sets.
- **3D reconstruction adapter:** creates editable geometry and materials. Multi-view input is preferred; hidden surfaces inferred from a single image must be flagged.
- **Rigging adapter:** selects anatomy-specific skeletons, binds geometry, creates controls, and runs deformation tests.
- **Face/speech adapter:** facial controls or morph targets, viseme vocabulary, expression presets, and audio timing integration.
- **Motion adapter:** reusable actions and retargeting metadata independent of a particular film.
- **Export adapter:** editable source and interchange formats, followed by feature-preservation checks.

## Adapter contract
Each engine records provider/version, model/checkpoint and license, input/output paths, hardware/runtime requirements, confidence/warnings, deterministic settings when supported, and failure reason/logs. Process exit code alone is not proof of success; expected files and stage-specific checks must pass.

## Anatomy
Rig profiles are data-driven, not a single humanoid skeleton. Initial families: biped, quadruped, avian/winged, multi-limbed, serpentine, mechanical, and abstract/custom. Profiles can be composed (e.g. quadruped + wings + articulated tail).

## Movie-readiness
A reusable actor requires approved identity references, editable model/materials, anatomy-appropriate rig, body deformation and motion tests, facial expression controls, visemes or documented speech strategy, reusable actions, retarget metadata, export validation, and machine-readable evidence. Non-human speech may use beak/mandible movement, light patterns, display panels, or other anatomy-appropriate channels.

## Execution
Blender is the open-source scene/rig/export workhorse and can be automated with its Python API in background mode. Heavy AI inference is separate: local when hardware permits or through an explicitly configured remote worker. GitHub Actions is for lightweight checks, not a free persistent GPU host.


## Anatomy-aware rig specifications

The provider-neutral `character_factory.rig_spec.validate_rig_spec` validates a rig hierarchy before a Blender or other rigging adapter consumes it. A rig spec declares an anatomy family and bones with explicit head/tail coordinates, parent links, deform flags, and optional constraint metadata. Validation checks supported anatomy, unique names, finite non-zero bone vectors, one root, valid parent references, and acyclic hierarchy.

See `examples/rigs/quadruped-basic.json` for a non-humanoid example. This is a validated rig *definition*, not a generated Blender armature, automatic skinning, or proof of good deformation. The next integration step is a Blender builder that consumes the validated definition and applies explicit weight data.

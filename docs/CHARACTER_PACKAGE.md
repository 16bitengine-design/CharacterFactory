# Character package contract

Each character has a stable directory:

```text
characters/<character_id>/
  character.json
  design/{concept,turnaround,approved}/
  model/{source,textures}/
  rig/{body,face,profiles}/
  animation/{locomotion,gestures,expressions,interactions}/
  audio/{visemes}/
  exports/{glb,fbx,blend}/
  validation/report.json
```

## Identity
- `character_id` never changes when a design is revised.
- Store approved visual references and an identity lock.
- Never silently alter proportions, colours, markings, appendages, or signature features.
- Record source and license/provenance for every generated asset.

## Face and speech
Define the speech method. Conventional faces need jaw/mouth controls and a viseme mapping compatible with the chosen lip-sync engine. Include neutral, happy, sad, angry, surprised, fear, and character-specific expressions. Stylised/non-humanoid faces map these concepts to their own anatomy. Accept supplied audio and timed phoneme/viseme cues; do not require a particular TTS vendor.

## Validation states
- `not_run`: no validation performed.
- `failed`: one or more required checks failed.
- `needs_review`: automated checks passed but visual/performance review remains.
- `passed`: all configured automated checks passed and required review is recorded.

Never mark a character passed without evidence for required body, face, speech, animation, and export checks.


## Evidence-gated ZIP assembly

A reusable actor ZIP is created only by `character-factory package-actor` after the character manifest, asset inventory, validation evidence and recorded human review pass. The manifest's `package_files` entries each declare a unique role, safe relative path, source and license reference. Required roles cover identity lock, approved design reference, model source, rig specification, editable Blender project, GLB export, motion library, facial rig, viseme map and facial runtime report.

The validation report must match the character ID, contain an approved review with reviewer and timestamp, and pass all seven required checks: body deformation, locomotion, facial expressions, viseme coverage, audio lip-sync, multi-character interaction and export round-trip. Each check must cite evidence files included in the package. The GLB is independently inspected for skin binding, animation channels, morph targets and materials. The facial runtime report must match the character ID and anatomy, enumerate every declared facial control, expression and viseme, prove each control changes evaluated geometry, prove each non-neutral pose changes geometry (or is explicitly neutral-equivalent), and verify restoration of the original facial state.

```bash
character-factory package-actor \
  --manifest characters/clockwork-fox/character.json \
  --validation-report characters/clockwork-fox/validation/report.json \
  --output build/clockwork-fox.actor.zip
```

Package assembly validates supplied evidence and GLB structure; it does not fabricate missing evidence or rerun visual/performance tests. An approved review is required, and license references are preserved rather than legally adjudicated.


## Motion library contract

The `motion_library` package asset is a JSON manifest (schema version `1.0`) with a stable character ID, supported anatomy families, reusable clips and optional retarget profiles. Each clip records a unique ID and Blender action name, category (`locomotion`, `gesture`, `expression`, `interaction`), frame range, FPS, keyframe count, loop verification, root-motion convention and anatomy applicability.

Run the metadata gate independently:

```bash
character-factory validate-motion-library animation/motion-library.json --character-id clockwork-fox
```

Package assembly now runs this validator automatically. It rejects missing category coverage, duplicate action names, unverified seamless loops, invalid retarget anatomy and character-ID mismatches. The facial-rig package gate also requires an anatomy-specific phoneme-to-viseme map and a matching Blender runtime report. The runtime report is checked against the exact declared control/expression/viseme inventory; incomplete coverage is rejected.


## Blender action-curve runtime inspection

Before accepting an animation library, inspect the actual saved Blender project with `character-factory blender-validate-animation <actor.blend>`. The report lists each action's curves and keyframes, then samples assigned actions at the start, midpoint and end frames to measure object or armature-bone transform changes. It also samples a bounded set of vertices from meshes bound through Armature modifiers and records maximum displacement. Assigned transform actions that do not move fail; unassigned library clips are labelled not evaluated. Optional armature metadata can declare looping and contact bones. The validator compares sampled start/end pose and mesh positions plus first/last sampled velocities for declared loops, and samples configured contact bones through the clip to detect sliding near the configured ground plane. This is evidence for endpoint position/velocity agreement and bounded planted-foot checks, not proof of correct contact semantics or anatomically correct motion.

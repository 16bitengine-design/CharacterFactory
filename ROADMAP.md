# Roadmap

## Input intake — first foundation implemented
- [x] Accept individual files, folders and mixed ZIP bundles without requiring a known extension.
- [x] Preserve originals, inventory MIME/category/size/SHA-256 and safely extract ZIPs with traversal and size protections.
- [x] Extract basic UTF-8 text, CSV and JSON previews.
- [x] Add bounded DOCX/PPTX/XLSX/ODT/EPUB text and table extraction adapters.
- [x] Add optional PDF text extraction and raster image metadata adapters.
- [x] Add WAV metadata, optional FFprobe video metadata and GLB structural inspection during intake.
- [ ] Add scanned-PDF OCR, image understanding, vector SVG interpretation, audio transcription and richer FBX/OBJ/USD scene parsing.
- [ ] Add TAR/7z/RAR and nested-archive support with equivalent security controls.
- [ ] Add streaming intake, configurable quotas, duplicate detection and content-level provenance/license extraction.

## Foundation — implemented
- [x] Character manifest validation and example package contract.
- [x] Provider-neutral stage contracts and output-file verification.
- [x] Anatomy family registry for biped, quadruped, avian, winged, serpentine, multi-limb, mechanical, and abstract actors.
- [x] Headless Blender scene validation/export bridge for authored scenes.
- [x] Targeted Blender bone-deformation and shape-key-effect probes, plus action-presence and minimum vertex-weight assignment checks.
- [x] Core Python tests in GitHub Actions.
- [x] Validated rig-specification schema and procedural Blender armature hierarchy builder.

## Dual-engine foundation — architecture defined; adapter work pending
- [x] Adopt Blender and Bloodshot as complementary, capability-selected engines.
- [x] Define Blender character-authoring and Bloodshot shot/performance responsibilities.
- [x] Add a Bloodshot project runner that verifies a film before rendering and checks the output file exists.
- [ ] Add Bloodshot installation/version/platform capability reporting and a native actor-performance adapter.
- [x] Add a dependency-free GLB structural inspector and CLI feature gates for skin bindings, animation channels, morph targets, materials and Bloodshot's static-scene constraints (structural presence only; no runtime-quality claim).
- [ ] Build a Bloodshot GLB geometry-only fixture and report mesh/material/transform preservation separately from rig support.
- [ ] Exercise Bloodshot's 21-joint capture skin and 22-joint motion stream with its supported mannequin input and separate `capture.motion` track; record that the custom-mannequin route ignores source animation/textures and retargets to the fixed rig.
- [ ] Prove Blender-to-Bloodshot custom-rig interchange with a skinned, animated fixture and facial morph targets/visemes before claiming actor compatibility.
- [ ] Evaluate Bloodshot's native humanoid performance rig against representative biped and quadruped actors; document which anatomy families it supports without distortion.
- [ ] Test hierarchy, skinning, animation, morph targets, materials, scale and coordinate conventions; report preserved, transformed, unsupported and untested features explicitly.
- [ ] Add deterministic Bloodshot render and audio-QA smoke tests on a supported Linux worker.

## Next: authored actor validation
- [ ] Improve skin-weight quality checks beyond minimum vertex-group assignment.
- [x] Add opt-in mesh-topology-aware smoothing for generated spatial weights, preserving normalized weights and the configured influence cap; smoothing remains a geometric regularizer, not anatomy inference.
- [ ] Add Blender runtime fixtures that compare joint deformation quality with and without smoothing on representative anatomical meshes.
- [x] Add a reusable motion-library schema and validator for unique actions, locomotion/gesture/expression/interaction coverage, keyframe metadata, loop verification, root-motion conventions and anatomy retarget profiles.
- [x] Add a headless Blender runtime inspector for real action F-curves, keyframe counts and finite numeric values.
- [x] Evaluate assigned Blender actions at start/midpoint/end frames, measure object/pose-bone movement and bounded skinned-mesh vertex displacement, and fail transform actions that produce no measurable movement (unassigned clips remain structural-only).
- [x] Add optional declared-loop endpoint position/velocity checks and configured contact-bone sampling to detect planted-foot sliding near a declared ground plane (does not yet assess full gait semantics or foot locking).
- [ ] Validate cross-engine retargeted performance and animation playback.
- [x] Add anatomy-neutral facial feature/control manifests with expression pose and baseline viseme coverage validation.
- [x] Require a valid facial-rig manifest and anatomy-specific phoneme map during reusable actor package assembly.
- [x] Add Blender runtime tests proving declared bone and shape-key controls produce evaluated geometry deformation, expression/viseme poses change geometry (with explicit neutral-pose handling), and original facial state is restored.
- [x] Require a matching, passed Blender facial runtime report in reusable actor packages, including per-control and per-pose geometry evidence and neutral-state restoration.
- [x] Exercise a driver-backed custom-property control that drives a shape key in the Blender runtime fixture.
- [ ] Extend facial runtime tests to corrective shapes, multiple facial meshes and mirrored controls.
- [ ] Validate semantic expression readability and anatomy-specific viseme quality.
- [ ] Add export round-trip checks in Blender for GLB and FBX.
- [x] Add evidence-gated reusable actor ZIP assembly requiring asset provenance, approved review, seven actor acceptance checks and GLB structure gates.

## Next: automated creation from both input modes
- [ ] Implement manifest source modes for text descriptions and one-or-more 2D reference images.
- [x] Define an installable semantic vision provider interface with evidence attribution and confidence validation.
- [x] Add a multi-view identity consistency gate that flags provider-declared invariant-feature conflicts and blocks reconstruction until reviewed.
- [ ] Add a production vision provider and evaluate identity/anatomy accuracy on multi-view character references.
- [x] Add an integrated, fail-closed creation workflow command that connects prompt preview or universal intake/reference inventory, optionally runs semantic vision, and records every downstream dependency gate.
- [x] Connect configured Hunyuan3D-compatible reconstruction to the create orchestrator with an explicit reference-approval gate, provenance manifest and GLB inspection.
- [x] Connect supplied anatomy-specific Blender rig specifications to create, generate opt-in spatial weights, save editable .blend projects and export GLBs behind structural skin checks (weights remain heuristic).
- [x] Connect supplied anatomy-specific facial manifests to Blender runtime geometry-response validation and integrate configured phoneme alignment, viseme compilation, Blender action generation and post-lip-sync facial checks.
- [ ] Prove perceptual acting/audio quality and complete actor packaging with real rendered assets and multi-character evidence.
- [x] Add a Hunyuan3D-compatible image-to-3D HTTP adapter with GLB structure/mesh validation and model-license provenance (geometry only; not actor-ready).
- [ ] Integrate replaceable text-to-design and additional image-to-3D providers with license/provenance records.
- [ ] Instantiate rig constraints and connect anatomy-specific rig templates to generated meshes.
- [x] Add opt-in nearest-deform-bone spatial skin-weight generation with normalized influences and unweighted-vertex reporting (heuristic only).
- [x] Add explicit per-mesh bone allowlists to prevent cross-region influences when the mesh-part assignment is known.
- [ ] Develop automatic mesh-part classification, anatomy-aware skin-region weighting and deformation-aware correction.
- [ ] Add facial rig generation and anatomy-aware speech mechanisms.
- [x] Add a pluggable phoneme/forced-alignment provider entry-point contract and CLI execution adapter.
- [x] Validate supplied phoneme timestamps and compile anatomy-specific viseme control timelines with configurable linear coarticulation transitions that respect silence gaps.
- [x] Apply compiled viseme timelines as native Blender armature/shape-key/custom-property actions with action-curve evidence and non-destructive output handling.
- [x] Attach the supplied dialogue audio to Blender VSE and verify decoded audio duration against the alignment timeline.
- [x] Add a local Montreal Forced Aligner adapter that consumes an explicit transcript, dictionary and acoustic model and parses phone-level TextGrid intervals; actual model/runtime evaluation and per-model license review remain deployment checks.
- [ ] Run and verify MFA against a real recording/model bundle and assess phone-boundary quality across supported languages and anatomy families.
- [ ] Verify audio playback synchronization, coarticulation, dialogue timing and rendered lip-sync quality across anatomy families.

## Single-prompt user experience
- [x] Add a one-command natural-language prompt preview that preserves the prompt and emits a structured character design brief.
- [x] Expose the integrated prompt/reference workflow as `character-factory create` and exercise its one-prompt entry point in CI (provider-driven full actor orchestration remains outstanding).
- [x] Connect the one-prompt create command to configured ComfyUI concept generation and reference-conditioned turnaround workflows, saving images and manifests; visual approval remains a gate.
- [ ] Connect prompt interpretation to additional text-to-design providers and evaluate generated concept/turnaround identity quality.
- [x] Continue from configured concept/turnaround output into gated 3D reconstruction, retaining an explicit unreviewed override and never bypassing identity conflicts.
- [x] Continue from configured reconstruction through supplied anatomy-specific rigging and structurally verified skinned GLB export (visual deformation review still required).
- [x] Continue through supplied facial controls, viseme timeline compilation, audio alignment and Blender lip-sync action generation with runtime geometry checks.
- [ ] Complete rendered performance review, locomotion/multi-character tests and reusable actor package acceptance.

## Production readiness
- [x] Define reusable anatomy-aware motion-library manifests and cross-check declared clips against real Blender action names, frame ranges, curves and keyframe counts.
- [x] Create actual reusable Blender motion actions from explicit anatomy-specific pose keyframes and verify action/F-curve creation in the Blender runtime fixture.
- [x] Add deterministic semantic-role motion grammar synthesis from explicit anatomy-to-bone mappings and high-level oscillate/pulse action intents; integrate generation into the one-command create workflow.
- [ ] Synthesize physically plausible choreography, solve contacts/balance/collisions, generate reusable interaction libraries and implement validated cross-anatomy retargeting profiles.
- [ ] Add multi-character interaction and collision/space validation.
- [ ] Add visual continuity and identity-lock checks across revisions.
- [ ] Validate target-application compatibility and publish per-format capability reports.

A stage is not marked complete until its outputs exist and its declared validation tests pass. Structural validation alone is not proof of animation quality.


## Multi-mesh rigging foundation
- [x] Add a validated mesh-part manifest with explicit weighted and rigid attachment policies.
- [x] Process multiple named Blender mesh objects without guessing their roles.
- [x] Support per-part deform-bone allowlists and rigid bone attachment.
- [ ] Add automatic mesh-part classification and confidence/evidence reporting.
- [ ] Add Blender runtime fixtures covering rigid attachment transforms, weighted deformation, and export/re-import behaviour.

## Blender rig runtime verification

- [x] Add a headless Blender fixture that exercises weighted mesh deformation and rigid bone-parented mesh movement under a posed bone.
- [x] Add a CLI runner that validates the Blender runtime report and fails closed when checks are missing.
- [x] Configure a dedicated Blender-enabled GitHub Actions job for the fixture and JSON report upload.
- [x] Obtain a passing Blender runtime result and uploaded report (Blender 5.0.1; weighted deformation, rigid bone-parented mesh movement, and GLB export/re-import checks passed in CI).
- [x] Expand runtime fixtures to multi-bone deformation and GLB export/re-import checks for armature, skin binding, bone names and vertex groups.
- [ ] Expand runtime fixtures to realistic joint regions, animation clips, morph targets, materials and round-trip fidelity checks.


## Reusable motion verification
- [x] Add an integrated `create` stage for optional motion-library manifests.
- [x] Cross-check every declared motion clip against real Blender action inventory, frame range, curve and keyframe evidence.
- [x] Require Blender runtime endpoint position/velocity evidence for clips declared as seamless loops.
- [ ] Generate or import authored locomotion, gesture, expression and interaction action libraries automatically.
- [ ] Validate body deformation, root-motion consistency, contacts and scene interaction for every reusable action.
- [ ] Implement anatomy-specific retargeting and verify source-to-target playback and deformation across representative families.


## Anatomy-specific motion authoring
- [x] Define an explicit motion-authoring manifest with character/anatomy identity, clip categories, frame numbers and named-bone transform channels.
- [x] Validate finite transform values, strict frame ordering, supported channels and declared loop endpoint pose equality.
- [x] Add a Blender action authoring script that creates separate named actions, rejects missing bones and refuses to overwrite existing action names.
- [x] Expose authoring through `blender-author-motion` and integrate it as an optional stage in `create`.
- [x] Exercise the actual authoring script inside the Blender runtime smoke fixture and require action/F-curve creation evidence.
- [ ] Add runtime motion playback, deformation and contact checks for every generated clip; current runtime fixture only proves action creation on a synthetic rig.
- [ ] Generate choreography from semantic action intents and anatomy-specific motion grammars without requiring hand-authored bone keyframes.


## Semantic-role motion grammar
- [x] Define semantic role mappings to explicit bone/channel/axis targets, neutral values, amplitudes and phase offsets.
- [x] Generate deterministic sampled oscillation and pulse keyframes from named action intents.
- [x] Reject unknown role references, conflicting target channels, invalid cycles and unsafe numeric inputs.
- [x] Connect generated motion manifests to Blender action authoring through the integrated creation workflow.
- [x] Add an avian/quadruped-neutral CLI path and quadruped example grammar.
- [x] Add a phase-offset stance/swing gait-cycle grammar pattern with configurable duty factor and a quadruped trot starter example.
- [ ] Add anatomy-aware locomotion grammars with gait phase, stance/swing, foot locking, wing aerodynamics, serpentine propagation and mechanical constraints.
- [ ] Add anatomy-aware locomotion grammars with gait phase, stance/swing, foot locking, wing aerodynamics, serpentine propagation and mechanical constraints.
- [ ] Add physical balance/contact solvers, secondary motion, interaction choreography and semantic acting evaluation.

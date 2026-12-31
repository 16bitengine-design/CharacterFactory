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

Both text-to-character creation and existing-image-to-character reconstruction are core product routes converging on one actor pipeline. The integrated `create` command can run configured ComfyUI concept/turnaround generation, gated Hunyuan3D-compatible reconstruction, supplied anatomy-specific Blender rigging, supplied anatomy-neutral facial controls, provider-driven phoneme alignment, viseme timeline compilation, Blender lip-sync action generation, and post-lip-sync facial geometry checks. Reusable motion manifests can also be cross-checked against actual Blender action names, frame ranges, curves and keyframe counts; declared loops require runtime endpoint evidence. Spatial skin weights remain heuristic and require visual deformation review. Live ComfyUI/Hunyuan3D/MFA services and models are external dependencies. No live provider inference or perceptual acting-quality certification is implied, and actor packaging remains blocked until independent evidence and recorded human approval satisfy all acceptance checks.

## Quick start

Requires Python 3.11 or newer.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"
character-factory validate examples/character-minimal.json
character-factory inspect-glb build/actor.glb --require-skin --require-animation --require-materials
pytest
```

## Give CharacterFactory one prompt

Create an inspectable design preview from one natural-language prompt:

```bash
character-factory prompt-preview "Create a mysterious mechanical fox with six articulated tail segments, glowing turquoise eyes, a brass muzzle, and a small notch in its left ear. Make it cinematic and suitable for a 3D animated film." --output build/fox-design-preview.json
```

Or read the prompt from a UTF-8 text file:

```bash
character-factory prompt-preview --prompt-file character-prompt.txt --output build/character-design-preview.json
```

The command prints JSON and optionally saves it. It preserves the exact prompt, creates a structured design brief, records identity constraints, flags unresolved details and outlines the production stages. Anatomy classification is a keyword hint. This is an offline prompt preview, **not** generated concept art, a 3D model or an automatically rigged actor. See [the sample output](examples/prompt-preview-sample.json).

## Generate a real concept image from one prompt

CharacterFactory can submit one natural-language prompt to a configured ComfyUI server and save the generated image(s) and a JSON design manifest. ComfyUI is open-source software; generation still requires a running server, a compatible workflow, installed model weights and suitable compute. The repository does not bundle a model or promise free hosted GPU capacity.

Export a workflow from ComfyUI in **API format**, identify the positive text-encoder node ID (usually a CLIPTextEncode node), then run:

```bash
character-factory generate-concept "A mysterious mechanical fox with six articulated tail segments, glowing turquoise eyes, a brass muzzle, and a notch in its left ear. Cinematic 3D animated-film character." --workflow workflow_api.json --prompt-node 6 --output-dir build/fox
```

Optionally set `--negative-prompt-node` to a negative text-encoder node ID. Configure the server with `--server-url http://127.0.0.1:8188` or `CHARACTER_FACTORY_COMFYUI_URL`. The command waits for completion, downloads the output images and writes `character-design-preview.json`.

This generates concept artwork only. Consistent multi-view turnarounds, image-to-3D reconstruction, rigging and actor packaging remain separate pipeline stages. See [ComfyUI API workflow documentation](https://docs.comfy.org/development/comfyui-server/api-examples).

## Generate consistent turnaround views from an approved concept

After generating and approving one concept image, use it as a reference for front, side, back and three-quarter views:

```bash
character-factory generate-turnaround "A copper mechanical fox with turquoise eyes and six articulated tail segments." --reference-image build/fox/01-concept.png --workflow image_to_image_api.json --prompt-node 6 --image-node 15 --output-dir build/fox-turnaround
```

The supplied ComfyUI API workflow must contain a positive text encoder and a LoadImage node wired into an image-conditioned generation graph. CharacterFactory uploads the approved image and reuses it for each requested view. This improves identity continuity but does not guarantee identical geometry or markings; review the views before 3D reconstruction. See [pipeline details](docs/INPUTS_AND_PIPELINE.md).

## Accept mixed input files

CharacterFactory accepts individual files, folders, ZIP archives and mixed bundles. Known types are catalogued by category; unknown formats are still preserved for future adapters. Original files are retained, ZIP extraction is guarded against path traversal and archive bombs, and an intake report records SHA-256 fingerprints and parser status. Basic UTF-8 text, CSV and JSON previews plus bounded DOCX/PPTX/XLSX/ODT/EPUB extraction are supported. Optional extras add PDF text extraction and raster image metadata. WAV metadata, optional FFprobe video metadata and GLB structural inspection are also supported. OCR, image understanding, audio transcription and richer FBX/OBJ/USD parsing remain future adapters.

```bash
character-factory intake ./character-reference-bundle.zip --workspace ./work/clockwork-fox
character-factory intake ./brief-and-images --workspace ./work/new-character
```

See [Input modes and automated pipeline](docs/INPUTS_AND_PIPELINE.md) for supported categories and current limitations.

## Validate animation actions inside a Blender project

Inspect the saved actions in an authored .blend file using Blender in background mode:

```bash
character-factory blender-validate-animation characters/clockwork-fox/model/clockwork-fox.blend --report build/clockwork-fox-animation-report.json
```

The runtime inspector checks each action's F-curves and finite keyframe data, then evaluates actions assigned to scene objects at start, midpoint and end frames. For armatures it measures evaluated pose-bone matrix changes and samples vertices from meshes bound through Armature modifiers to measure actual skinned-mesh displacement. For other objects it measures world-transform changes. Assigned transform actions that produce no measurable movement fail. The report records sampled vertex counts and maximum displacement; this is a deformation signal, not proof of correct joint anatomy or attractive motion. Optional armature custom properties declare loop intent and contact-bone names/ground tolerances. Declared loops are checked for sampled start/end pose, mesh endpoint agreement and matching first/last sampled transform and mesh velocity. Configured contact bones are sampled across the clip to flag planar sliding while near the configured ground plane. These are bounded checks—not full-cycle contact semantics, foot locking, or visual review. Unassigned library clips are structurally inspected and explicitly reported as not playback-evaluated. This still does not prove convincing acting, foot contact, loop continuity, NLA playback, or facial performance.

## Validate anatomy-neutral facial rigs\n\nFacial manifests describe the actual articulation available to a character—lips, beak, muzzle, mandibles, tongue, eyelids or mechanical face plates. Controls explicitly target Blender bones, shape keys or custom properties. Expressions and baseline visemes are range-checked rather than forced onto a human template:\n\n```bash\ncharacter-factory validate-facial-rig examples/facial-rig-avian.json --character-id sample-avian-01\n```\n\nRun `character-factory blender-validate-facial-rig actor.blend facial-rig.json` to verify that the declared controls and poses change evaluated geometry and restore neutral state. This is geometry-response evidence, not proof of expression readability or rendered speech quality. See [the facial rig contract](docs/FACIAL_RIG.md).\n\n## Configured one-prompt design generation

Export two ComfyUI workflows in API format: one for a concept image and one for reference-conditioned turnaround views. Copy `examples/create-config.example.json`, set the workflow paths and node IDs to match your workflows, then run:

```bash
character-factory create --prompt "A clockwork marsh bird with translucent amber wings" --config create-config.json --output-dir build/my-character
```

The command now executes the configured concept and turnaround providers, saves their images and manifests, and records the paths in `creation-workflow.json`. Turnaround images are conditioned on the generated concept image. This encourages identity consistency but does not guarantee it. The workflow gates reconstruction on reference approval by default. Add a `reconstruction` config object to connect the Hunyuan3D-compatible service; `allow_unreviewed_reference` is false by default and any override is clearly recorded. A generated GLB is still only a geometry candidate, not an approved or reusable actor. ComfyUI, compatible models, custom nodes and GPU resources must already be installed and configured.

## Speech alignment and lip-sync

List installed alignment providers and inspect the [facial-rig/audio contract](docs/FACIAL_RIG.md):

```bash
character-factory list-phoneme-aligners
character-factory align-audio dialogue.wav --character-id actor-01 --provider montreal-forced-aligner --options mfa-options.json
character-factory compile-lipsync build/phoneme-alignment.json facial-rig.json --output build/lipsync-timeline.json
```

The built-in MFA adapter requires an exact transcript and compatible MFA dictionary/acoustic model, or an explicitly selected Hugging Face model. It does not download models automatically in legacy mode, transcribe speech, or certify alignment quality. MFA model and dictionary licenses must be checked individually.

## Inspect an exported actor GLB

The dependency-free inspector reports nodes, meshes, materials, skins/joints, animation clips, morph targets, textures and external asset references. Add `--require-skin`, `--require-animation`, `--require-morph-targets`, and/or `--require-materials` to make missing actor features fail the command. For the current Bloodshot generic GLB scene importer, use `--require-bloodshot-static-scene`; it rejects files containing skinning, animation clips or morph targets:

```bash
character-factory inspect-glb build/actor.glb --require-skin --require-animation --require-morph-targets --require-materials
character-factory inspect-glb build/static-actor.glb --require-bloodshot-static-scene
```

This checks GLB structure only. It does not prove good weights, correct deformation, facial quality, playback, or actual Bloodshot rendering. The static-scene flag is a fail-closed feature gate based on Bloodshot's documented importer limitations, not a runtime pass. See [the dual-engine workflow](docs/DUAL_ENGINE_WORKFLOW.md) for the separate runtime fixture gate.

## Reconstruct a 3D mesh from an approved image

CharacterFactory can call a running Hunyuan3D-compatible API server and validate the returned GLB:

```bash
character-factory reconstruct-3d build/fox-turnaround/01-front.png \
  --server-url http://127.0.0.1:8080 \
  --model-id tencent/Hunyuan3D-2 \
  --model-license "Tencent Hunyuan 3D 2.0 Community License Agreement" \
  --output-dir build/fox-3d
```

The server must be running separately. The adapter posts the image to `/generate`, saves the returned GLB, checks its GLB 2.0 structure and confirms that mesh primitives exist. It records model provenance and writes `reconstruction-report.json`.

**License warning:** Hunyuan3D-2 publishes the Tencent Hunyuan 3D 2.0 Community License Agreement. It is not simply a blanket non-commercial license: it defines a territory that excludes the EU, UK and South Korea, imposes conditions on redistribution and hosted services, and requires a separate license request when the stated monthly-active-user threshold exceeds one million. Review the current agreement and all model/dependency terms for your use case. The manifest deliberately records `license_status: review_required`; supplying a license label is not legal clearance.

This stage produces geometry, not a complete actor. The output still needs Blender mesh review, topology cleanup, anatomy-appropriate rigging, skin weights, facial controls and deformation tests. The model's official code and API instructions are available in [Tencent's Hunyuan3D-2 repository](https://github.com/Tencent-Hunyuan/Hunyuan3D-2) and [API guide](https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/docs/source/started/api.md).

## Build a rig hierarchy in Blender

With Blender installed:

```bash
character-factory blender-build-rig examples/rigs/quadruped-basic.json --blender blender --output build/quadruped-rig.blend
```

This creates the armature and a `.rig-report.json` report. To import the reconstructed GLB directly and opt into initial spatial skin weights, use `--input-glb` and `--generate-weights`:

```bash
character-factory blender-build-rig examples/rigs/quadruped-basic.json --input-glb build/fox-3d/reconstructed-character.glb --generate-weights --max-influences 4 --falloff-power 2.0 --output build/fox-actor.blend
```

The weights use nearest deform-bone segment distances and are a starting point only. `--allowed-bones` restricts a mesh part to a declared set of deform bones, preventing influences from unrelated regions. For example, an eye or armour mesh can be limited to `head` or `head,neck`. This does not automatically classify mesh parts or infer anatomy. Review and correct weights in Blender, then run deformation probes. See [the Blender rig builder guide](docs/BLENDER_RIG_BUILDER.md).

## Verify Blender rigging at runtime

With Blender installed, run a synthetic headless integration test of weighted deformation and rigid bone attachment:

```bash
character-factory blender-smoke-test --blender blender --report build/blender-rig-smoke-test.json
```

The command creates a test actor with lower, upper and head bones, checks that both lower and upper bones influence and deform the weighted body, verifies that a rigid eye follows its parent bone, tests facial bone/shape-key geometry response, checks expression and viseme poses, restores the original facial state, and exercises phoneme-to-viseme action generation. It then exports the actor to GLB, imports it into a clean Blender scene, and checks that the armature, skinned body, bone names and vertex groups survive. The JSON report records Blender version and measured displacements. This is a synthetic integration test, not a certificate of realistic anatomical skinning or complete actor fidelity. GitHub Actions runs it in a Blender-enabled job and uploads the report. For an existing actor, run `character-factory blender-validate-facial-rig actor.blend facial-rig.json --report build/facial-runtime-report.json`. Actor packaging now requires a passing, identity-matched facial runtime report as `facial_runtime_report` evidence.
\n## One-command creation workflow

Start a creation run with one prompt or an existing mixed-format input:

```bash
character-factory create --prompt "A small clockwork marsh bird with translucent amber wings and a lantern-like chest" --output-dir build/marsh-bird
```

The command writes a structured design brief and a `creation-workflow.json` report. For reference-file input it safely ingests the files, builds an image inventory and can run an installed semantic vision provider. The report records every blocked dependency rather than claiming that a concept image, 3D mesh, rig or reusable actor exists when those stages did not run. Configured ComfyUI concept/turnaround, Hunyuan3D-compatible reconstruction and supplied anatomy-specific Blender rigging can now run from this command when their services, rig specifications and dependencies are configured. A supplied anatomy-specific facial manifest can now be checked against real Blender geometry, and configured audio can pass through an installed phoneme aligner, viseme compiler and Blender lip-sync action generator. Final reusable actor packaging remains gated on broader acceptance evidence.

## Design principles

- Support humans, animals, machines, multi-limbed, winged, serpentine, and abstract anatomy.
- Preserve stable character IDs and approved visual identity across productions.
- Keep editable source assets alongside interchange exports.
- Use replaceable adapters; no single vendor lock-in.
- Prefer free/open-source components; document hardware, model-weight, license, and service constraints.
- Never silently substitute a paid API or upload private assets to an external provider.
- Record provenance and licenses for models, textures, and audio.

## Dual-engine strategy: Blender + Bloodshot

CharacterFactory uses both engines as complementary tools:

- **Blender** is the reusable character-asset workbench: detailed mesh/topology editing, materials, anatomy-specific armatures, skinning, facial rigs, corrective shapes, editable actor sources, and interchange exports.
- **Bloodshot** is the code-first performance and film workbench: deterministic shot-time animation, procedural 2D/3D elements, cameras, lighting, simulation, compositing, editing, sound design/mixing, rendering, and visual/audio QA. It also has native character-rig, skinning, motion-performance, and viseme capabilities that we can use where its rig model fits the actor.
- **CharacterFactory** owns shared character identity, manifests, stage orchestration, engine adapters, provenance, validation gates, and delivery packages.

The intended hand-off is a tested actor package from Blender (candidate GLB/glTF interchange, only after feature-level tests) into a Bloodshot shot. Bloodshot may also create procedural actors, props, effects, and environments directly. Blender remains available for assets or features Bloodshot cannot yet consume reliably. Engine choice is capability-driven per stage; no rig, morph target, material, or animation may be silently discarded.

See [Dual-engine workflow](docs/DUAL_ENGINE_WORKFLOW.md) for responsibilities, interchange rules, and platform constraints.

## Planned interfaces

- Blender Python API for procedural character assets, rig operations, skinning, validation, and exports.
- Bloodshot adapter for code-authored performances, deterministic rendering, simulation, compositing, editing, audio, and QA.
- GLB/glTF as the first candidate interchange boundary, with FBX and other formats only where tested feature support permits.
- Facial animation via rig controls and/or morph targets; verify actual Bloodshot import/consumption before relying on it.
- Audio-driven lip-sync and sound mixing as replaceable adapters; users may supply recorded dialogue.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Input modes and automated pipeline](docs/INPUTS_AND_PIPELINE.md)
- [Character package contract](docs/CHARACTER_PACKAGE.md)
- [Blender workflow](docs/BLENDER_WORKFLOW.md)
- [Blender rig builder](docs/BLENDER_RIG_BUILDER.md)\n- [Facial rig contract](docs/FACIAL_RIG.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## Important limitations

Image-to-3D reconstruction quality, topology, anatomy detection, and auto-rigging depend on the selected models and compute. A single flat image cannot reliably reveal hidden anatomy; multiple consistent views are preferred. The pipeline must expose uncertainty and validation failures rather than label uncertain outputs production-ready.


### Run configured 3D reconstruction from create

Add a `reconstruction` object to the same JSON config with `server_url`, exact `model_id`, `model_license`, optional `texture`, `seed` and `timeout_seconds`. The workflow chooses the front turnaround view where available, otherwise the concept/source image. It stores `reconstruction/reconstructed-character.glb`, the provider manifest and GLB inspection in `creation-workflow.json`.

Reconstruction is blocked by default until the reference identity gate passes. For explicitly unreviewed experiments only, set `allow_unreviewed_reference` to true; the report records that override and the model remains unreviewed. Identity conflicts cannot be overridden. The inference server, checkpoint and GPU are external dependencies, and model license review remains mandatory.


### Configure anatomy-specific rigging in create

After reconstruction, the same config can run Blender rigging. Add a rigging section with a rig spec whose `character_id` exactly matches the workflow ID and whose `anatomy_type` is explicit:

```json
{
  "rigging": {
    "spec": "rigs/my-character-rig.json",
    "mesh_parts": "rigs/my-character-mesh-parts.json",
    "blender": "blender",
    "generate_weights": true,
    "max_influences": 4,
    "falloff_power": 2.0
  }
}
```

The mesh-parts file is optional when the imported GLB contains exactly one mesh; otherwise provide an explicit manifest. CharacterFactory builds the supplied anatomy-specific armature, generates opt-in spatial weights, saves the editable `.blend`, exports a rigged GLB and checks that skin bindings are present. These weights are heuristic and require visual deformation review. This stage does not infer the correct skeleton or certify animation quality.


### Configure facial controls and audio-driven lip-sync in create

Add a character-matched facial manifest and, when dialogue is available, a real phoneme aligner:

```json
{
  "facial_rig": {
    "manifest": "facial-rig.json",
    "blender": "blender"
  },
  "lipsync": {
    "audio": "dialogue.wav",
    "provider": "mfa",
    "options": {
      "command": "align",
      "transcript": "The exact spoken words go here",
      "dictionary_path": "models/dictionary.dict",
      "acoustic_model_path": "models/acoustic-model.zip"
    },
    "fps": 24,
    "blend_frames": 2,
    "blender": "blender"
  }
}
```

The facial manifest must match the workflow character ID and declare controls, expression poses, visemes and a phoneme map. The Blender runtime test verifies that each declared control/pose produces measurable evaluated-mesh movement and that the original neutral geometry is restored. Audio alignment requires an installed provider; the optional MFA adapter needs its local executable, transcript and compatible acoustic/dictionary models. The pipeline then compiles anatomy-specific viseme keyframes, applies them as Blender actions, attaches the dialogue audio where supported, and rechecks facial geometry and action-curve evidence.

This validates structural performance evidence, not whether a character's acting looks convincing or speech is perceptually intelligible. Listen to and visually review the rendered performance. Facial controls are supplied per character; CharacterFactory does not yet invent a correct facial rig for arbitrary geometry.


## Validate reusable motion libraries

A motion manifest describes reusable Blender actions, anatomy compatibility, frame ranges, required keyframe counts, loop policy and retarget profiles. With a `motion_library` section in the creation config, CharacterFactory validates the manifest and compares every declared clip with the action inventory extracted from the selected Blender project.

```json
{
  "motion_library": {
    "manifest": "motion-library-example.json",
    "blender": "blender"
  }
}
```

The manifest's `character_id` must match the actor. Every declared `action_name` must exist in the Blender file; frame ranges and minimum keyframe counts must match. If a clip is declared as looping, the action must be assigned to an evaluated owner whose Blender runtime report proves endpoint continuity. Unassigned clips receive structural curve checks only. This stage validates that reusable actions exist and satisfy declared technical gates; it does not generate missing motion, prove artistic quality, or validate cross-anatomy retargeting. See [the example motion manifest](examples/motion-library-example.json).


## Final actor package assembly

The integrated `create` workflow can invoke the existing evidence-gated ZIP packager when the local rigging, facial runtime, lip-sync QA and motion-library stages have passed. Supply the actor manifest and the validation report that records the required independent acceptance evidence and human approval:

```json
{
  "package": {
    "character_manifest": "actor/character.json",
    "validation_report": "actor/acceptance-report.json",
    "output": "deliverables/actor-reusable.zip"
  }
}
```

Paths are resolved relative to the creation config. The acceptance report must include an approved review with reviewer and timestamp, passing evidence for body deformation, locomotion, facial expressions, viseme coverage, audio lip-sync, multi-character interaction and export round-trip. Every evidence file and required asset role must be present in the manifest's package files. CharacterFactory does not fabricate human approval or missing acceptance evidence; incomplete packages remain blocked. A package is labelled reusable only after the packager's checks pass.


## Explicit anatomy-specific motion authoring

CharacterFactory can now create actual Blender actions from a supplied motion-authoring manifest, rather than only validating actions that already exist. The manifest identifies the target character and anatomy family, then supplies frame-by-frame transforms for explicitly named pose bones. It supports Blender pose-bone `location`, `rotation_euler` (radians) and `scale` channels. This is anatomy-neutral: a quadruped can animate ears, spine, legs or tail; a winged actor can animate wing bones; a mechanical actor can animate named joints. The author must provide the appropriate bone names and keyframes—CharacterFactory does not guess anatomy or invent choreography.

Example:

```bash
character-factory blender-author-motion actor-rig.blend examples/motion-authoring-quadruped.json \
  --output build/actor-motion.blend \
  --report build/motion-authoring-report.json
```

The integrated `create` config accepts:

```json
{
  "motion_authoring": {
    "manifest": "motion-authoring-quadruped.json",
    "blender": "blender"
  }
}
```

The workflow runs this stage after rigging (and after lip-sync if configured), preserves the source project, writes a new Blender project and records the created action inventory. It refuses to overwrite an existing action name and fails if a referenced pose bone is missing. The separate `motion_library` manifest can then cross-check these generated actions against declared clip metadata. Keyframe creation and curve inspection do not prove convincing movement, contacts, foot locking, expression readability or audio synchronization; those remain separate runtime/perceptual QA requirements.


## Semantic-role motion grammar

For a more automated starter library, CharacterFactory can synthesize bone keyframes from high-level action intents and an explicit semantic role map. A role maps to a real target bone, transform channel, axis, neutral value, amplitude and phase. Intents select roles and choose a deterministic `oscillate` or `pulse` pattern with a duration and sample count.

```bash
character-factory generate-motion examples/motion-grammar-quadruped.json \
  --output build/generated-motion-authoring.json
```

The `create` workflow can run the same generator automatically when configured with:

```json
{
  "motion_grammar": {
    "manifest": "motion-grammar-quadruped.json",
    "blender": "blender"
  }
}
```

The generated keyframes then flow into the Blender action-authoring stage. This gives the pipeline a deterministic, reproducible path from semantic action intent to real Blender actions, without assuming that every actor has human limbs. The supplied role map is the anatomy contract: CharacterFactory never guesses which bone is a wing, tail, leg, tentacle or mechanical joint. These are starter motions, not physically solved animation. The generator does not yet solve foot contacts, balance, collisions, gait semantics, secondary motion or convincing acting. Review generated actions and run runtime deformation/contact tests before production reuse. The quadruped grammar and matching motion-library metadata are included as examples.

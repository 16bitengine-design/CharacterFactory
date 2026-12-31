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

Both text-to-character creation and existing-image-to-character reconstruction are core product routes converging on one actor pipeline. The integrated `create` command can run configured ComfyUI concept/turnaround generation, gated Hunyuan3D-compatible reconstruction, supplied anatomy-specific Blender rigging, supplied facial-control manifests, provider-driven phoneme alignment, viseme timeline compilation, Blender lip-sync action generation and post-lip-sync facial geometry checks. An optional motion-library manifest is cross-checked against Blender action names, frame ranges, F-curves and keyframe counts; declared loops require runtime endpoint evidence. Spatial skin weights remain heuristic and need visual deformation review. Live inference servers, model weights, MFA and GPU compute are external dependencies. Perceptual acting quality and final reusable actor acceptance are not claimed.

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

## Inspect an exported actor GLB

The dependency-free inspector reports nodes, meshes, materials, skins/joints, animation clips, morph targets, textures and external asset references. Add `--require-skin`, `--require-animation`, `--require-morph-targets`, and/or `--require-materials` to make missing actor features fail the command. For the current Bloodshot generic GLB scene importer, use `--require-bloodshot-static-scene`; it rejects files containing skinning, animation clips or morph targets:

```bash
character-factory inspect-glb build/actor.glb --require-skin --require-animation --require-morph-targets --require-materials
character-factory inspect-glb build/static-actor.glb --require-bloodshot-static-scene
```

This checks GLB structure only. It does not prove good weights, correct deformation, facial quality, playback, or actual Bloodshot rendering. The static-scene flag is a fail-closed feature gate based on Bloodshot's documented importer limitations, not a runtime pass. See [the dual-engine workflow](docs/DUAL_ENGINE_WORKFLOW.md) for the separate runtime fixture gate.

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
- [Blender rig builder](docs/BLENDER_RIG_BUILDER.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

## Important limitations

Image-to-3D reconstruction quality, topology, anatomy detection, and auto-rigging depend on the selected models and compute. A single flat image cannot reliably reveal hidden anatomy; multiple consistent views are preferred. The pipeline must expose uncertainty and validation failures rather than label uncertain outputs production-ready.


## Image-to-3D reconstruction adapter

The optional `reconstruct-3d` command calls a Hunyuan3D-compatible HTTP server. The upstream Hunyuan3D-2 API accepts an image encoded as base64 in JSON at `POST /generate` and responds with a generated mesh file. CharacterFactory sends the image, requests GLB output, validates the returned GLB 2.0 container and checks that it contains mesh primitives.

```bash
character-factory reconstruct-3d build/fox-turnaround/01-front.png \
  --server-url http://127.0.0.1:8080 \
  --model-id tencent/Hunyuan3D-2 \
  --model-license "Tencent Hunyuan 3D 2.0 Community License Agreement" \
  --output-dir build/fox-3d
```

The inference server, model weights, GPU compute and dependencies must be installed separately. CharacterFactory does not install or download them. The adapter records model identifier, license reference, generation seed, source image, GLB feature inventory and actor-readiness flags. It never labels a generated static mesh as animation-ready.

**License gate:** The Hunyuan3D-2 publishes the Tencent Hunyuan 3D 2.0 Community License Agreement. The current text defines a territory excluding the EU, UK and South Korea; sets redistribution and hosted-service disclosure conditions; and requires a separate license request when the stated monthly-active-user threshold exceeds one million. Do not describe it as an unrestricted permissive license or as a blanket non-commercial-only license. Check the exact current agreement, checkpoint terms and third-party dependencies for the intended use. The output manifest always sets `license_status` to `review_required`; a supplied license string is provenance, not permission. See the [official repository](https://github.com/Tencent-Hunyuan/Hunyuan3D-2), [API guide](https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/docs/source/started/api.md), and [license text](https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/LICENSE).

The resulting GLB is only a reconstruction candidate. A single image cannot expose hidden anatomy; inspect geometry from all angles and compare against approved references. The adapter does not produce a skeleton, skin weights, facial controls, visemes, actions or lip-sync. The next stage is Blender-based mesh preparation and anatomy-specific rigging.


## Configured one-prompt generation

The `create` command accepts an optional `--config` JSON file. The example at `examples/create-config.example.json` defines the ComfyUI API workflow, positive/negative prompt node IDs, optional server address and timeouts, plus a reference-conditioned turnaround workflow. Relative workflow paths are resolved relative to the config file.

With this configuration, `character-factory create --prompt "..." --config create-config.json` generates and stores a concept image, then generates the configured turnaround views using that concept as the reference. For existing image inputs, a config containing only the `comfyui.turnaround` section generates additional views from the first preserved source image. The workflow report records all generated paths and evidence manifests.

This does not silently approve model output. The generated concept and views remain behind an explicit review gate because reference conditioning cannot guarantee identity, anatomy, silhouette or accessory continuity. No 3D reconstruction or actor-ready status is claimed by this stage. A compatible ComfyUI server, API-format workflows, models, custom nodes and compute must already be available.


## Configured image-to-3D reconstruction inside create

The optional `reconstruction` object in `create-config.json` connects the existing Hunyuan3D-compatible adapter to the integrated workflow:

```json
{
  "reconstruction": {
    "server_url": "http://127.0.0.1:8080",
    "model_id": "exact-checkpoint-id",
    "model_license": "exact license reference",
    "texture": true,
    "seed": 1234,
    "timeout_seconds": 1800,
    "reference_approved": false,
    "allow_unreviewed_reference": false
  }
}
```

The workflow selects the generated front turnaround when available, otherwise the concept image; for supplied files it selects the generated front turnaround when available, otherwise the first preserved source image. It saves the GLB and reconstruction manifest and includes the GLB structural inspection in the workflow report.

By default reconstruction is blocked until the config explicitly declares `reference_approved: true`. Passing semantic consistency is not the same as visual approval. For a deliberate test run, `allow_unreviewed_reference: true` permits generation from an unreviewed concept/reference, and the report explicitly records `approval_override: true` and `review_status: unreviewed`. This override does not resolve or bypass a detected identity conflict and does not approve the generated mesh. The model license remains `review_required`. A generated GLB is geometry only and must still pass mesh review, anatomy-specific rigging, deformation, facial, performance and export checks. The server, model weights and GPU compute are external deployment dependencies.


## Configured anatomy-specific rigging and skinned export

The `rigging` section connects a supplied rig specification to the reconstructed GLB:

```json
{
  "rigging": {
    "spec": "rigs/character-rig.json",
    "mesh_parts": "rigs/mesh-parts.json",
    "blender": "blender",
    "generate_weights": true,
    "max_influences": 4,
    "falloff_power": 2.0
  }
}
```

The rig specification must declare an anatomy family and its `character_id` must exactly match the workflow character ID. No generic humanoid rig is substituted. A mesh-parts manifest is optional only when Blender can resolve exactly one imported mesh; multi-mesh GLBs need explicit weighted/rigid assignments. Weight generation is deliberately explicit and uses the existing nearest-deform-bone spatial heuristic. The workflow checks the Blender rig report, exports a skinned GLB and verifies that GLB contains skin bindings and weighted primitives.

A successful stage means the specified rig was built and a structurally skinned GLB was exported. It does **not** mean the weights are anatomically correct. The report labels the weights `heuristic_needs_visual_deformation_review`; topology correction, visual deformation tests and performance validation remain mandatory. Blender and all required runtime components must be installed on the machine executing the workflow.


## Integrated facial controls and audio-driven lip-sync

The integrated workflow accepts a supplied anatomy-specific facial manifest:

```json
{
  "facial_rig": {
    "manifest": "facial-rig.json",
    "blender": "blender"
  }
}
```

The manifest's `character_id` must match the creation run. It describes anatomical features (for example beak, muzzle, mandible, eyelid, face plate), controls bound to Blender bones, shape keys or numeric custom properties, expression poses, visemes and phoneme mappings. CharacterFactory first validates the manifest, then launches Blender to confirm the declared targets exist and that each control, expression and viseme changes evaluated mesh geometry. The runtime check also restores and verifies the original neutral state. This is evidence of geometry response, not perceptual expression quality.

When dialogue audio is supplied, configure an installed phoneme aligner:

```json
{
  "lipsync": {
    "audio": "dialogue.wav",
    "provider": "mfa",
    "options": {
      "command": "align",
      "transcript": "Exact dialogue transcript",
      "dictionary_path": "models/dictionary.dict",
      "acoustic_model_path": "models/acoustic-model.zip"
    },
    "fps": 24,
    "blend_frames": 2,
    "blender": "blender"
  }
}
```

The provider creates a timestamped phoneme alignment with audio hash and duration metadata. CharacterFactory checks that the alignment matches the character-specific phoneme map, compiles viseme control poses and applies them as native Blender animation actions. The Blender application validates action curves/keyframes and can attach the exact dialogue audio as a VSE sound strip, checking the audio hash and WAV duration. A second facial geometry probe confirms the saved lip-sync project retains functional controls and restores neutral geometry.

No speech recognition or forced alignment is performed by the core compiler itself. The MFA adapter requires a local Montreal Forced Aligner installation and compatible model/dictionary assets; other providers can be installed through the phoneme-aligner entry-point interface. This integration does not yet certify phoneme intelligibility, acting quality, long-form sync drift or rendered playback quality. Human visual/listening review remains necessary, and actor packaging remains blocked until all required evidence is present.


## Reusable motion library runtime validation

Add an optional motion-library section to the creation config:

```json
{
  "motion_library": {
    "manifest": "motion-library-example.json",
    "blender": "blender"
  }
}
```

The manifest must identify the same character and explicitly list the action name, category, frame range, FPS, minimum keyframe count, anatomy coverage, loop policy and root-motion convention. The workflow runs Blender's action inspector against the rigged project (or the lip-sync project if one was produced), then cross-checks each declared action against the actual saved Blender action inventory. Missing actions, frame-range mismatches, insufficient curves/keyframes and failed sampled playback checks block the stage. A declared loop additionally requires an assigned action and passed endpoint position/velocity evidence from Blender; metadata saying `seamless_verified` is not accepted on its own.

The current stage is a verification bridge, not a motion generator. The Blender project must already contain the named authored actions. Unassigned action-library clips are checked structurally but not evaluated as performances. The stage does not create new locomotion, gesture or interaction actions and does not prove artistic quality or cross-anatomy retargeting. See [the example manifest](../examples/motion-library-example.json).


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

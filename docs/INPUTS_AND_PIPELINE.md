# Input modes and automated pipeline

## Product decision

CharacterFactory supports both input modes as first-class workflows:

- `text`: create an original character from a written description.
- `image`: reconstruct a character from one or more supplied 2D reference images.

Both modes are supported by the product contract. Neither is a secondary or experimental-only direction. A future orchestrator must select the input adapter from the manifest and run the remaining stages automatically.

## Shared pipeline

1. **Intake and identity** — validate the brief or image assets, assign a stable character ID, record provenance and licenses, and preserve the supplied design intent.
2. **Design resolution** — for text input, generate a coherent design and required views; for image input, analyse the supplied references and infer missing views. Record uncertainty rather than inventing certainty.
3. **3D reconstruction** — produce editable geometry, materials and textures. Prefer multi-view references; flag occluded or inferred anatomy.
4. **Anatomy and rigging** — select or compose an anatomy-appropriate rig, bind the mesh, build facial or equivalent expressive controls, and validate deformation.
5. **Speech and motion** — prepare visemes or an anatomy-appropriate speech channel, audio timing, reusable actions and retargeting metadata.
6. **Validation and packaging** — run required automated checks, export supported formats, and produce a machine-readable report and reusable character package.

## Automation contract

The intended user-facing operation is one pipeline invocation after inputs and provider configuration are available. The orchestrator must not ask the user to manually choose each intermediate stage. It may stop with a clear actionable failure when required input is missing, providers are unavailable, licenses are incompatible, or validation fails. It must never silently downgrade a failed stage to success.

Text and image workflows may use different adapters for design and reconstruction, but they converge before anatomy-aware rigging and share the same completion criteria. A mesh plus armature is not a completed actor. Completion requires evidence for skinning/deformation, expressive controls, speech strategy, animation actions, export integrity, identity continuity and provenance.

## Input manifest shape

A character manifest should declare exactly one primary source mode and its corresponding input:

- `source.mode: text` with a non-empty `source.description`.
- `source.mode: image` with one or more image asset paths in `source.images`.

Provider names, model versions, compute requirements, licenses and optional overrides belong in explicit configuration, not hidden defaults. The manifest validator and orchestrator will enforce this contract as those stages are implemented.

## Current implementation boundary

The repository currently validates character manifests and rig definitions and can validate/export an already-authored Blender scene. It does not yet generate designs from text, reconstruct 3D from images, automatically build complete rigs, or run the end-to-end orchestrator. Those remain implementation work; this decision fixes the required destination and interface direction.

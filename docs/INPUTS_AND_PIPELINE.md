# Input modes and automated pipeline

## Product decision

CharacterFactory accepts **files, folders and ZIP bundles containing mixed file types**. Input handling is format-agnostic: supported formats are parsed by adapters; unsupported or unknown formats are still accepted, preserved byte-for-byte, fingerprinted and reported rather than rejected merely because their extension is unfamiliar.

Both character-creation modes remain first-class:
- `text`: create an original character from written descriptions and supporting documents.
- `image`: reconstruct a character from one or more supplied 2D reference images.

A single intake may contain both written briefs and visual references. The intake catalogue gives downstream stages one inventory and provenance record; the design resolver decides which content is relevant.

## Input coverage

Examples include:
- Text and structured data: TXT, Markdown, RST, CSV, TSV, JSON, YAML, XML, HTML, source-code and log files.
- Images: PNG, JPEG, WebP, GIF, BMP, TIFF, SVG, AVIF and HEIC.
- Documents: PDF, DOC/DOCX, ODT, RTF, PPT/PPTX, XLS/XLSX and EPUB.
- Audio/video: WAV, MP3, FLAC, OGG, M4A, AAC, MP4, MOV, MKV, WebM and AVI.
- 3D and scene assets: GLB, glTF, FBX, OBJ, STL, USD/USDZ, BLEND and VRM.
- Archives: ZIP, including mixed folders of references and documents.
- Any other file: retained as an opaque input and identified as unknown until a suitable adapter is installed.

This list describes intake recognition and preservation, not a promise that every format already has a semantic parser. DOCX, PPTX, XLSX, ODT and EPUB now have bounded ZIP/XML text or table extraction. WAV technical metadata is extracted with the Python standard library; video metadata is extracted when FFmpeg’s `ffprobe` is installed; GLB 2.0 actor structure is inspected using CharacterFactory’s existing GLB inspector. PDF text extraction is available with the optional `documents` extra (`pip install character-factory[documents]`). Raster image analysis is available with the optional `images` extra (`pip install character-factory[images]`): EXIF-corrected dimensions and aspect ratio, frame count, transparency and visible alpha bounds, a five-colour dominant palette, and a 64-bit average hash for coarse visual similarity checks. These are technical image features, not semantic recognition: the adapter does not identify characters, infer anatomy, read design labels, or reconstruct 3D geometry. Scanned-PDF OCR, semantic image understanding and anatomy recognition, vector SVG interpretation, audio transcription and full FBX/OBJ/USD scene parsing are not yet implemented. Accepting a PDF or DOCX does not yet mean OCR or document-layout extraction is implemented; accepting a GLB does not mean all skinning, animation and material features are supported by every downstream engine.

## Intake safety and preservation

The `character-factory intake SOURCE --workspace WORKSPACE` command copies source files into a workspace without modifying them, expands ZIP archives separately, rejects archive path traversal, symbolic links, suspicious compression ratios and oversized bundles, and writes `inputs/intake-report.json`. The report records source path, detected category, MIME guess, size, SHA-256 and parser status. UTF-8 text, CSV and JSON receive bounded previews.

Current safety limits: 512 MiB per file, 2 GiB expanded total, 2,000 files and a 200:1 ZIP compression ratio. Nested archives are not recursively expanded. Password-protected archives and non-ZIP archive formats are preserved but not expanded.

## Character reference inventory

After intake, build a machine-readable inventory of supplied image references:

```bash
character-factory analyze-references inputs/intake-report.json \
  --workspace ./character-workspace \
  --character-id clockwork-fox \
  --output design/reference-brief.json
```

Optional view labels are supplied explicitly in a JSON file mapping exact intake source names to labels such as front, side, back or detail:

```json
{
  "fox-front.png": "front",
  "fox-side.png": "side"
}
```

Pass that file with `--view-map views.json`. Labels are never guessed from filenames or pixels. The brief carries source hashes, paths and technical image features forward, and marks semantic observations as not analyzed. It does not claim to recognise a character, infer hidden anatomy or generate geometry. Missing image files are listed as skipped; paths that escape the workspace are rejected.

## Shared pipeline

1. **Intake and identity** — catalogue supplied files, assign a stable character ID, record provenance and licenses, and preserve design intent.
2. **Design resolution** — combine text briefs, documents and the technical reference inventory; use a configured semantic vision provider to analyse identity and anatomy, then flag conflicts and uncertainty. Without that provider, semantic analysis remains explicitly pending.
3. **3D reconstruction** — produce editable geometry, materials and textures. Prefer multi-view references; flag occluded or inferred anatomy.
4. **Anatomy and rigging** — select or compose an anatomy-appropriate rig, bind the mesh, build expressive controls, and validate deformation.
5. **Speech and motion** — prepare visemes or an anatomy-appropriate speech channel, audio timing, reusable actions and retargeting metadata.
6. **Validation and packaging** — run required checks, export supported formats, and produce a machine-readable report and reusable character package.

## Automation contract

The intended user-facing operation is one pipeline invocation after inputs and provider configuration are available. The orchestrator must not ask the user to manually choose each intermediate stage. It may stop with a clear actionable failure when required input is missing, providers are unavailable, licenses are incompatible, or validation fails. It must never silently downgrade a failed stage to success.

## Input manifest shape

A character manifest declares a primary source mode and references one or more files in the intake workspace. Mixed bundles can contain both text and images; the primary mode selects the creation route while all relevant supporting files remain available to adapters.

## Current implementation boundary

The intake command copies and inventories arbitrary files, safely expands ZIPs, and extracts basic text/CSV/JSON previews. Format-specific PDF/Office/OCR/audio/video/3D parsers, image understanding, text-to-design, image-to-3D reconstruction, automatic complete rigging, and end-to-end orchestration remain separate work. Intake acceptance must never be presented as full semantic support.


## Pluggable semantic vision providers

Semantic understanding is a separate, optional stage. Providers are installed as Python entry points in the `character_factory.vision_providers` group. Each entry point must load a zero-argument factory returning an object with `name` and `analyze(brief)`. The provider receives the complete reference inventory, including workspace paths and technical image features, and returns an object with an `observations` array. Each observation must include a non-empty `feature` and `value`, `evidence_type` (`observed`, `inferred` or `unknown`), numeric `confidence` from 0 to 1, and one or more valid `source_reference_ids`. Unknown observations must have zero confidence. Optional `uncertainty` records occlusion or ambiguity.

Run an installed provider against an existing brief:

```bash
character-factory analyze-semantics design/reference-brief.json --provider PROVIDER_NAME
```

The command rejects claims without valid source attribution, invalid confidence values, unknown evidence categories and references that do not exist. Results are written atomically to the brief. No vision provider is bundled or silently selected: without an installed provider, semantic analysis remains pending. Provider code is trusted executable code and should only be installed from sources you trust. This interface validates structure and provenance, not whether a model's visual interpretation is artistically correct.


## Multi-view identity consistency gate

Vision providers must classify every observation's `scope` as either `identity_invariant` (stable character properties such as species, eye count or core body plan) or `view_dependent` (what is visible from a particular camera angle, including occlusion and visible-side markings). CharacterFactory compares only identity-invariant observations. If different views produce conflicting values for the same invariant feature, the brief is marked `needs_review`, conflicts are attributed to their source references, and the CLI exits with status 1. View-dependent differences are not treated as contradictions. The reconstruction gate `assert_semantics_ready(brief)` refuses briefs with unresolved conflicts. This is a conservative evidence-consistency check, not a claim that the model has correctly recognised the character.


## Built-in multi-image vision provider

The repository includes an OpenAI-compatible vision adapter named `openai-compatible`. It submits all reference images together in one request, with their stable reference IDs and explicit view labels. It expects a vision-capable chat-completions model and a server that supports image data URLs and JSON-object responses. No vendor SDK or extra Python dependency is required.

Configure it with environment variables (do not commit API keys):

- `CHARACTER_FACTORY_VISION_BASE_URL`: API base URL; defaults to `https://api.openai.com/v1`. For a local OpenAI-compatible server, use its local `/v1` base URL.
- `CHARACTER_FACTORY_VISION_MODEL`: required model identifier for a vision-capable model.
- `CHARACTER_FACTORY_VISION_API_KEY`: optional for local servers; required by hosted services that authenticate with bearer keys.
- `CHARACTER_FACTORY_VISION_TIMEOUT`: request timeout in seconds; defaults to 120.
- `CHARACTER_FACTORY_VISION_MAX_IMAGE_BYTES`: per-image limit; defaults to 15 MiB.

Install the repository in editable mode after adding the provider entry point, then configure the environment and run:

```bash
character-factory analyze-semantics design/reference-brief.json --provider openai-compatible
```

The adapter validates that each source path resolves inside the workspace, rejects missing/oversized/non-raster inputs and sends images as data URLs. The returned model output is still passed through CharacterFactory's evidence, attribution and cross-view consistency validators. This does not guarantee model accuracy; review conflicts and uncertain anatomy before reconstruction. Hosted inference may incur provider charges. A local server avoids hosted API charges but requires a compatible vision model and sufficient hardware.


## Generate concept art with ComfyUI

CharacterFactory includes an optional ComfyUI adapter using the server's documented HTTP API: POST an API-format workflow to `/prompt`, poll `/history/{prompt_id}`, and retrieve generated image bytes from `/view`. The user supplies the exported API workflow and the positive text node ID; no default checkpoint or workflow is assumed because node IDs and installed models vary by setup.

Example:

```bash
character-factory generate-concept "A copper-plated fox automaton with turquoise eyes." \
  --workflow workflow_api.json --prompt-node 6 \
  --output-dir build/copper-fox
```

Use `--negative-prompt-node` if the workflow has a separate negative text encoder. The optional server URL is `--server-url` or `CHARACTER_FACTORY_COMFYUI_URL` (default `http://127.0.0.1:8188`). The workflow must expose a SaveImage output. ComfyUI's API-format workflow and server routes are documented by the [official ComfyUI API examples](https://docs.comfy.org/development/comfyui-server/api-examples) and [server routes](https://docs.comfy.org/development/comfyui-server/comms_routes).

The adapter creates one concept-generation job, not a guaranteed coherent multi-view sheet. Model quality, hardware requirements, custom-node dependencies, and license terms depend on the workflow and checkpoint selected by the operator. It does not generate 3D geometry or a rig.


### Reference-conditioned turnaround views

Once a concept image has been reviewed, `generate-turnaround` uploads that image to ComfyUI and injects it into a user-supplied image-to-image API workflow. It submits separate view prompts (front, left side, back and three-quarter by default) while reusing the same reference image. The workflow must expose a positive text encoder node with `inputs.text` and a LoadImage node with `inputs.image`, connected to an image-conditioned generation path.

```bash
character-factory generate-turnaround "A copper mechanical fox with turquoise eyes." \
  --reference-image build/fox/01-concept.png \
  --workflow image_to_image_api.json --prompt-node 6 --image-node 15 \
  --output-dir build/fox-turnaround
```

The output includes each view image and `character-turnaround.json`. Reference conditioning encourages continuity but cannot guarantee exact identity across generated views. The view set must pass visual review before reconstruction; this command does not infer missing anatomy or create a 3D model.

"""Command-line tools for CharacterFactory."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REQUIRED_TOP_LEVEL = {"schema_version", "character_id", "display_name", "anatomy", "source_design", "capabilities", "assets", "validation"}


def validate_character(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Character manifest must be a JSON object."]
    missing = sorted(REQUIRED_TOP_LEVEL - data.keys())
    if missing:
        errors.append("Missing required fields: " + ", ".join(missing))
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'.")
    for field in ("character_id", "display_name"):
        if field in data and (not isinstance(data[field], str) or not data[field].strip()):
            errors.append(f"{field} must be a non-empty string.")
    anatomy = data.get("anatomy")
    if anatomy is not None and (not isinstance(anatomy, dict) or not isinstance(anatomy.get("type"), str) or not anatomy["type"].strip()):
        errors.append("anatomy.type must identify the character's anatomy family.")
    capabilities = data.get("capabilities")
    if capabilities is not None:
        if not isinstance(capabilities, dict):
            errors.append("capabilities must be an object.")
        else:
            for key in ("body_animation", "facial_animation", "speech_lipsync"):
                if not isinstance(capabilities.get(key), bool):
                    errors.append(f"capabilities.{key} must be true or false.")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="character-factory")
    commands = parser.add_subparsers(dest="command", required=True)

    intake_cmd = commands.add_parser("intake", help="safely ingest files, folders or ZIP bundles")
    intake_cmd.add_argument("source", type=Path)
    intake_cmd.add_argument("--workspace", type=Path, required=True)

    references = commands.add_parser("analyze-references", help="build a technical inventory from supplied character reference images")
    references.add_argument("intake_report", type=Path)
    references.add_argument("--workspace", type=Path, required=True)
    references.add_argument("--character-id", required=True)
    references.add_argument("--output", type=Path, required=True)
    references.add_argument("--view-map", type=Path, help="Optional JSON object mapping exact source filenames to view labels")

    create = commands.add_parser("create", help="run the integrated one-prompt or reference-file character creation workflow")
    create_source = create.add_mutually_exclusive_group(required=True)
    create_source.add_argument("--prompt", help="One complete natural-language character description")
    create_source.add_argument("--input", type=Path, help="Existing image, document, archive, folder or mixed input")
    create.add_argument("--output-dir", type=Path, default=Path("build/character-create"))
    create.add_argument("--character-id")
    create.add_argument("--vision-provider", help="Installed semantic vision provider for reference-file inputs")
    create.add_argument("--config", type=Path, help="JSON configuration for automated provider stages")

    prompt_preview = commands.add_parser("prompt-preview", help="turn one natural-language prompt into an inspectable character-design preview")
    prompt_preview.add_argument("prompt", nargs="?", help="One complete character description")
    prompt_preview.add_argument("--prompt-file", type=Path, help="Read prompt from a UTF-8 text file")
    prompt_preview.add_argument("--character-id", help="Optional stable character identifier")
    prompt_preview.add_argument("--output", type=Path, help="Optional JSON output path")

    concept = commands.add_parser("generate-concept", help="generate a character concept image through a configured ComfyUI workflow")
    concept.add_argument("prompt", nargs="?", help="One complete character description")
    concept.add_argument("--prompt-file", type=Path, help="Read prompt from UTF-8 text file")
    concept.add_argument("--workflow", type=Path, required=True, help="ComfyUI API-format workflow exported from ComfyUI")
    concept.add_argument("--prompt-node", required=True, help="Workflow node ID whose inputs.text is the positive prompt")
    concept.add_argument("--negative-prompt-node", help="Optional node ID whose inputs.text is the negative prompt")
    concept.add_argument("--output-dir", type=Path, default=Path("build/character-concept"))
    concept.add_argument("--server-url", help="ComfyUI base URL; defaults to CHARACTER_FACTORY_COMFYUI_URL or localhost:8188")
    concept.add_argument("--timeout", type=float, default=600)

    turnaround = commands.add_parser("generate-turnaround", help="generate reference-conditioned front, side, back and detail views")
    turnaround.add_argument("prompt", nargs="?", help="Original character description")
    turnaround.add_argument("--prompt-file", type=Path, help="Read prompt from UTF-8 text file")
    turnaround.add_argument("--reference-image", type=Path, required=True, help="Approved concept image used to preserve identity")
    turnaround.add_argument("--workflow", type=Path, required=True, help="ComfyUI API workflow containing a LoadImage node")
    turnaround.add_argument("--prompt-node", required=True, help="Positive text encoder node ID")
    turnaround.add_argument("--image-node", required=True, help="LoadImage node ID")
    turnaround.add_argument("--negative-prompt-node", help="Optional negative text encoder node ID")
    turnaround.add_argument("--output-dir", type=Path, default=Path("build/character-turnaround"))
    turnaround.add_argument("--server-url", help="ComfyUI server URL")

    reconstruct = commands.add_parser("reconstruct-3d", help="reconstruct a static 3D mesh from an approved character image")
    reconstruct.add_argument("image", type=Path, help="Approved character concept/reference image")
    reconstruct.add_argument("--output-dir", type=Path, default=Path("build/reconstruction"))
    reconstruct.add_argument("--server-url", help="Hunyuan3D-compatible API URL")
    reconstruct.add_argument("--model-id", required=True, help="Exact model/checkpoint identifier")
    reconstruct.add_argument("--model-license", required=True, help="License name or URL for provenance; usage still requires review")
    reconstruct.add_argument("--no-texture", action="store_true")
    reconstruct.add_argument("--seed", type=int, default=1234)
    reconstruct.add_argument("--timeout", type=float, default=1800)

    semantic = commands.add_parser("analyze-semantics", help="run an installed semantic vision provider on a reference brief")
    semantic.add_argument("brief", type=Path)
    semantic.add_argument("--provider", required=True, help="Installed provider entry-point name")

    generate_motion = commands.add_parser("generate-motion", help="synthesize starter Blender motion keyframes from explicit anatomy-role mappings and action intents")
    generate_motion.add_argument("grammar", type=Path)
    generate_motion.add_argument("--character-id")
    generate_motion.add_argument("--output", type=Path, default=Path("build/motion-authoring-generated.json"))

    author_motion = commands.add_parser("blender-author-motion", help="create reusable anatomy-specific Blender actions from explicit bone keyframes")
    author_motion.add_argument("blend_file", type=Path)
    author_motion.add_argument("manifest", type=Path)
    author_motion.add_argument("--output", type=Path, required=True)
    author_motion.add_argument("--report", type=Path, default=Path("build/motion-authoring-report.json"))
    author_motion.add_argument("--blender", default="blender")

    motion = commands.add_parser("validate-motion-library", help="validate reusable animation clips, anatomy coverage, looping and retarget metadata")
    motion.add_argument("library", type=Path)
    motion.add_argument("--character-id")

    facial = commands.add_parser("validate-facial-rig", help="validate anatomy-neutral facial controls, expressions and visemes")
    facial.add_argument("manifest", type=Path)
    facial.add_argument("--character-id")

    validate = commands.add_parser("validate", help="validate a character manifest")
    validate.add_argument("manifest", type=Path)

    rig = commands.add_parser("blender-build-rig", help="build an anatomy-aware armature from a rig specification")
    rig.add_argument("spec", type=Path)
    rig.add_argument("--blender", default="blender")
    rig.add_argument("--output", type=Path, default=Path("build/character-rig.blend"))
    rig.add_argument("--mesh-name", default="", help="Exact mesh object name; optional when the input source contains exactly one mesh")
    rig.add_argument("--mesh-config", type=Path, help="JSON manifest assigning weighted or rigid policies to multiple mesh objects")
    rig_source = rig.add_mutually_exclusive_group()
    rig_source.add_argument("--input-glb", type=Path, help="Import a reconstructed GLB before building the rig")
    rig_source.add_argument("--input-blend", type=Path, help="Open an existing Blender scene before building the rig")
    rig.add_argument("--armature-name", default="CharacterFactory_Rig")
    rig.add_argument("--generate-weights", action="store_true", help="Opt in to nearest-deform-bone spatial weights; review deformation manually")
    rig.add_argument("--max-influences", type=int, default=4)
    rig.add_argument("--falloff-power", type=float, default=2.0)
    rig.add_argument("--max-distance", type=float, help="Optional maximum distance in rig-local units; farther vertices remain unweighted")
    rig.add_argument("--smooth-iterations", type=int, default=0, help="Optional topology-aware skin-weight smoothing passes")
    rig.add_argument("--smooth-factor", type=float, default=0.5, help="Neighbour blend factor for weight smoothing (0 to 1)")
    rig.add_argument("--allowed-bones", help="Comma-separated deform bone allowlist for this mesh part")

    animation = commands.add_parser("blender-validate-animation", help="inspect real F-curves and keyframes in a saved Blender actor project")
    animation.add_argument("blend_file", type=Path)
    animation.add_argument("--blender", default="blender")
    animation.add_argument("--report", type=Path, default=Path("build/blender-animation-validation.json"))

    list_aligners = commands.add_parser("list-phoneme-aligners", help="list installed phoneme/forced-alignment providers")

    align_audio = commands.add_parser("align-audio", help="run an installed phoneme/forced-alignment provider")
    align_audio.add_argument("audio", type=Path)
    align_audio.add_argument("--character-id", required=True)
    align_audio.add_argument("--provider", required=True)
    align_audio.add_argument("--options", type=Path, help="Optional JSON provider options")
    align_audio.add_argument("--output", type=Path, default=Path("build/phoneme-alignment.json"))

    lipsync = commands.add_parser("compile-lipsync", help="compile phoneme timestamps into anatomy-specific facial control keyframes")
    lipsync.add_argument("alignment", type=Path)
    lipsync.add_argument("facial_rig", type=Path)
    lipsync.add_argument("--fps", type=float, default=24.0)
    lipsync.add_argument("--blend-frames", type=int, default=2, help="Linear coarticulation transition length in frames")
    lipsync.add_argument("--output", type=Path, default=Path("build/lipsync-timeline.json"))

    apply_lipsync = commands.add_parser("blender-apply-lipsync", help="apply a compiled viseme timeline as Blender facial animation actions")
    apply_lipsync.add_argument("blend_file", type=Path)
    apply_lipsync.add_argument("timeline", type=Path)
    apply_lipsync.add_argument("facial_rig", type=Path)
    apply_lipsync.add_argument("--output", type=Path, required=True)
    apply_lipsync.add_argument("--report", type=Path, default=Path("build/blender-lipsync-report.json"))
    apply_lipsync.add_argument("--blender", default="blender")
    apply_lipsync.add_argument("--replace-active-action", action="store_true")

    facial_runtime = commands.add_parser("blender-validate-facial-rig", help="verify facial controls deform Blender geometry and restore neutral state")
    facial_runtime.add_argument("blend_file", type=Path)
    facial_runtime.add_argument("manifest", type=Path)
    facial_runtime.add_argument("--blender", default="blender")
    facial_runtime.add_argument("--report", type=Path, default=Path("build/blender-facial-validation.json"))

    smoke = commands.add_parser("blender-smoke-test", help="run a headless Blender integration test for weighted deformation and rigid bone attachment")
    smoke.add_argument("--blender", default="blender")
    smoke.add_argument("--report", type=Path, default=Path("build/blender-rig-smoke-test.json"))

    inspect = commands.add_parser("inspect-glb", help="inspect actor features in a binary glTF file")
    inspect.add_argument("glb", type=Path)
    inspect.add_argument("--require-skin", action="store_true")
    inspect.add_argument("--require-animation", action="store_true")
    inspect.add_argument("--require-morph-targets", action="store_true")
    inspect.add_argument("--require-materials", action="store_true")
    inspect.add_argument("--require-bloodshot-static-scene", action="store_true", help="fail if the GLB contains skinning, animation or morph targets unsupported by Bloodshot's generic scene importer")

    bloodshot = commands.add_parser("bloodshot-render", help="verify and render a Bloodshot film project")
    bloodshot.add_argument("--checkout", type=Path, required=True, help="Bloodshot source checkout")
    bloodshot.add_argument("--film", required=True, help="Bloodshot film/project name, e.g. copper_relay")
    bloodshot.add_argument("--output", type=Path, required=True, help="Rendered movie output path")
    bloodshot.add_argument("--launcher", default=None, help="Optional path to scripts/bloodshot or scripts/bloodshot.cmd")

    args = parser.parse_args(argv)
    if args.command == "validate-facial-rig":
        try:
            from character_factory.facial_rig import validate_facial_rig_file
            result = validate_facial_rig_file(args.manifest, args.character_id)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    if args.command == "generate-motion":
        try:
            from character_factory.motion_grammar import synthesize_motion_file
            result = synthesize_motion_file(args.grammar, args.output, args.character_id)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    if args.command == "blender-author-motion":
        try:
            from character_factory.motion_authoring import run_motion_authoring
            result = run_motion_authoring(args.blend_file, args.manifest, args.output, args.report, args.blender)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    if args.command == "validate-motion-library":
        try:
            from character_factory.motion_library import validate_motion_library_file
            result = validate_motion_library_file(args.library, args.character_id)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    if args.command == "intake":
        try:
            from character_factory.intake import intake
            report = intake(args.source, args.workspace)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "analyze-references":
        try:
            from character_factory.reference_analysis import build_reference_brief
            view_map = json.loads(args.view_map.read_text(encoding="utf-8")) if args.view_map else None
            brief = build_reference_brief(args.intake_report, args.workspace, args.character_id, args.output, view_map)
            print(json.dumps(brief, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "create":
        try:
            from character_factory.creation_workflow import run_creation_workflow
            result = run_creation_workflow(
                args.output_dir, prompt=args.prompt, input_path=args.input,
                character_id=args.character_id, vision_provider=args.vision_provider,
                config_path=args.config,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0 if result.get("report_path") and Path(result["report_path"]).is_file() else 1
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "prompt-preview":
        try:
            from character_factory.prompt_preview import build_prompt_preview, write_prompt_preview
            if bool(args.prompt) == bool(args.prompt_file):
                raise ValueError("Provide exactly one prompt: positional text OR --prompt-file.")
            prompt_text = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else args.prompt
            result = write_prompt_preview(prompt_text, args.output, args.character_id) if args.output else build_prompt_preview(prompt_text, args.character_id)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "generate-concept":
        try:
            from character_factory.comfyui_provider import generate_concept
            if bool(args.prompt) == bool(args.prompt_file):
                raise ValueError("Provide exactly one prompt: positional text OR --prompt-file.")
            prompt_text = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else args.prompt
            result = generate_concept(prompt_text, args.workflow, args.output_dir, args.prompt_node,
                                      args.negative_prompt_node, args.server_url, args.timeout)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "generate-turnaround":
        try:
            from character_factory.comfyui_provider import generate_turnaround
            if bool(args.prompt) == bool(args.prompt_file):
                raise ValueError("Provide exactly one prompt: positional text OR --prompt-file.")
            prompt_text = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else args.prompt
            result = generate_turnaround(prompt_text, args.reference_image, args.workflow, args.output_dir,
                                         args.prompt_node, args.image_node, args.negative_prompt_node, args.server_url)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "reconstruct-3d":
        try:
            from character_factory.hunyuan3d_provider import reconstruct_image_to_3d
            result = reconstruct_image_to_3d(
                args.image, args.output_dir, server_url=args.server_url,
                model_id=args.model_id, model_license=args.model_license,
                texture=not args.no_texture, seed=args.seed, timeout=args.timeout,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "analyze-semantics":
        try:
            from character_factory.semantic_analysis import run_semantic_analysis
            result = run_semantic_analysis(args.brief, args.provider)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 1 if result["semantic_analysis"]["status"] == "needs_review" else 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "inspect-glb":
        try:
            from character_factory.glb_inspector import inspect_glb, check_requirements
            report = inspect_glb(args.glb)
            missing = check_requirements(
                report,
                require_skin=args.require_skin,
                require_animation=args.require_animation,
                require_morph_targets=args.require_morph_targets,
                require_materials=args.require_materials,
                require_bloodshot_static_scene=args.require_bloodshot_static_scene,
            )
            report["requirement_failures"] = missing
            print(json.dumps(report, indent=2))
            return 1 if missing else 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "bloodshot-render":
        try:
            from character_factory.bloodshot_runner import run_project
            return run_project(args.checkout, args.film, args.output, args.launcher)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.command == "blender-validate-animation":
        try:
            from character_factory.blender_animation import run_animation_validation
            result = run_animation_validation(args.blend_file, args.report, args.blender)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.command == "list-phoneme-aligners":
        from character_factory.phoneme_aligner import available_phoneme_aligners
        print(json.dumps({"providers": available_phoneme_aligners()}, indent=2))
        return 0

    if args.command == "align-audio":
        try:
            from character_factory.phoneme_aligner import run_phoneme_aligner
            options = json.loads(args.options.read_text(encoding="utf-8")) if args.options else {}
            result = run_phoneme_aligner(args.audio, args.character_id, args.provider, args.output, options)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.command == "compile-lipsync":
        try:
            from character_factory.lipsync import compile_lipsync_files
            result = compile_lipsync_files(args.alignment, args.facial_rig, args.output, args.fps, args.blend_frames)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.command == "blender-apply-lipsync":
        try:
            from character_factory.blender_lipsync import run_lipsync_application
            result = run_lipsync_application(args.blend_file, args.timeline, args.facial_rig,
                                             args.output, args.report, args.blender,
                                             args.replace_active_action)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.command == "blender-validate-facial-rig":
        try:
            from character_factory.blender_facial import run_facial_validation
            result = run_facial_validation(args.blend_file, args.manifest, args.report, args.blender)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.command == "blender-smoke-test":
        try:
            from character_factory.blender_smoke_test import run_rig_smoke_test
            return run_rig_smoke_test(args.report, args.blender)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.command == "blender-build-rig":
        if not args.spec.is_file():
            print(f"ERROR: rig spec not found: {args.spec}", file=sys.stderr)
            return 2
        try:
            from character_factory.rig_builder import run_rig_build
            return run_rig_build(args.spec, args.output, args.blender, args.mesh_name, args.armature_name,
                                 args.generate_weights, args.max_influences, args.falloff_power, args.max_distance,
                                 args.input_glb, args.input_blend,
                                 [name.strip() for name in args.allowed_bones.split(",") if name.strip()] if args.allowed_bones else None,
                                 args.mesh_config, args.smooth_iterations, args.smooth_factor)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.manifest}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2
    errors = validate_character(data)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: {data['character_id']} ({data['display_name']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

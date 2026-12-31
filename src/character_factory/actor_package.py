"""Evidence-gated reusable actor package assembly."""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from character_factory.glb_inspector import inspect_glb, check_requirements

REQUIRED_ROLES = {
    "identity_lock", "approved_design_reference", "model_source",
    "rig_specification", "blender_project", "glb_export",
    "motion_library", "facial_rig", "viseme_map", "facial_runtime_report",
}
REQUIRED_CHECKS = {
    "body_deformation", "locomotion", "facial_expressions",
    "viseme_coverage", "audio_lipsync", "multi_character_interaction",
    "export_roundtrip",
}


class ActorPackageError(ValueError):
    """Actor package acceptance or assembly failed."""


def _safe_relative(value: Any, label: str) -> PurePosixPath:
    if not isinstance(value, str) or not value.strip():
        raise ActorPackageError(f"{label} must be a non-empty relative path.")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts) or "\\" in value or ":" in path.parts[0]:
        raise ActorPackageError(f"{label} is not a safe package-relative path: {value!r}")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def assemble_actor_package(
    character_manifest: str | Path,
    validation_report: str | Path,
    output: str | Path,
) -> dict[str, Any]:
    """Create a ZIP only after all actor checks and human review are evidenced."""
    manifest_path = Path(character_manifest).resolve()
    report_path = Path(validation_report).resolve()
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ActorPackageError(f"Cannot read character manifest or validation report: {exc}") from exc

    from character_factory.cli import validate_character
    errors = validate_character(manifest)
    if errors:
        raise ActorPackageError("Character manifest is invalid: " + "; ".join(errors))
    character_id = manifest["character_id"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", character_id):
        raise ActorPackageError("character_id contains unsafe package path characters.")
    if not isinstance(report, dict) or report.get("character_id") != character_id:
        raise ActorPackageError("Validation report character_id must match the character manifest.")

    review = report.get("review")
    if not isinstance(review, dict) or review.get("status") != "approved":
        raise ActorPackageError("A recorded human review with review.status='approved' is required.")
    for field in ("reviewer", "reviewed_at"):
        if not isinstance(review.get(field), str) or not review[field].strip():
            raise ActorPackageError(f"Approved review requires a non-empty {field}.")

    checks = report.get("checks")
    if not isinstance(checks, list):
        raise ActorPackageError("Validation report must contain a checks array.")
    by_id: dict[str, dict[str, Any]] = {}
    for check in checks:
        if not isinstance(check, dict) or not isinstance(check.get("id"), str):
            raise ActorPackageError("Each validation check must be an object with an id.")
        if check["id"] in by_id:
            raise ActorPackageError(f"Duplicate validation check: {check['id']}")
        by_id[check["id"]] = check
    missing_checks = sorted(REQUIRED_CHECKS - by_id.keys())
    failed_checks = sorted(key for key in REQUIRED_CHECKS & by_id.keys() if by_id[key].get("status") != "passed")
    if missing_checks or failed_checks:
        raise ActorPackageError(
            f"Actor acceptance failed; missing checks={missing_checks}, non-passing checks={failed_checks}."
        )

    assets = manifest.get("package_files")
    if not isinstance(assets, list):
        raise ActorPackageError("Manifest package_files must list every asset and its provenance.")
    by_role: dict[str, dict[str, Any]] = {}
    by_path: dict[str, Path] = {}
    root = manifest_path.parent.resolve()
    for item in assets:
        if not isinstance(item, dict):
            raise ActorPackageError("Each package_files entry must be an object.")
        role = item.get("role")
        if not isinstance(role, str) or not role.strip() or role in by_role:
            raise ActorPackageError(f"Asset role is missing or duplicated: {role!r}")
        relative = _safe_relative(item.get("path"), f"Asset {role} path")
        if not isinstance(item.get("license"), str) or not item["license"].strip():
            raise ActorPackageError(f"Asset {role} requires a license/provenance reference.")
        if not isinstance(item.get("source"), str) or not item["source"].strip():
            raise ActorPackageError(f"Asset {role} requires source provenance.")
        candidate = root.joinpath(*relative.parts)
        cursor = root
        symlink_found = False
        for part in relative.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                symlink_found = True
                break
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            resolved = candidate
        if symlink_found or root not in resolved.parents or not resolved.is_file():
            raise ActorPackageError(f"Asset {role} is missing, uses symlinks, or escapes the manifest directory.")
        if resolved.stat().st_size == 0:
            raise ActorPackageError(f"Asset {role} is empty.")
        by_role[role] = item
        by_path[relative.as_posix()] = resolved

    missing_roles = sorted(REQUIRED_ROLES - by_role.keys())
    if missing_roles:
        raise ActorPackageError(f"Actor package is missing required asset roles: {missing_roles}.")
    for check_id in REQUIRED_CHECKS:
        evidence = by_id[check_id].get("evidence")
        if not isinstance(evidence, list) or not evidence:
            raise ActorPackageError(f"Validation check {check_id} must cite packaged evidence files.")
        for value in evidence:
            evidence_path = _safe_relative(value, f"{check_id} evidence")
            if evidence_path.as_posix() not in by_path:
                raise ActorPackageError(f"Validation evidence is not included in package_files: {value}")

    motion_path = by_path[_safe_relative(by_role["motion_library"]["path"], "Motion library path").as_posix()]
    try:
        from character_factory.motion_library import validate_motion_library_file
        motion_report = validate_motion_library_file(motion_path, character_id)
    except (OSError, ValueError) as exc:
        raise ActorPackageError(f"Motion library validation failed: {exc}") from exc

    facial_path = by_path[_safe_relative(by_role["facial_rig"]["path"], "Facial rig path").as_posix()]
    try:
        from character_factory.facial_rig import validate_facial_rig_file
        facial_report = validate_facial_rig_file(facial_path, character_id)
        if facial_report.get("phoneme_mapping_count", 0) < 1:
            raise ActorPackageError("Reusable actor facial rig must include an anatomy-specific phoneme_map.")
    except (OSError, ValueError) as exc:
        raise ActorPackageError(f"Facial rig validation failed: {exc}") from exc

    facial_runtime_path = by_path[_safe_relative(by_role["facial_runtime_report"]["path"], "Facial runtime report path").as_posix()]
    try:
        facial_runtime = json.loads(facial_runtime_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ActorPackageError(f"Cannot read facial runtime report: {exc}") from exc
    if (not isinstance(facial_runtime, dict) or facial_runtime.get("schema_version") != "1.0"
            or facial_runtime.get("status") != "passed"
            or facial_runtime.get("character_id") != character_id
            or facial_runtime.get("anatomy_family") != facial_report["anatomy_family"]):
        raise ActorPackageError("Facial runtime report must pass and match the actor identity and anatomy.")
    runtime_controls = facial_runtime.get("controls")
    runtime_poses = facial_runtime.get("poses")
    if (not isinstance(runtime_controls, list) or not runtime_controls
            or not isinstance(runtime_poses, list) or not runtime_poses):
        raise ActorPackageError("Facial runtime report must contain control and expression/viseme geometry evidence.")
    facial_manifest_data = json.loads(facial_path.read_text(encoding="utf-8"))\n    expected_controls = {item["id"] for item in facial_manifest_data["controls"]}
    observed_controls = {item.get("control_id") for item in runtime_controls if isinstance(item, dict)}
    if observed_controls != expected_controls or len(runtime_controls) != len(expected_controls):
        raise ActorPackageError("Facial runtime report control coverage does not match the facial-rig manifest.")
    if any(not isinstance(item, dict) or item.get("geometry_changed") is not True
           for item in runtime_controls):
        raise ActorPackageError("Every facial control must have passing geometry-deformation evidence.")
    facial_manifest_data = json.loads(facial_path.read_text(encoding="utf-8"))
    expected_poses = {("expressions", item["id"]) for item in facial_manifest_data["expressions"]}
    expected_poses.update(("visemes", name) for name in facial_manifest_data["visemes"])
    observed_poses = {(item.get("group"), item.get("id")) for item in runtime_poses if isinstance(item, dict)}
    if observed_poses != expected_poses or len(runtime_poses) != len(expected_poses):
        raise ActorPackageError("Facial runtime report expression/viseme coverage does not match the facial-rig manifest.")
    if any(not isinstance(item, dict) or not (
            item.get("geometry_changed") is True or item.get("neutral_equivalent") is True)
           for item in runtime_poses):
        raise ActorPackageError("Every facial expression and viseme must deform geometry or explicitly equal the neutral pose.")
    if facial_runtime.get("neutral_state_restored") is not True:
        raise ActorPackageError("Facial runtime report must prove restoration of the original neutral state.")

    glb_path = by_path[_safe_relative(by_role["glb_export"]["path"], "GLB export path").as_posix()]
    try:
        glb_report = inspect_glb(glb_path)
    except (OSError, ValueError) as exc:
        raise ActorPackageError(f"GLB export failed structural inspection: {exc}") from exc
    glb_failures = check_requirements(
        glb_report, require_skin=True, require_animation=True,
        require_morph_targets=True, require_materials=True,
    )
    if glb_failures:
        raise ActorPackageError("GLB export lacks required actor structures: " + "; ".join(glb_failures))

    packaged_assets = []
    for role, item in sorted(by_role.items()):
        relative = _safe_relative(item["path"], f"Asset {role} path").as_posix()
        source = by_path[relative]
        packaged_assets.append({
            "role": role, "path": f"assets/{relative}",
            "sha256": _sha256(source), "size_bytes": source.stat().st_size,
            "license": item["license"], "source": item["source"],
        })
    package_manifest = {
        "schema_version": "1.0",
        "character_id": character_id,
        "display_name": manifest["display_name"],
        "anatomy": manifest["anatomy"],
        "package_status": "accepted_reusable_actor",
        "acceptance": {
            "checks": sorted(REQUIRED_CHECKS),
            "human_review": {"reviewer": review["reviewer"], "reviewed_at": review["reviewed_at"]},
            "glb_structural_features": glb_report["features"],
            "motion_library": motion_report,
            "facial_rig": facial_report,
            "facial_runtime": {
                "status": facial_runtime["status"],
                "control_count": len(runtime_controls),
                "pose_count": len(runtime_poses),
                "neutral_state_restored": facial_runtime["neutral_state_restored"],
            },
            "limitations": [
                "Acceptance evidence is supplied by the validation report; package assembly does not independently rerun artistic or performance tests.",
                "GLB structure checks do not prove visual quality, correct deformation, or playback in every target engine.",
                "License references are recorded, not legally adjudicated.",
            ],
        },
        "assets": packaged_assets,
    }
    destination = Path(output).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("character.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
            archive.writestr("validation/report.json", json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            archive.writestr("package-manifest.json", json.dumps(package_manifest, indent=2, ensure_ascii=False) + "\n")
            for item in packaged_assets:
                source = by_path[item["path"].removeprefix("assets/")]
                archive.write(source, item["path"])
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {
        "character_id": character_id,
        "status": "accepted_reusable_actor",
        "package": str(destination),
        "asset_count": len(packaged_assets),
        "package_manifest": package_manifest,
    }

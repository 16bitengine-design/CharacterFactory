"""Format-agnostic, safe file intake for CharacterFactory.

Original inputs are preserved byte-for-byte. Parsers add previews/metadata; they
never rewrite the source. Unknown formats are accepted and catalogued.
"""
from __future__ import annotations

import csv
import hashlib
import json
import mimetypes
import shutil
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from character_factory.content_adapters import extract_content

MAX_FILES = 2000
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_SINGLE_FILE_BYTES = 512 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".html", ".htm", ".css", ".js", ".ts", ".py", ".java", ".c", ".cpp", ".h", ".sh", ".bat", ".ini", ".toml", ".log", ".srt", ".vtt"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".svg", ".avif", ".heic"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
MODEL_EXTENSIONS = {".glb", ".gltf", ".fbx", ".obj", ".stl", ".usd", ".usdz", ".blend", ".vrm"}
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx", ".odt", ".rtf", ".ppt", ".pptx", ".xls", ".xlsx", ".epub"}
ARCHIVE_EXTENSIONS = {".zip"}

class IntakeError(ValueError):
    """Input could not be safely accepted."""

def _kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in TEXT_EXTENSIONS: return "text"
    if ext in IMAGE_EXTENSIONS: return "image"
    if ext in AUDIO_EXTENSIONS: return "audio"
    if ext in VIDEO_EXTENSIONS: return "video"
    if ext in MODEL_EXTENSIONS: return "3d_model"
    if ext in DOCUMENT_EXTENSIONS: return "document"
    if ext in ARCHIVE_EXTENSIONS: return "archive"
    return "unknown"

def _safe_member(name: str) -> Path:
    # ZIP names use POSIX separators even on Windows.
    pure = PurePosixPath(name)
    if "\\" in name or pure.is_absolute() or not pure.parts or any(p in ("..", "") for p in pure.parts):
        raise IntakeError(f"Unsafe archive path: {name!r}")
    if ":" in pure.parts[0] or name.startswith(("/", "\\")):
        raise IntakeError(f"Unsafe archive path: {name!r}")
    return Path(*pure.parts)

def _extract_zip(archive: Path, destination: Path, budget: dict[str, int]) -> list[Path]:
    extracted: list[Path] = []
    try:
        with zipfile.ZipFile(archive) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if budget["files"] + len(infos) > MAX_FILES:
                raise IntakeError(f"Archive exceeds the {MAX_FILES}-file intake limit.")
            for info in infos:
                rel = _safe_member(info.filename)
                # Reject Unix symlinks and suspicious size declarations.
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise IntakeError(f"Symbolic links are not accepted in archives: {info.filename}")
                if info.file_size > MAX_SINGLE_FILE_BYTES:
                    raise IntakeError(f"Archive member is too large: {info.filename}")
                if info.file_size and (info.compress_size == 0 or info.file_size / info.compress_size > MAX_COMPRESSION_RATIO):
                    raise IntakeError(f"Suspicious compression ratio: {info.filename}")
                budget["bytes"] += info.file_size
                if budget["bytes"] > MAX_TOTAL_BYTES:
                    raise IntakeError("Expanded inputs exceed the 2 GiB intake limit.")
                target = destination / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                # Exclusive creation prevents duplicate members overwriting each other.
                with zf.open(info) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                budget["files"] += 1
                extracted.append(target)
    except zipfile.BadZipFile as exc:
        raise IntakeError(f"Invalid ZIP archive: {archive.name}") from exc
    return extracted

def _text_preview(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        return {"parse_status": "preserved_unparsed", "reason": "Not valid UTF-8 text; original retained."}
    result: dict[str, Any] = {"parse_status": "text_extracted", "character_count": len(text), "preview": text[:4000]}
    if path.suffix.lower() in {".csv", ".tsv"}:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        try:
            rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
            result["row_count"] = len(rows)
            result["column_count"] = max((len(row) for row in rows), default=0)
            result["tabular_preview"] = rows[:10]
        except csv.Error as exc:
            result["parse_status"] = "preserved_parse_error"
            result["reason"] = str(exc)
    elif path.suffix.lower() == ".json":
        try:
            parsed = json.loads(text)
            result["json_root_type"] = type(parsed).__name__
        except json.JSONDecodeError as exc:
            result["parse_status"] = "preserved_parse_error"
            result["reason"] = str(exc)
    return result

def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def intake(source: str | Path, workspace: str | Path) -> dict[str, Any]:
    """Copy and catalogue files from a file, directory, or ZIP into workspace.

    ZIPs are expanded safely. Other archive/document/model formats are preserved
    intact for registered format-specific adapters; unknown extensions are valid.
    """
    source_input = Path(source).expanduser()
    if source_input.is_symlink():
        raise IntakeError("Symbolic-link input sources are not accepted.")
    source = source_input.resolve()
    workspace = Path(workspace).expanduser().resolve()
    if not source.exists():
        raise IntakeError(f"Input does not exist: {source}")
    if source == workspace or workspace in source.parents:
        raise IntakeError("Workspace must not be the input file or a parent of the input.")
    originals = workspace / "inputs" / "originals"
    extracted_root = workspace / "inputs" / "extracted"
    originals.mkdir(parents=True, exist_ok=True)
    extracted_root.mkdir(parents=True, exist_ok=True)
    sources = sorted(p for p in source.rglob("*") if p.is_file()) if source.is_dir() else [source]
    if source.is_symlink() or any(p.is_symlink() for p in sources):
        raise IntakeError("Symbolic-link input files are not accepted.")
    if len(sources) > MAX_FILES:
        raise IntakeError(f"Input contains more than {MAX_FILES} files.")
    budget = {"files": 0, "bytes": 0}
    records: list[dict[str, Any]] = []
    queue: list[tuple[Path, str, int]] = []
    for index, item in enumerate(sources):
        if item.stat().st_size > MAX_SINGLE_FILE_BYTES:
            raise IntakeError(f"Input file exceeds 512 MiB: {item.name}")
        rel = item.relative_to(source) if source.is_dir() else Path(item.name)
        target = originals / f"{index:04d}" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        budget["files"] += 1
        budget["bytes"] += target.stat().st_size
        if budget["files"] > MAX_FILES or budget["bytes"] > MAX_TOTAL_BYTES:
            raise IntakeError("Input exceeds configured file-count or 2 GiB size limit.")
        queue.append((target, str(rel), 0))
    index = 0
    while index < len(queue):
        path, relative, archive_depth = queue[index]
        index += 1
        if path.suffix.lower() == ".zip" and archive_depth == 0:
            folder = extracted_root / f"{index:04d}_{path.stem}"
            folder.mkdir(parents=True, exist_ok=True)
            members = _extract_zip(path, folder, budget)
            for member in members:
                queue.append((member, f"{relative}!/{member.relative_to(folder).as_posix()}", archive_depth + 1))
        kind = _kind(path)
        info: dict[str, Any] = {
            "path": str(path.relative_to(workspace)).replace("\\", "/"),
            "source_name": relative,
            "format": path.suffix.lower().lstrip(".") or "no_extension",
            "kind": kind,
            "mime_type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
            "size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
            "parse_status": "preserved_for_adapter",
        }
        if kind == "text":
            info.update(_text_preview(path))
        elif kind == "image":
            info.update(extract_content(path))
        elif kind == "document":
            info.update(extract_content(path))
        elif kind in {"audio", "video", "3d_model"}:
            info.update(extract_content(path))
        elif kind == "archive":
            info["parse_status"] = "expanded" if archive_depth == 0 else "preserved_for_adapter"
        records.append(info)
    report = {
        "schema_version": "1.0",
        "input_source": source.name,
        "file_count": len(records),
        "total_bytes": sum(r["size_bytes"] for r in records),
        "files": records,
        "notes": [
            "Original files are preserved byte-for-byte.",
            "Unknown and not-yet-parsed formats are accepted, catalogued and retained for future adapters.",
            "A format being accepted does not imply its contents have been semantically interpreted.",
        ],
    }
    report_path = workspace / "inputs" / "intake-report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["report_path"] = str(report_path)
    return report

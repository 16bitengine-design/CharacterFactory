"""Best-effort content adapters for common document and image formats.

Adapters are deliberately bounded and optional: a missing parser never causes
loss of the original input.
"""
from __future__ import annotations

import io
import re
import shutil
import subprocess
import wave
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

MAX_MEMBER = 20 * 1024 * 1024
MAX_RATIO = 100

def _xml_member(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > MAX_MEMBER or (info.file_size and (not info.compress_size or info.file_size / info.compress_size > MAX_RATIO)):
        raise ValueError(f"Unsafe or oversized embedded document part: {name}")
    return zf.read(name)

def _xml_text(data: bytes) -> str:
    root = ET.fromstring(data)
    return " ".join(t.strip() for t in root.itertext() if t and t.strip())

def _ooxml(path: Path) -> dict[str, Any]:
    ext = path.suffix.lower()
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        if ext == ".docx":
            data = _xml_member(zf, "word/document.xml")
            text = _xml_text(data)
            return {"parse_status": "content_extracted", "extracted_text": text[:200000], "character_count": len(text)}
        if ext == ".pptx":
            slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"slide(\d+)", n).group(1)))
            content = [_xml_text(_xml_member(zf, n)) for n in slides]
            return {"parse_status": "content_extracted", "slide_count": len(content), "extracted_text": "\n\n".join(f"Slide {i+1}: {v}" for i,v in enumerate(content))[:200000]}
        if ext == ".xlsx":
            shared: list[str] = []
            if "xl/sharedStrings.xml" in names:
                root = ET.fromstring(_xml_member(zf, "xl/sharedStrings.xml"))
                shared = [_xml_text(ET.tostring(item, encoding="utf-8")) for item in root]
            sheets = sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
            previews = []
            for sheet in sheets[:50]:
                root = ET.fromstring(_xml_member(zf, sheet))
                rows = []
                for row in root.findall(".//{*}row")[:1000]:
                    cells = []
                    for cell in row.findall("{*}c"):
                        value = cell.find("{*}v")
                        text = value.text if value is not None and value.text else ""
                        if cell.get("t") == "s" and text.isdigit() and int(text) < len(shared):
                            text = shared[int(text)]
                        inline = cell.find("{*}is")
                        if inline is not None:
                            text = _xml_text(ET.tostring(inline, encoding="utf-8"))
                        cells.append(text)
                    rows.append(cells)
                previews.append({"sheet": sheet, "rows": rows[:20]})
            return {"parse_status": "content_extracted", "sheet_count": len(sheets), "tabular_preview": previews}
        if ext == ".odt":
            text = _xml_text(_xml_member(zf, "content.xml"))
            return {"parse_status": "content_extracted", "extracted_text": text[:200000], "character_count": len(text)}
        if ext == ".epub":
            # EPUB is a ZIP container. Extract readable XHTML/HTML files without
            # trusting the package manifest or following external references.
            pages = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
            parts = []
            for name in pages[:200]:
                raw = _xml_member(zf, name)
                parts.append(_xml_text(raw))
            text = "\n\n".join(parts)
            return {"parse_status": "content_extracted", "document_part_count": len(parts), "extracted_text": text[:200000], "character_count": len(text)}
    raise ValueError(f"No OOXML adapter for {ext}")

def extract_content(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    ext = path.suffix.lower()
    try:
        if ext in {".docx", ".pptx", ".xlsx", ".odt", ".epub"}:
            return _ooxml(path)
        if ext == ".glb":
            from character_factory.glb_inspector import inspect_glb
            report = inspect_glb(path)
            return {"parse_status": "structure_extracted", "model_features": report["features"], "node_names": report["node_names"], "bloodshot_static_scene_compatible": report["bloodshot_static_scene_compatible"]}
        if ext == ".wav":
            with wave.open(str(path), "rb") as audio:
                frames = audio.getnframes()
                rate = audio.getframerate()
                return {"parse_status": "metadata_extracted", "channels": audio.getnchannels(), "sample_rate_hz": rate, "sample_width_bytes": audio.getsampwidth(), "duration_seconds": round(frames / rate, 4) if rate else 0}
        if ext in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
            ffprobe = shutil.which("ffprobe")
            if not ffprobe:
                return {"parse_status": "adapter_missing", "reason": "Install FFmpeg and make ffprobe available on PATH to inspect video metadata."}
            result = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json", str(path)], capture_output=True, text=True, timeout=30, check=False)
            if result.returncode:
                return {"parse_status": "preserved_parse_error", "reason": result.stderr[:500]}
            import json
            metadata = json.loads(result.stdout)
            return {"parse_status": "metadata_extracted", "media_metadata": metadata}
        if ext == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return {"parse_status": "adapter_missing", "reason": "Install character-factory[documents] to extract PDF text."}
            reader = PdfReader(str(path), strict=False)
            pages = [(page.extract_text() or "") for page in reader.pages[:500]]
            text = "\n\n".join(pages)
            return {"parse_status": "content_extracted" if text.strip() else "no_text_found", "page_count": len(reader.pages), "extracted_text": text[:200000], "character_count": len(text), "note": "Scanned PDFs require OCR; text extraction alone cannot read page images."}
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}:
            try:
                from PIL import Image
            except ImportError:
                return {"parse_status": "adapter_missing", "reason": "Install character-factory[images] to inspect image dimensions and frames."}
            from PIL import ImageOps
            with Image.open(path) as source:
                frame_count = getattr(source, "n_frames", 1)
                source.seek(0)
                oriented = ImageOps.exif_transpose(source).copy()
                width, height = oriented.size
                rgba = oriented.convert("RGBA")
                alpha = rgba.getchannel("A")
                alpha_bbox = alpha.getbbox()
                rgb = oriented.convert("RGB")
                sample = rgb.copy()
                sample.thumbnail((256, 256))
                palette = sample.quantize(colors=5, method=Image.Quantize.MEDIANCUT).convert("RGB")
                dominant = []
                for color, _count in palette.getcolors(maxcolors=256) or []:
                    hex_color = "#{:02X}{:02X}{:02X}".format(*palette.getpixel((0, 0))) if False else None
                counts = palette.getcolors(maxcolors=256) or []
                colors = sorted(counts, reverse=True)[:5]
                for count, index in colors:
                    dominant.append({"hex": "#{:02X}{:02X}{:02X}".format(*palette.getpalette()[index * 3:index * 3 + 3]), "sample_pixels": count})
                gray = rgb.convert("L").resize((8, 8))
                pixels = list(gray.getdata())
                mean = sum(pixels) / len(pixels)
                average_hash = "".join(f"{sum(1 << bit for bit, value in enumerate(pixels[i:i+8]) if value >= mean):02x}" for i in range(0, 64, 8))
                return {
                    "parse_status": "image_features_extracted",
                    "width": width,
                    "height": height,
                    "aspect_ratio": round(width / height, 6) if height else None,
                    "mode": source.mode,
                    "image_format": source.format,
                    "frame_count": frame_count,
                    "has_transparency": "A" in oriented.getbands() or "transparency" in source.info,
                    "visible_alpha_bounds": list(alpha_bbox) if alpha_bbox else None,
                    "dominant_colors": dominant,
                    "average_hash_64": average_hash,
                    "analysis_scope": "Technical visual features only; no semantic character or anatomy recognition."
                }
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, subprocess.SubprocessError) as exc:
        return {"parse_status": "preserved_parse_error", "reason": str(exc)[:500]}
    return {"parse_status": "preserved_for_adapter"}

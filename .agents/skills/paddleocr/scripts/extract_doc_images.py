#!/usr/bin/env python3
"""Extract embedded images from .pptx / .docx so they can be OCR'd."""

import argparse
import io
import json
import posixpath
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import unquote

MIN_SIZE = 200
DOC_SUFFIXES = {".pptx", ".docx"}


def _natural_key(name: str) -> list:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def _pptx_media_slides(archive: zipfile.ZipFile) -> dict[str, int]:
    """Map media path -> first slide number that references it."""
    mapping: dict[str, int] = {}
    for name in archive.namelist():
        match = re.fullmatch(r"ppt/slides/_rels/slide(\d+)\.xml\.rels", name)
        if not match:
            continue
        slide = int(match.group(1))
        rels = archive.read(name).decode("utf-8", "ignore")
        for target in re.findall(r'Target="([^"]+)"', rels):
            if "media/" not in target:
                continue
            resolved = posixpath.normpath(posixpath.join("ppt/slides", unquote(target)))
            mapping.setdefault(resolved, slide)
    return mapping


def _image_size(data: bytes) -> tuple[int, int]:
    from PIL import Image

    with Image.open(io.BytesIO(data)) as image:
        return image.size


def extract_images(document: str, outdir: str, min_size: int = MIN_SIZE) -> list[dict]:
    """Extract images >= min_size in both dimensions.

    Returns a list of {source, media, path, slide, width, height}.
    `slide` is the 1-based slide number for .pptx, or None for .docx.
    """
    path = Path(document)
    suffix = path.suffix.lower()
    if suffix not in DOC_SUFFIXES:
        raise ValueError(f"unsupported document type: {suffix} (expected .pptx or .docx)")

    Path(outdir).mkdir(parents=True, exist_ok=True)
    extracted: list[dict] = []

    with zipfile.ZipFile(path) as archive:
        if suffix == ".pptx":
            slide_map = _pptx_media_slides(archive)
            media_names = sorted(slide_map, key=_natural_key)
        else:
            media_names = sorted(
                (name for name in archive.namelist() if name.startswith("word/media/")),
                key=_natural_key,
            )

        for media in media_names:
            data = archive.read(media)
            try:
                width, height = _image_size(data)
            except Exception as exc:  # EMF/WMF and other unsupported formats
                print(f"skip {media}: {exc}", file=sys.stderr)
                continue
            if width < min_size or height < min_size:
                continue

            slide = slide_map.get(media) if suffix == ".pptx" else None
            prefix = f"slide{slide}_" if slide else ""
            target = Path(outdir) / f"{prefix}{Path(media).name}"
            target.write_bytes(data)
            extracted.append(
                {
                    "source": str(path),
                    "media": media,
                    "path": str(target),
                    "slide": slide,
                    "width": width,
                    "height": height,
                }
            )

    return extracted


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract embedded images from .pptx/.docx")
    parser.add_argument("document", help="path to .pptx or .docx")
    parser.add_argument("-o", "--outdir", default=None, help="output directory (default: temp dir)")
    parser.add_argument("--min-size", type=int, default=MIN_SIZE, help="min width/height in px")
    parser.add_argument("--json", action="store_true", help="emit JSON (default)")
    args = parser.parse_args()

    outdir = args.outdir or tempfile.mkdtemp(prefix="paddleocr-doc-")
    images = extract_images(args.document, outdir, args.min_size)
    print(json.dumps(images, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

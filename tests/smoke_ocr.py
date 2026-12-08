#!/usr/bin/env python3
"""Smoke test for the paddleocr skill.

Run with any Python that has pillow/reportlab/python-pptx installed:
    python3 tests/smoke_ocr.py

It generates fixtures at runtime (no binaries in git), runs the OCR skill, and
asserts a few key strings. If the OCR venv is missing the test reports SKIP and
exits 0 — that is not a pass.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents" / "skills" / "paddleocr"
OCR_VENV = Path(os.environ.get("OCR_VENV", Path.home() / ".venvs" / "ocr"))
OCR_PY = Path(os.environ.get("OCR_PYTHON", OCR_VENV / "bin" / "python"))
CJK_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
    "/usr/share/fonts/opentype/noto-cjk-otf/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msyh.ttc",
]

CHECKS: list[tuple[str, bool]] = []


def check(name: str, passed: bool, detail: str = "") -> None:
    CHECKS.append((name, passed))
    state = "PASS" if passed else "FAIL"
    print(f"[{state}] {name}" + (f" — {detail}" if detail else ""))


def find_font() -> str | None:
    return next((font for font in CJK_FONTS if Path(font).exists()), None)


def make_image(path: Path, font_path: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(font_path, 42)
    image = Image.new("RGB", (900, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 40), "季度营收增长 20%", font=font, fill="black")
    draw.text((40, 130), "发票金额：1,280 元", font=font, fill="black")
    image.save(path)


def make_scanned_pdf(image_path: Path, pdf_path: Path) -> None:
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    page = canvas.Canvas(str(pdf_path), pagesize=(900, 260))
    page.drawImage(ImageReader(str(image_path)), 0, 0, width=900, height=260)
    page.save()


def make_pptx(image_path: Path, pptx_path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Inches

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[5])
    slide.shapes.title.text = "季度汇报"
    slide.shapes.add_picture(str(image_path), Inches(0.8), Inches(1.6), width=Inches(7))
    deck.save(str(pptx_path))


def run_ocr(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(OCR_PY), str(SKILL / "scripts" / "ocr.py"), *args, "--json"],
        capture_output=True,
        text=True,
        timeout=900,
    )


def texts_from(payload: list[dict]) -> list[str]:
    texts = []
    for item in payload:
        if item["type"] == "office":
            for section in item["images"]:
                texts.extend(line["text"] for line in section["lines"])
        else:
            texts.extend(line["text"] for line in item["lines"])
    return texts


def main() -> int:
    if not OCR_PY.exists():
        print(f"SKIP: OCR venv not found at {OCR_PY}")
        print("      run: bash .agents/skills/paddleocr/scripts/bootstrap.sh")
        return 0

    font_path = find_font()
    if not font_path:
        print("SKIP: no CJK font found, cannot build the Chinese fixture")
        return 0

    with tempfile.TemporaryDirectory(prefix="paddleocr-smoke-") as tmp:
        tmpdir = Path(tmp)
        image_path = tmpdir / "sample.png"
        pdf_path = tmpdir / "sample.pdf"
        pptx_path = tmpdir / "sample.pptx"
        make_image(image_path, font_path)
        make_scanned_pdf(image_path, pdf_path)
        make_pptx(image_path, pptx_path)

        try:
            result = run_ocr(str(image_path))
            check("image: exit code", result.returncode == 0, result.stderr[-300:])
            if result.returncode == 0:
                payload = json.loads(result.stdout)
                texts = texts_from(payload)
                check("image: recognizes 1,280", any("1,280" in t for t in texts), str(texts))
                check("image: recognizes 季度营收", any("季度营收" in t for t in texts), str(texts))

            result = run_ocr(str(pdf_path))
            check("scanned PDF: exit code", result.returncode == 0, result.stderr[-300:])
            if result.returncode == 0:
                payload = json.loads(result.stdout)
                texts = texts_from(payload)
                check("scanned PDF: recognizes 1,280", any("1,280" in t for t in texts), str(texts))

            result = run_ocr(str(pptx_path))
            check("pptx embedded image: exit code", result.returncode == 0, result.stderr[-300:])
            if result.returncode == 0:
                payload = json.loads(result.stdout)
                offices = [item for item in payload if item["type"] == "office"]
                check("pptx embedded image: office section", bool(offices))
                if offices:
                    sections = offices[0]["images"]
                    check("pptx embedded image: found image", bool(sections))
                    texts = [line["text"] for section in sections for line in section["lines"]]
                    check("pptx embedded image: recognizes 1,280", any("1,280" in t for t in texts), str(texts))
                    check("pptx embedded image: mapped to slide 1", any(s["slide"] == 1 for s in sections))
        except subprocess.TimeoutExpired:
            check("timeout", False, "OCR exceeded 900s")

    failed = [name for name, passed in CHECKS if not passed]
    if failed:
        print(f"\nFAIL: {len(failed)} check(s) failed")
        return 1
    print(f"\nPASS: {len(CHECKS)} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

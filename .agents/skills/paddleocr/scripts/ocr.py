#!/usr/bin/env python3
"""Extract text from images, PDFs, and embedded images in Office documents."""

import argparse
import json
import logging
import os
import tempfile
from pathlib import Path

os.environ.setdefault("PADDLE_LOG_LEVEL", "ERROR")
logging.getLogger().setLevel(logging.ERROR)
for _name in ("paddlex", "paddle", "ppocr"):
    logging.getLogger(_name).setLevel(logging.ERROR)

DOC_SUFFIXES = {".pptx", ".docx"}
LOW_CONFIDENCE = 0.6


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="OCR images, PDFs, and images embedded in .pptx/.docx"
    )
    parser.add_argument("inputs", nargs="+", help="image/PDF/.pptx/.docx paths")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of plain text")
    parser.add_argument("--lang", default="ch", help="OCR language (default: ch)")
    return parser


def _ocr_lines(ocr, path: str) -> list[dict]:
    lines = []
    for result in ocr.predict(path):
        texts = result.get("rec_texts") or []
        scores = result.get("rec_scores") or []
        for text, score in zip(texts, scores):
            text = (text or "").strip()
            if not text:
                continue
            lines.append({"text": text, "score": round(float(score), 4)})
    return lines


def _ocr_office(ocr, path: str) -> dict:
    from extract_doc_images import extract_images

    with tempfile.TemporaryDirectory(prefix="paddleocr-doc-") as tmp:
        images = extract_images(path, tmp)
        sections = [
            {
                "slide": image["slide"],
                "media": image["media"],
                "lines": _ocr_lines(ocr, image["path"]),
            }
            for image in images
        ]
    return {"file": path, "type": "office", "images": sections}


def main() -> int:
    args = build_parser().parse_args()

    from paddleocr import PaddleOCR

    ocr = PaddleOCR(
        lang=args.lang,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False,
    )

    results = []
    for path in args.inputs:
        if Path(path).suffix.lower() in DOC_SUFFIXES:
            results.append(_ocr_office(ocr, path))
            continue
        for result in ocr.predict(path):
            texts = result.get("rec_texts") or []
            scores = result.get("rec_scores") or []
            results.append(
                {
                    "file": path,
                    "type": "ocr",
                    "page_index": int(result.get("page_index") or 0),
                    "lines": [
                        {"text": text.strip(), "score": round(float(score), 4)}
                        for text, score in zip(texts, scores)
                        if (text or "").strip()
                    ],
                }
            )

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    for item in results:
        if item["type"] == "office":
            print(f"## {item['file']}")
            if not item["images"]:
                print("未发现 ≥200×200 的内嵌图片")
                continue
            for section in item["images"]:
                if section["slide"]:
                    print(f"### Slide {section['slide']} 图片文字")
                else:
                    print(f"### 图片文字（{Path(section['media']).name}）")
                for line in section["lines"]:
                    marker = " [低置信]" if line["score"] < LOW_CONFIDENCE else ""
                    print(f"{line['text']}{marker}")
            continue

        suffix = f" (page {item['page_index'] + 1})" if item["page_index"] else ""
        print(f"## {item['file']}{suffix}")
        for line in item["lines"]:
            print(line["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

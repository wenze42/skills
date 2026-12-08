#!/usr/bin/env python3
"""Extract text from images and PDFs with PaddleOCR (PP-OCR)."""

import argparse
import json
import logging
import os

os.environ.setdefault("PADDLE_LOG_LEVEL", "ERROR")
logging.getLogger().setLevel(logging.ERROR)
for _name in ("paddlex", "paddle", "ppocr"):
    logging.getLogger(_name).setLevel(logging.ERROR)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OCR images or PDFs with PaddleOCR")
    parser.add_argument("inputs", nargs="+", help="image/PDF paths")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of plain text")
    parser.add_argument("--lang", default="ch", help="OCR language (default: ch)")
    return parser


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

    documents = []
    for path in args.inputs:
        for result in ocr.predict(path):
            texts = result.get("rec_texts") or []
            scores = result.get("rec_scores") or []
            documents.append(
                {
                    "file": path,
                    "page_index": int(result.get("page_index") or 0),
                    "lines": [
                        {"text": text, "score": round(float(score), 4)}
                        for text, score in zip(texts, scores)
                    ],
                }
            )

    if args.json:
        print(json.dumps(documents, ensure_ascii=False, indent=2))
        return 0

    for doc in documents:
        suffix = f" (page {doc['page_index'] + 1})" if doc["page_index"] else ""
        print(f"## {doc['file']}{suffix}")
        for line in doc["lines"]:
            print(line["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

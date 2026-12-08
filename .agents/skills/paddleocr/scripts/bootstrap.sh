#!/usr/bin/env bash
# Create the isolated OCR environment for the paddleocr skill.
set -euo pipefail

OCR_VENV="${OCR_VENV:-$HOME/.venvs/ocr}"
PY_VERSION="${OCR_PYTHON_VERSION:-3.12}"
PADDLE_VERSION="3.3.1"
PADDLEOCR_VERSION="3.7.0"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv is required. Install it: https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi

echo "→ creating venv: $OCR_VENV (Python $PY_VERSION)"
uv venv "$OCR_VENV" --python "$PY_VERSION"

if [[ -x "$OCR_VENV/bin/python" ]]; then
  OCR_PY="$OCR_VENV/bin/python"
elif [[ -x "$OCR_VENV/Scripts/python.exe" ]]; then
  OCR_PY="$OCR_VENV/Scripts/python.exe"
else
  echo "error: python not found in $OCR_VENV" >&2
  exit 1
fi

echo "→ installing paddlepaddle==$PADDLE_VERSION paddleocr==$PADDLEOCR_VERSION"
uv pip install --python "$OCR_PY" \
  "paddlepaddle==$PADDLE_VERSION" \
  "paddleocr==$PADDLEOCR_VERSION"

echo "→ verifying"
"$OCR_PY" - <<'PY'
import paddle
import paddleocr

print(f"paddle {paddle.__version__} / paddleocr {paddleocr.__version__}")
PY

cat <<EOF
✓ OCR environment ready: $OCR_PY

Next:
  export OCR_PYTHON="$OCR_PY"
  "$OCR_PY" scripts/ocr.py path/to/image.png

Models download on first run into ~/.paddlex/official_models.
Do not upgrade paddlepaddle/paddleocr without re-running the smoke test:
  python3 tests/smoke_ocr.py
EOF

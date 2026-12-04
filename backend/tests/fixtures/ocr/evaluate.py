"""Measure OCR accuracy on the fixture set with the REAL Tesseract engine.

    uv run python -m tests.fixtures.ocr.evaluate            # writes docs/ocr-accuracy.md
    uv run python -m tests.fixtures.ocr.evaluate --stdout   # print only

Each fixture goes through exactly the production path (decode_image ->
preprocess -> TesseractEngine) and, for comparison, through Tesseract with
only grayscale conversion (no autocontrast/upscale/binarize), so the report
shows whether the preprocessing pipeline actually helps (roadmap Sprint 5,
exercise 1).

If Tesseract is not installed this script stops with an error. It never
writes made-up numbers.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.ocr.engine import PAGE_SEGMENTATION_MODE, TesseractEngine
from app.ocr.image import decode_image
from app.ocr.metrics import ZERO, ErrorCounts, error_counts
from app.ocr.preprocessing import PIPELINE_ID, preprocess

HERE = Path(__file__).resolve().parent
REPORT = HERE.parents[3] / "docs" / "ocr-accuracy.md"
CATEGORY_ORDER = [
    "printed", "receipt", "screenshot", "rotated", "low_contrast", "blurry",
    "handwriting_neat", "handwriting_difficult",
]  # fmt: skip


@dataclass(frozen=True, slots=True)
class Outcome:
    file: str
    category: str
    script: str
    expected: str
    pipeline_text: str
    pipeline: ErrorCounts
    baseline: ErrorCounts
    mean_confidence: float | None


def evaluate(engine: TesseractEngine) -> list[Outcome]:
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    outcomes = []
    for fixture in manifest["fixtures"]:
        data = (HERE / fixture["file"]).read_bytes()
        decoded = decode_image(data, max_pixels=25_000_000)
        processed = engine.extract(preprocess(decoded.image), timeout_seconds=60)
        baseline = engine.extract(decoded.image.convert("L"), timeout_seconds=60)
        expected = fixture["expected_text"]
        outcomes.append(
            Outcome(
                file=fixture["file"],
                category=fixture["category"],
                script=fixture["script"],
                expected=expected,
                pipeline_text=processed.text,
                pipeline=error_counts(expected, processed.text),
                baseline=error_counts(expected, baseline.text),
                mean_confidence=(
                    None if processed.mean_confidence is None else float(processed.mean_confidence)
                ),
            )
        )
    return outcomes


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _pool(outcomes: list[Outcome], attr: str) -> ErrorCounts:
    total = ZERO
    for outcome in outcomes:
        total = total + getattr(outcome, attr)
    return total


def report(outcomes: list[Outcome], engine: TesseractEngine) -> str:
    by_category: dict[str, list[Outcome]] = defaultdict(list)
    by_script: dict[str, list[Outcome]] = defaultdict(list)
    for outcome in outcomes:
        by_category[outcome.category].append(outcome)
        by_script[outcome.script].append(outcome)

    def row(label: str, group: list[Outcome]) -> str:
        pipe, base = _pool(group, "pipeline"), _pool(group, "baseline")
        return (
            f"| {label} | {len(group)} | {_pct(pipe.wer)} | {_pct(pipe.cer)} "
            f"| {_pct(base.wer)} | {_pct(base.cer)} |"
        )

    header = "| Group | Images | WER | CER | WER (no preprocessing) | CER (no preprocessing) |"
    divider = "|---|---|---|---|---|---|"
    lines = [
        "# OCR accuracy report",
        "",
        f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC by "
        "`backend/tests/fixtures/ocr/evaluate.py` (do not edit by hand).",
        "",
        f"- Engine: Tesseract {engine.version}, languages `{engine.languages}`, "
        f"`--psm {PAGE_SEGMENTATION_MODE}`",
        f"- Pipeline: `{PIPELINE_ID}`",
        f"- Fixtures: {len(outcomes)} synthetic images in `backend/tests/fixtures/ocr/`",
        "- Metrics: word/character error rate (lower is better), pooled over all words or "
        "characters in each group; texts lower-cased and whitespace-normalised first.",
        "",
        "> **Limitation:** every fixture is synthetic (rendered from known text). The "
        "handwriting groups use handwriting-*style* fonts, not real handwriting; real "
        "handwritten lists will score worse than shown here. Add real, consented photos "
        "to `manifest.json` to measure them.",
        "",
        "## Summary",
        "",
        header,
        divider,
        row("**All images**", outcomes),
        row("Printed text (all non-handwriting)", by_script["printed"]),
        row("Handwriting-style", by_script["handwriting"]),
        "",
        "## By category",
        "",
        header,
        divider,
        *[row(c, by_category[c]) for c in CATEGORY_ORDER if c in by_category],
        "",
        "## Per image",
        "",
        "| Image | Category | WER | CER | Mean confidence | Recognised text |",
        "|---|---|---|---|---|---|",
    ]
    for outcome in outcomes:
        recognised = outcome.pipeline_text.replace("|", "\\|").replace("\n", " / ") or "*(nothing)*"
        confidence = "n/a" if outcome.mean_confidence is None else f"{outcome.mean_confidence:.1f}"
        lines.append(
            f"| `{outcome.file}` | {outcome.category} | {_pct(outcome.pipeline.wer)} "
            f"| {_pct(outcome.pipeline.cer)} | {confidence} | {recognised[:120]} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdout", action="store_true", help="print instead of writing the report")
    args = parser.parse_args()
    settings = get_settings()
    engine = TesseractEngine(settings.tesseract_cmd, settings.ocr_languages)
    if not engine.is_available():
        print(
            "Tesseract is not installed (or TESSERACT_CMD is wrong): no accuracy can be measured.",
            file=sys.stderr,
        )
        return 2
    text = report(evaluate(engine), engine)
    if args.stdout:
        print(text)
    else:
        REPORT.write_text(text, encoding="utf-8")
        print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

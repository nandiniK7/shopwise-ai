# OCR evaluation fixtures

21 synthetic images with exact expected text (`manifest.json`), used to measure OCR
accuracy (word/character error rate) per category. Report: [docs/ocr-accuracy.md](../../../../docs/ocr-accuracy.md).

| Category | Images | What it simulates |
|---|---|---|
| `printed` | 4 | Clean typed lists (Arial, Times, Calibri with bullets, small Consolas) |
| `receipt` | 3 | Shop bills with price columns, a narrow receipt, a faded thermal receipt |
| `screenshot` | 3 | Notes app (light and dark mode), a chat bubble |
| `rotated` | 2 | 7° tilt; a phone photo stored sideways with EXIF orientation 6 |
| `low_contrast` | 2 | Grey on grey; faint ink on yellow paper |
| `blurry` | 2 | Gaussian blur; blur + noise + heavy JPEG compression |
| `handwriting_neat` | 3 | Handwriting-**style** fonts |
| `handwriting_difficult` | 2 | Handwriting-style fonts with per-line tilt, blur and noise |

**Limitations:** every image is synthetic, and the handwriting categories are fonts, not real
handwriting, so they overestimate real handwriting accuracy.

```bash
python -m uv run python -m tests.fixtures.ocr.generate   # regenerate (needs Windows fonts)
python -m uv run python -m tests.fixtures.ocr.evaluate   # measure (needs Tesseract)
```

The images and manifest are committed, so evaluation never depends on local fonts. To add a
real photo: copy it here and add `{"file", "category", "script", "synthetic": false,
"expected_text"}` to `manifest.json`.

# OCR accuracy report

Generated 2026-11-23 00:02 UTC by `backend/tests/fixtures/ocr/evaluate.py` (do not edit by hand).

- Engine: Tesseract 5.4.0, languages `eng`, `--psm 6`
- Pipeline: `gray-autocontrast-upscale-binarize-v1`
- Fixtures: 21 synthetic images in `backend/tests/fixtures/ocr/`
- Metrics: word/character error rate (lower is better), pooled over all words or characters in each group; texts lower-cased and whitespace-normalised first.

> **Limitation:** every fixture is synthetic (rendered from known text). The handwriting groups use handwriting-*style* fonts, not real handwriting; real handwritten lists will score worse than shown here. Add real, consented photos to `manifest.json` to measure them.

## Summary

| Group | Images | WER | CER | WER (no preprocessing) | CER (no preprocessing) |
|---|---|---|---|---|---|
| **All images** | 21 | 8.9% | 2.2% | 7.7% | 2.4% |
| Printed text (all non-handwriting) | 16 | 4.4% | 0.9% | 3.5% | 1.3% |
| Handwriting-style | 5 | 23.0% | 6.6% | 21.0% | 6.4% |

## By category

| Group | Images | WER | CER | WER (no preprocessing) | CER (no preprocessing) |
|---|---|---|---|---|---|
| printed | 4 | 2.4% | 0.6% | 1.2% | 0.3% |
| receipt | 3 | 8.3% | 1.5% | 6.7% | 1.5% |
| screenshot | 3 | 3.2% | 0.4% | 0.0% | 0.0% |
| rotated | 2 | 10.8% | 2.5% | 13.5% | 6.8% |
| low_contrast | 2 | 0.0% | 0.0% | 0.0% | 0.0% |
| blurry | 2 | 2.7% | 0.6% | 2.7% | 0.6% |
| handwriting_neat | 3 | 20.0% | 5.6% | 21.7% | 6.0% |
| handwriting_difficult | 2 | 27.5% | 8.0% | 20.0% | 6.9% |

## Per image

| Image | Category | WER | CER | Mean confidence | Recognised text |
|---|---|---|---|---|---|
| `printed-arial.png` | printed | 0.0% | 0.0% | 93.0 | Aashirvaad atta 5 kg / Tata salt 1 kg / Amul milk 2 litre / toor dal 1 kg / sugar 2 kg / Fortune oil 1 litre |
| `printed-times.png` | printed | 5.0% | 1.2% | 94.7 | basmati rice 5 kg / moong dal 500 g / Amul butter 500 g / eggs 12 / onions 2 kg / tomatoes \| kg |
| `printed-calibri-bullets.png` | printed | 0.0% | 0.0% | 94.7 | - Surf Excel 1 kg / - Vim bar 3 / - Colgate toothpaste 200 g / - Dettol soap 4 / - Lizol 975 ml |
| `printed-consolas-small.png` | printed | 5.9% | 1.5% | 89.0 | besan 1 kg / poha 50@ g / jeera 100 g / haldi powder 200 g / chana dal 1 kg |
| `receipt-courier.png` | receipt | 9.5% | 1.8% | 91.8 | FRESH MART BILL / Aashirvaad Atta 5kg 245.00 / Tata Salt lkg 28.00 / Amul Milk 1L 66.00 / Toor Dal lkg 160.00 / TOTAL 49 |
| `receipt-consolas-narrow.png` | receipt | 5.6% | 1.0% | 89.7 | KIRANA STORE / Sugar 2kg 90.60 / Moong Dal 500g 75.00 / Fortune Oil 1L 155.00 / Eggs 12 84.00 / TOTAL 404.00 |
| `receipt-faded-thermal.png` | receipt | 9.5% | 1.8% | 89.4 | FRESH MART BILL / Aashirvaad Atta 5kg 245.00 / Tata Salt lkg 28.00 / Amul Milk 1L 66.00 / Toor Dal lkg 160.00 / TOTAL 49 |
| `screenshot-light.png` | screenshot | 0.0% | 0.0% | 95.1 | Shopping / Aashirvaad atta 5 kg / Tata salt 1 kg / Amul milk 2 litre / toor dal 1 kg / sugar 2 kg / Fortune oil 1 litre |
| `screenshot-dark.png` | screenshot | 0.0% | 0.0% | 95.0 | Shopping / basmati rice 5 kg / moong dal 500 g / Amul butter 500 g / eggs 12 / onions 2 kg / tomatoes 1 kg |
| `screenshot-chat.png` | screenshot | 11.8% | 1.5% | 89.4 | besan 1 kg / poha 500 g / Jeera 100g / haldi powder 200 g / chana dal 1 kg |
| `handwriting-neat-segoe-print.png` | handwriting_neat | 4.3% | 1.0% | 92.3 | Aashirvaad atta 5 kg / Tata salt 1 kg / Awul milk 2 litre / toor dal 1 kg / sugar 2 kg / Fortune oil 1 litre |
| `handwriting-neat-ink-free.png` | handwriting_neat | 25.0% | 8.2% | 82.8 | basmati rice 5 ka / moong dal 500 g / Amul butter 500 4 / CIS 12 / onions 2 ky / tomatoes 1 ka |
| `handwriting-neat-lucida.png` | handwriting_neat | 35.3% | 9.0% | 70.4 | besa 1 ky / poha 500 gy / jeera 100 gy / hoaldi powder 200 g / chana del 1 kg |
| `handwriting-difficult-script.png` | handwriting_difficult | 17.6% | 3.9% | 88.3 | Surf Excel 1 kg / Viw bar 3 / Colgate toothpaste 200 g / Dettol soap 4 / Lizol 9775 wl |
| `handwriting-difficult-ink-free-blurred.jpg` | handwriting_difficult | 34.8% | 11.2% | 79.7 | ashirvaad atta 5 ky / Tata salt 4 / Amul milk 2 ite / toor dal 1 ky / sugar 2 kd / Fortune oil 4 litre |
| `rotated-7-degrees.png` | rotated | 20.0% | 4.7% | 82.0 | basmati rice 5 KS / moong dal 500 9 / Amul butter 500 9 / eggs 12 / onions 2 kg / tomatoes 1 kd |
| `rotated-exif-90.jpg` | rotated | 0.0% | 0.0% | 95.1 | Surf Excel 1 kg / Vim bar 3 / Colgate toothpaste 200 g / Dettol soap 4 / Lizol 975 ml |
| `low-contrast-grey.png` | low_contrast | 0.0% | 0.0% | 92.1 | besan 1 kg / poha 500 g / jeera 100 g / haldi powder 200 g / chana dal 1 kg |
| `low-contrast-yellow-paper.png` | low_contrast | 0.0% | 0.0% | 95.5 | Aashirvaad atta 5 kg / Tata salt 1 kg / Amul milk 2 litre / toor dal 1 kg / sugar 2 kg / Fortune oil 1 litre |
| `blurry-gaussian.png` | blurry | 0.0% | 0.0% | 94.5 | basmati rice 5 kg / moong dal 500 g / Amul butter 500 g / eggs 12 / onions 2 kg / tomatoes 1 kg |
| `blurry-noisy-jpeg.jpg` | blurry | 5.9% | 1.3% | 94.2 | Surf Excel \| kg / Vim bar 3 / Colgate toothpaste 200 g / Dettol soap 4 / Lizol 975 ml |

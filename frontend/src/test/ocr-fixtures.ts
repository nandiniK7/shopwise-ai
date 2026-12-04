import type { OcrExtraction, OcrSuggestion } from "@/lib/api/types";

import { LIST_ID } from "./fixtures";

function suggestion(overrides: Partial<OcrSuggestion>): OcrSuggestion {
  return {
    raw_text: "",
    name: "",
    brand: null,
    quantity: null,
    unit: null,
    unit_dimension: null,
    base_quantity: null,
    category_hint: null,
    confidence: "high",
    warnings: [],
    ocr_confidence: 90,
    ...overrides,
  };
}

export const EXTRACTION_ID = "9c5d6f3a-1b2c-4d5e-8f90-0a1b2c3d4e5f";

export function extraction(overrides: Partial<OcrExtraction> = {}): OcrExtraction {
  return {
    id: EXTRACTION_ID,
    status: "succeeded",
    shopping_list_id: LIST_ID,
    original_filename: "list.jpg",
    image: { mime_type: "image/jpeg", size_bytes: 120_000, width: 1200, height: 1600 },
    engine: "tesseract",
    engine_version: "5.4.0",
    languages: "eng",
    preprocessing: "gray-autocontrast-upscale-binarize-v1",
    mean_confidence: 76.4,
    error_code: null,
    warnings: [],
    reliability_notice:
      "OCR results may contain errors, especially for handwriting. Please review every item before saving.",
    processing_ms: 1840,
    created_at: "2026-11-23T10:00:00Z",
    raw_text: "Aashirvad ata 5kg\nmilk 2\nTOTAL 450",
    lines: [
      { text: "Aashirvad ata 5kg", confidence: 91.5 },
      { text: "milk 2", confidence: 42.25 },
      { text: "TOTAL 450", confidence: 95 },
    ],
    parsed: {
      parser_version: "rules-v1",
      items: [
        suggestion({
          raw_text: "Aashirvad ata 5kg",
          name: "ata",
          brand: "Aashirvaad",
          quantity: "5",
          unit: "kg",
          ocr_confidence: 91.5,
        }),
        suggestion({
          raw_text: "milk 2",
          name: "milk",
          confidence: "low",
          ocr_confidence: 42.25,
          warnings: [
            { code: "missing_unit", message: "Found '2' but no unit. Please choose a unit." },
            {
              code: "low_ocr_confidence",
              message: "OCR wasn't sure about this line (42% confidence). Please check it.",
            },
          ],
        }),
        suggestion({ raw_text: "TOTAL 450", name: "total", confidence: "low", ocr_confidence: 95 }),
      ],
      discarded_lines: [],
    },
    ...overrides,
  };
}

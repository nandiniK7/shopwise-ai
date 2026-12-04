"""Preprocessing pipeline ``gray-autocontrast-upscale-binarize-v1`` (ADR-013).

Deterministic: the same input always yields the same output, so an extraction
can be reproduced and pipeline versions compared on the fixture set. Any change
to these steps must get a new identifier.

1. flatten transparency onto white, then grayscale;
2. autocontrast (1 % cut-off on each end of the histogram);
3. resize: small images are upscaled (Tesseract wants ~20-40 px tall text),
   very large ones downscaled (speed); Lanczos resampling;
4. binarize with Otsu's threshold (computed from the histogram, no randomness).
"""

from __future__ import annotations

from PIL import Image, ImageOps

PIPELINE_ID = "gray-autocontrast-upscale-binarize-v1"

UPSCALE_BELOW_LONG_SIDE = 1600
MAX_UPSCALE_FACTOR = 3.0
DOWNSCALE_ABOVE_LONG_SIDE = 4000
AUTOCONTRAST_CUTOFF = 1


def _to_grayscale(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        image = Image.alpha_composite(background, rgba)  # transparent -> white, not black
    return image.convert("L")


def _target_size(width: int, height: int) -> tuple[int, int]:
    long_side = max(width, height)
    if long_side < UPSCALE_BELOW_LONG_SIDE:
        factor = min(MAX_UPSCALE_FACTOR, UPSCALE_BELOW_LONG_SIDE / long_side)
    elif long_side > DOWNSCALE_ABOVE_LONG_SIDE:
        factor = DOWNSCALE_ABOVE_LONG_SIDE / long_side
    else:
        return width, height
    return max(1, round(width * factor)), max(1, round(height * factor))


def otsu_threshold(histogram: list[int]) -> int:
    """Threshold maximising the between-class variance of a 256-bin histogram."""
    total = sum(histogram)
    if total == 0:
        return 128
    weighted_total = sum(level * count for level, count in enumerate(histogram))
    background_count = background_sum = 0
    best_threshold, best_variance = 0, -1.0
    for level in range(256):
        background_count += histogram[level]
        if background_count == 0:
            continue
        foreground_count = total - background_count
        if foreground_count == 0:
            break
        background_sum += level * histogram[level]
        mean_background = background_sum / background_count
        mean_foreground = (weighted_total - background_sum) / foreground_count
        variance = background_count * foreground_count * (mean_background - mean_foreground) ** 2
        if variance > best_variance:
            best_variance, best_threshold = variance, level
    return best_threshold


def preprocess(image: Image.Image) -> Image.Image:
    """Return a black-on-white, 8-bit image ready for Tesseract."""
    gray = _to_grayscale(image)
    gray = ImageOps.autocontrast(gray, cutoff=AUTOCONTRAST_CUTOFF)
    size = _target_size(*gray.size)
    if size != gray.size:
        gray = gray.resize(size, Image.Resampling.LANCZOS)
    threshold = otsu_threshold(gray.histogram())
    return gray.point(lambda value: 255 if value > threshold else 0)

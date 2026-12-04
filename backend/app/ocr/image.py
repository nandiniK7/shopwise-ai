"""Decode and validate an uploaded image, entirely in memory.

The format is decided by DECODING the bytes with Pillow, never by the filename
or the client's Content-Type header: a renamed ``.exe`` is simply not an image.
Pixel dimensions are checked from the header *before* the pixel data is
decoded, so a decompression bomb (a tiny file declaring 30 000 x 30 000 pixels)
is refused without allocating gigabytes.
"""

from __future__ import annotations

import hashlib
import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps

ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class ImageRejectedError(Exception):
    """Base for validation failures; ``code`` matches the API error codes."""

    code = "unprocessable_image"


class UnsupportedImageError(ImageRejectedError):
    code = "unsupported_media_type"


class UnprocessableImageError(ImageRejectedError):
    code = "unprocessable_image"


@dataclass(frozen=True, slots=True)
class DecodedImage:
    image: Image.Image  # EXIF orientation already applied
    mime_type: str
    width: int  # as displayed, i.e. after EXIF orientation
    height: int
    size_bytes: int
    sha256: str


def decode_image(data: bytes, *, max_pixels: int) -> DecodedImage:
    if not data:
        raise UnsupportedImageError("The file is empty.")
    digest = hashlib.sha256(data).hexdigest()

    with warnings.catch_warnings():
        # Pillow warns (then errors) about very large images; treat both as errors.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            image = Image.open(io.BytesIO(data))  # reads the header only
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            # Pillow's own guard (far above our limit): an image, but an unacceptable one.
            raise UnprocessableImageError(
                f"The image is too large. The limit is {max_pixels // 1_000_000} megapixels."
            ) from None
        except Exception:  # UnidentifiedImageError, codec errors...
            # Not an image Pillow recognises (e.g. an .exe renamed to .jpg).
            raise UnsupportedImageError("The file is not a JPEG, PNG or WebP image.") from None

        if image.format not in ALLOWED_FORMATS:
            raise UnsupportedImageError(
                f"{image.format or 'These'} images are not supported. "
                "Upload a JPEG, PNG or WebP image."
            )
        width, height = image.size
        if width <= 0 or height <= 0:
            raise UnprocessableImageError("The image has no pixels.")
        if width * height > max_pixels:
            raise UnprocessableImageError(
                f"The image is too large ({width} x {height} pixels). "
                f"The limit is {max_pixels // 1_000_000} megapixels."
            )
        try:
            image.load()  # now decode the pixels; truncated/corrupt files fail here
            oriented = ImageOps.exif_transpose(image)  # phone photos store rotation in EXIF
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError,
                Image.DecompressionBombWarning):  # fmt: skip
            raise UnprocessableImageError("The image is damaged or incomplete.") from None

    return DecodedImage(
        image=oriented,
        mime_type=ALLOWED_FORMATS[image.format],
        width=oriented.width,
        height=oriented.height,
        size_bytes=len(data),
        sha256=digest,
    )

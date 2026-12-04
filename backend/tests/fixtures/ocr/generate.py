"""Generate the OCR evaluation fixtures (run on Windows: it uses Windows fonts).

    uv run python -m tests.fixtures.ocr.generate

Every image is SYNTHETIC: rendered from known ground-truth text, so the
expected text is exact. Categories simulate real conditions (receipts,
screenshots, rotation, low contrast, blur, JPEG artefacts).

IMPORTANT LIMITATION: the "handwriting" categories are rendered with
handwriting-STYLE fonts (Segoe Print, Ink Free, Lucida Handwriting, Segoe
Script) with added jitter. They are a stand-in, not real handwriting: real
handwritten lists vary far more, so accuracy on real handwriting will be
lower than measured here. Replace or extend them with real, consented photos
(add the file + expected text to manifest.json) to measure real handwriting.

Output is deterministic (fixed random seed); the PNG/JPEG files and
manifest.json are committed, so evaluation never depends on local fonts.
"""

from __future__ import annotations

import io
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = Path("C:/Windows/Fonts")
SEED = 20261123

GROCERIES = [
    ["Aashirvaad atta 5 kg", "Tata salt 1 kg", "Amul milk 2 litre", "toor dal 1 kg",
     "sugar 2 kg", "Fortune oil 1 litre"],
    ["basmati rice 5 kg", "moong dal 500 g", "Amul butter 500 g", "eggs 12",
     "onions 2 kg", "tomatoes 1 kg"],
    ["Surf Excel 1 kg", "Vim bar 3", "Colgate toothpaste 200 g", "Dettol soap 4",
     "Lizol 975 ml"],
    ["besan 1 kg", "poha 500 g", "jeera 100 g", "haldi powder 200 g", "chana dal 1 kg"],
]  # fmt: skip

RECEIPT = [
    ["FRESH MART  BILL", "Aashirvaad Atta 5kg   245.00", "Tata Salt 1kg      28.00",
     "Amul Milk 1L       66.00", "Toor Dal 1kg      160.00", "TOTAL             499.00"],
    ["KIRANA STORE", "Sugar 2kg          90.00", "Moong Dal 500g     75.00",
     "Fortune Oil 1L    155.00", "Eggs 12            84.00", "TOTAL             404.00"],
]  # fmt: skip


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def render(
    lines: list[str],
    font_name: str,
    *,
    size: int = 44,
    paper: object = "white",
    ink: object = "black",
    margin: int = 60,
    spacing: float = 1.6,
    width: int = 1100,
    bullet: str = "",
    jitter: float = 0.0,
    rng: random.Random | None = None,
) -> Image.Image:
    face = font(font_name, size)
    line_height = int(size * spacing)
    image = Image.new("RGB", (width, margin * 2 + line_height * len(lines)), paper)  # type: ignore[arg-type]
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(lines):
        x = margin + (rng.uniform(-jitter, jitter) * 4 if rng and jitter else 0)
        y = (
            margin
            + index * line_height
            + (rng.uniform(-jitter, jitter) * 3 if rng and jitter else 0)
        )
        if jitter and rng:
            # Draw each line on its own layer with a small random tilt (uneven handwriting).
            # The layer has a line of headroom above and below, and is rotated about the
            # START of the text, so a tilt never pushes letters outside the layer.
            pad = line_height
            layer = Image.new("L", (width, line_height + 2 * pad), 0)
            ImageDraw.Draw(layer).text((0, pad), bullet + line, font=face, fill=255)
            tilt = rng.uniform(-jitter, jitter)
            layer = layer.rotate(
                tilt, resample=Image.Resampling.BICUBIC, center=(0, pad + size // 2), fillcolor=0
            )
            colour = Image.new("RGB", layer.size, ink)  # type: ignore[arg-type]
            image.paste(colour, (int(x), int(y) - pad), layer)
        else:
            draw.text((x, y), bullet + line, font=face, fill=ink)  # type: ignore[arg-type]
    return image


def screenshot(lines: list[str], *, dark: bool = False) -> Image.Image:
    paper, ink, chrome = ((32, 33, 36), (232, 234, 237), (48, 49, 52)) if dark else (
        (248, 249, 250), (32, 33, 36), (230, 232, 234))  # fmt: skip
    body = render(lines, "segoeui.ttf", size=30, paper=paper, ink=ink, width=720,
                  margin=40, spacing=2.0)  # fmt: skip
    image = Image.new("RGB", (720, body.height + 90), paper)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 720, 70), fill=chrome)  # app bar
    draw.text((24, 18), "Shopping", font=font("segoeuib.ttf" if (FONTS / "segoeuib.ttf").exists()
              else "segoeui.ttf", 30), fill=ink)  # fmt: skip
    image.paste(body, (0, 90))
    return image


def chat_bubble(lines: list[str]) -> Image.Image:
    face = font("segoeui.ttf", 30)
    image = Image.new("RGB", (760, 120 + 52 * len(lines)), (236, 229, 221))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((40, 40, 700, 80 + 52 * len(lines)), radius=24, fill=(220, 248, 198))
    for index, line in enumerate(lines):
        draw.text((70, 60 + index * 52), line, font=face, fill=(17, 27, 33))
    return image


def degrade_low_contrast(
    image: Image.Image, paper: tuple[int, int, int], ink_level: int
) -> Image.Image:
    gray = image.convert("L")
    return gray.point(lambda v: ink_level + (v * (paper[0] - ink_level)) // 255).convert("RGB")


def add_noise(image: Image.Image, rng: random.Random, amount: int) -> Image.Image:
    noisy = image.copy()
    pixels = noisy.load()
    for _ in range(noisy.width * noisy.height // 40):
        x, y = rng.randrange(noisy.width), rng.randrange(noisy.height)
        r, g, b = pixels[x, y]  # type: ignore[index, misc]
        delta = rng.randint(-amount, amount)
        pixels[x, y] = tuple(max(0, min(255, c + delta)) for c in (r, g, b))  # type: ignore[index]
    return noisy


def build() -> list[dict[str, object]]:
    rng = random.Random(SEED)  # noqa: S311 - reproducible fixture jitter, not security
    fixtures: list[tuple[str, str, str, Image.Image, list[str], dict[str, object]]] = []

    def add(name, category, script, image, lines, **save):  # type: ignore[no-untyped-def]
        fixtures.append((name, category, script, image, lines, save))

    # printed
    add("printed-arial", "printed", "printed", render(GROCERIES[0], "arial.ttf"), GROCERIES[0])
    add(
        "printed-times",
        "printed",
        "printed",
        render(GROCERIES[1], "times.ttf", size=48),
        GROCERIES[1],
    )
    add(
        "printed-calibri-bullets",
        "printed",
        "printed",
        render(GROCERIES[2], "calibri.ttf", bullet="- "),
        [f"- {x}" for x in GROCERIES[2]],
    )
    add(
        "printed-consolas-small",
        "printed",
        "printed",
        render(GROCERIES[3], "consola.ttf", size=26, width=700),
        GROCERIES[3],
    )
    # receipts
    add(
        "receipt-courier",
        "receipt",
        "printed",
        render(RECEIPT[0], "cour.ttf", size=34, width=820, spacing=1.4),
        RECEIPT[0],
    )
    add(
        "receipt-consolas-narrow",
        "receipt",
        "printed",
        render(RECEIPT[1], "consola.ttf", size=24, width=560, spacing=1.35),
        RECEIPT[1],
    )
    faded = degrade_low_contrast(render(RECEIPT[0], "cour.ttf", size=32, width=800, spacing=1.4),
                                 (246, 243, 232), 150)  # fmt: skip
    add("receipt-faded-thermal", "receipt", "printed", faded, RECEIPT[0])
    # screenshots
    add(
        "screenshot-light",
        "screenshot",
        "printed",
        screenshot(GROCERIES[0]),
        ["Shopping", *GROCERIES[0]],
    )
    add("screenshot-dark", "screenshot", "printed", screenshot(GROCERIES[1], dark=True),
        ["Shopping", *GROCERIES[1]])  # fmt: skip
    add("screenshot-chat", "screenshot", "printed", chat_bubble(GROCERIES[3]), GROCERIES[3])
    # handwriting-style fonts (NOT real handwriting; see module docstring)
    add("handwriting-neat-segoe-print", "handwriting_neat", "handwriting",
        render(GROCERIES[0], "segoepr.ttf", size=46, paper=(252, 251, 245), ink=(20, 40, 120)),
        GROCERIES[0])  # fmt: skip
    add(
        "handwriting-neat-ink-free",
        "handwriting_neat",
        "handwriting",
        render(GROCERIES[1], "Inkfree.ttf", size=50, ink=(30, 30, 30)),
        GROCERIES[1],
    )
    add(
        "handwriting-neat-lucida",
        "handwriting_neat",
        "handwriting",
        render(GROCERIES[3], "LHANDW.TTF", size=38),
        GROCERIES[3],
    )
    add("handwriting-difficult-script", "handwriting_difficult", "handwriting",
        render(GROCERIES[2], "segoesc.ttf", size=40, ink=(40, 40, 90), jitter=3.0, rng=rng),
        GROCERIES[2])  # fmt: skip
    messy = render(GROCERIES[0], "Inkfree.ttf", size=40, paper=(240, 236, 220), ink=(70, 70, 110),
                   jitter=4.0, rng=rng, spacing=1.7)  # fmt: skip
    add("handwriting-difficult-ink-free-blurred", "handwriting_difficult", "handwriting",
        add_noise(messy.filter(ImageFilter.GaussianBlur(1.2)), rng, 40), GROCERIES[0],
        format="JPEG", quality=55)  # fmt: skip
    # rotated
    add("rotated-7-degrees", "rotated", "printed",
        render(GROCERIES[1], "arial.ttf").rotate(7, expand=True, fillcolor="white",
                                                 resample=Image.Resampling.BICUBIC),
        GROCERIES[1])  # fmt: skip
    # Stored sideways with EXIF orientation 6, like a phone photo: the pipeline must turn it.
    add("rotated-exif-90", "rotated", "printed",
        render(GROCERIES[2], "arial.ttf").transpose(Image.Transpose.ROTATE_90), GROCERIES[2],
        format="JPEG", quality=92, exif_orientation=6)  # fmt: skip
    # low contrast
    add(
        "low-contrast-grey",
        "low_contrast",
        "printed",
        degrade_low_contrast(render(GROCERIES[3], "arial.ttf"), (200, 200, 200), 140),
        GROCERIES[3],
    )
    add(
        "low-contrast-yellow-paper",
        "low_contrast",
        "printed",
        render(GROCERIES[0], "calibri.ttf", paper=(250, 240, 190), ink=(170, 160, 120)),
        GROCERIES[0],
    )
    # blurry
    add(
        "blurry-gaussian",
        "blurry",
        "printed",
        render(GROCERIES[1], "arial.ttf").filter(ImageFilter.GaussianBlur(1.6)),
        GROCERIES[1],
    )
    add("blurry-noisy-jpeg", "blurry", "printed",
        add_noise(render(GROCERIES[2], "times.ttf").filter(ImageFilter.GaussianBlur(1.0)), rng, 50),
        GROCERIES[2], format="JPEG", quality=40)  # fmt: skip

    manifest = []
    for name, category, script, image, lines, save in fixtures:
        fmt = str(save.get("format", "PNG"))
        filename = f"{name}.{'jpg' if fmt == 'JPEG' else 'png'}"
        buffer = io.BytesIO()
        options: dict[str, object] = {}
        if fmt == "JPEG":
            options["quality"] = save.get("quality", 90)
        if "exif_orientation" in save:
            exif = Image.Exif()
            exif[0x0112] = save["exif_orientation"]
            options["exif"] = exif
        image.save(buffer, format=fmt, **options)
        (HERE / filename).write_bytes(buffer.getvalue())
        manifest.append(
            {
                "file": filename,
                "category": category,
                "script": script,
                "synthetic": True,
                "expected_text": "\n".join(lines),
            }
        )
    return manifest


def main() -> None:
    manifest = build()
    (HERE / "manifest.json").write_text(
        json.dumps(
            {
                "description": (
                    "Synthetic OCR evaluation fixtures rendered from known text by generate.py. "
                    "'handwriting' fixtures use handwriting-style fonts, NOT real handwriting."
                ),
                "fixtures": manifest,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(manifest)} fixtures to {HERE}")


if __name__ == "__main__":
    main()

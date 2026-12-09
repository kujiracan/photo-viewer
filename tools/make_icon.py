"""Generate assets/icon.ico (a simple "photo" icon) with Pillow.

Usage: python tools/make_icon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256
OUT = Path(__file__).resolve().parent.parent / "assets" / "icon.ico"


def draw(size: int = SIZE) -> Image.Image:
    s = size / 256
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Frame
    d.rounded_rectangle([16 * s, 36 * s, 240 * s, 220 * s], radius=28 * s,
                        fill=(36, 99, 235, 255))
    d.rounded_rectangle([32 * s, 52 * s, 224 * s, 204 * s], radius=16 * s,
                        fill=(224, 242, 254, 255))
    # Sun
    d.ellipse([150 * s, 70 * s, 194 * s, 114 * s], fill=(250, 204, 21, 255))
    # Mountains
    d.polygon([(32 * s, 204 * s), (100 * s, 110 * s), (168 * s, 204 * s)],
              fill=(22, 163, 74, 255))
    d.polygon([(110 * s, 204 * s), (165 * s, 135 * s), (224 * s, 204 * s)],
              fill=(21, 128, 61, 255))
    return im


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    draw().save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                            (128, 128), (256, 256)])
    print(f"wrote {OUT}")

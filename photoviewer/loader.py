"""Decodes image files with Pillow into QImage frames.

Runs in worker threads: only QImage (thread-safe) is created here, never QPixmap.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from PIL import Image, ImageOps, ImageSequence
from PySide6.QtGui import QImage

from .formats import register_plugins

# Upper bound for the decoded size of all frames of an animation (bytes).
ANIMATION_MEMORY_LIMIT = 500 * 1024 * 1024
DEFAULT_FRAME_DURATION_MS = 100
MIN_FRAME_DURATION_MS = 20

# Pillow refuses very large images by default (decompression bomb guard).
# A local viewer should open big panoramas, so raise the limit generously.
Image.MAX_IMAGE_PIXELS = 1_000_000_000


@dataclass
class LoadedImage:
    path: str
    frames: list[QImage] = field(default_factory=list)
    durations: list[int] = field(default_factory=list)
    width: int = 0
    height: int = 0
    format_name: str = ""
    file_size: int = 0
    error: str | None = None
    animation_truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.frames)

    @property
    def is_animated(self) -> bool:
        return len(self.frames) > 1

    @property
    def byte_size(self) -> int:
        return sum(f.sizeInBytes() for f in self.frames)


def _normalize(im: Image.Image) -> Image.Image:
    """Convert any Pillow mode to RGB or RGBA."""
    mode = im.mode
    if mode in ("RGB", "RGBA"):
        return im
    if mode.startswith("I;16") or mode in ("I", "F"):
        # High bit-depth grayscale: scale down to 8 bit instead of clipping.
        im = im.convert("F") if mode != "F" else im
        _lo, hi = im.getextrema()
        if hi > 255:
            full_scale = 65535.0 if mode.startswith("I;16") else float(hi)
            im = im.point(lambda v: v * (255.0 / full_scale))
        return im.convert("L").convert("RGB")
    if mode in ("RGBa", "LA", "La", "PA") or (
        mode == "P" and "transparency" in im.info
    ) or (mode == "L" and "transparency" in im.info):
        return im.convert("RGBA")
    if mode == "CMYK":
        return im.convert("RGB")
    return im.convert("RGBA" if "A" in mode else "RGB")


def _to_qimage(im: Image.Image) -> QImage:
    im = _normalize(im)
    if im.mode == "RGBA":
        fmt, bpp = QImage.Format.Format_RGBA8888, 4
    else:
        fmt, bpp = QImage.Format.Format_RGB888, 3
    data = im.tobytes("raw", im.mode)
    qimg = QImage(data, im.width, im.height, im.width * bpp, fmt)
    # copy() detaches from the Python bytes buffer so its lifetime doesn't matter.
    return qimg.copy()


def load_image(path: str) -> LoadedImage:
    register_plugins()
    result = LoadedImage(path=path)
    try:
        result.file_size = os.path.getsize(path)
        with Image.open(path) as im:
            result.format_name = im.format or os.path.splitext(path)[1].lstrip(".").upper()
            n_frames = getattr(im, "n_frames", 1)
            if getattr(im, "is_animated", False) and n_frames > 1:
                _load_animation(im, n_frames, result)
            else:
                im.load()
                frame = ImageOps.exif_transpose(im)
                result.frames = [_to_qimage(frame)]
                result.durations = [0]
        first = result.frames[0]
        result.width, result.height = first.width(), first.height()
    except Exception as exc:  # noqa: BLE001 - show any decode failure to the user
        result.frames = []
        result.durations = []
        result.error = _describe_error(exc, path)
    return result


def _describe_error(exc: Exception, path: str) -> str:
    from PIL import UnidentifiedImageError

    if isinstance(exc, UnidentifiedImageError):
        return "対応していない形式か、ファイルが壊れています"
    if isinstance(exc, MemoryError):
        return "メモリが不足しています"
    if isinstance(exc, PermissionError):
        return "ファイルにアクセスできません"
    message = str(exc).replace(path, os.path.basename(path))
    return f"{type(exc).__name__}: {message}"[:300]


def _load_animation(im: Image.Image, n_frames: int, result: LoadedImage) -> None:
    per_frame = im.width * im.height * 4
    if per_frame * n_frames > ANIMATION_MEMORY_LIMIT:
        # Too large to keep every frame in memory: show the first frame only.
        im.seek(0)
        result.frames = [_to_qimage(im.copy())]
        result.durations = [0]
        result.animation_truncated = True
        return

    for frame in ImageSequence.Iterator(im):
        duration = frame.info.get("duration") or DEFAULT_FRAME_DURATION_MS
        result.durations.append(max(int(duration), MIN_FRAME_DURATION_MS))
        # Pillow composites GIF/APNG/WebP frames already; force RGBA for
        # consistent output across frames.
        result.frames.append(_to_qimage(frame.convert("RGBA")))

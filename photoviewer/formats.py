"""Registers optional Pillow plugins and exposes the supported extensions."""

from PIL import Image

_registered = False

BASE_EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".apng", ".gif", ".bmp", ".dib",
    ".tif", ".tiff", ".webp", ".avif", ".avifs", ".ico", ".tga", ".ppm", ".pgm",
    ".pbm", ".pnm", ".psd", ".dds", ".qoi",
}
HEIF_EXTENSIONS = {".heic", ".heif", ".hif"}
JXL_EXTENSIONS = {".jxl"}

SUPPORTED_EXTENSIONS: set[str] = set(BASE_EXTENSIONS)


def register_plugins() -> None:
    """Register HEIF / JXL plugins if installed. Safe to call multiple times."""
    global _registered
    if _registered:
        return
    _registered = True

    try:
        from pillow_heif import register_heif_opener

        register_heif_opener()
        SUPPORTED_EXTENSIONS.update(HEIF_EXTENSIONS)
    except ImportError:
        pass

    try:
        import pillow_jxl  # noqa: F401  (registers the plugin on import)

        SUPPORTED_EXTENSIONS.update(JXL_EXTENSIONS)
    except ImportError:
        pass

    # Make sure Pillow has loaded every built-in plugin (AVIF, WebP, ...).
    Image.init()


def is_supported(path: str) -> bool:
    import os

    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTENSIONS


def file_dialog_filter() -> str:
    patterns = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS))
    return f"画像ファイル ({patterns});;すべてのファイル (*)"

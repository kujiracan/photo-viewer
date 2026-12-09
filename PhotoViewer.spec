# PyInstaller spec for Photo Viewer.  Build with:  pyinstaller PhotoViewer.spec
# One-folder build: starts faster than --onefile (no unpacking on each launch).

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

hiddenimports = (
    collect_submodules("pillow_heif")
    + collect_submodules("pillow_jxl")
)
binaries = collect_dynamic_libs("pillow_heif") + collect_dynamic_libs("pillow_jxl")

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=[("assets/icon.ico", "assets")],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter", "unittest", "pydoc", "doctest", "numpy", "ssl", "_ssl",
        "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
        "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDBus",
        "PySide6.QtOpenGL", "PySide6.QtPdf", "PySide6.QtSvg",
    ],
    noarchive=False,
)

# Not needed at runtime:
# - Qt translations and image format plugins (Pillow decodes, Qt only displays)
# - opengl32sw.dll: software OpenGL fallback (~20 MB); the viewer paints with
#   the raster engine and never uses OpenGL.
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/")]
a.binaries = [
    b for b in a.binaries
    if "/imageformats/" not in b[0].replace("\\", "/")
    and not b[0].lower().endswith("opengl32sw.dll")
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PhotoViewer",
    icon="assets/icon.ico",
    console=False,
    debug=False,
    strip=False,
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PhotoViewer",
)

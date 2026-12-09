"""Lightweight photo viewer.

Usage:
    python main.py [image file or folder]
"""

import os
import sys

from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication

from photoviewer.formats import register_plugins
from photoviewer.main_window import APP_NAME, MainWindow


def _resource_path(relative: str) -> str:
    # PyInstaller unpacks data files under sys._MEIPASS.
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def _set_app_icon(app: QApplication) -> None:
    path = _resource_path(os.path.join("assets", "icon.ico"))
    if not os.path.exists(path):
        return
    # Load through Pillow: Qt's own image format plugins are not bundled.
    from photoviewer.loader import load_image

    img = load_image(path)
    if img.ok:
        app.setWindowIcon(QIcon(QPixmap.fromImage(img.frames[0])))


def main() -> int:
    if sys.platform == "win32":
        # Show our icon (not python.exe's) in the taskbar.
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PhotoViewer")
        except (AttributeError, OSError):
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    window = MainWindow()
    window.show()

    # Plugins are registered after the window is visible to keep startup snappy.
    register_plugins()
    _set_app_icon(app)
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        window.open_path(args[0])

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

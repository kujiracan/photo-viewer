"""Lightweight photo viewer.

Usage:
    python main.py [image file or folder]
"""

import sys

from PySide6.QtWidgets import QApplication

from photoviewer.formats import register_plugins
from photoviewer.main_window import APP_NAME, MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    window = MainWindow()
    window.show()

    # Plugins are registered after the window is visible to keep startup snappy.
    register_plugins()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        window.open_path(args[0])

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

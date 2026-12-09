"""Main window: navigation, menus, status bar, fullscreen and slideshow."""

from __future__ import annotations

import os

from PySide6.QtCore import QByteArray, QSettings, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QFileDialog, QLabel, QMainWindow

from .cache import ImageCache
from .folder import FolderList
from .formats import file_dialog_filter
from .image_view import MODE_ACTUAL, MODE_FIT, MODE_SHRINK, MODES, ImageView
from .loader import LoadedImage

APP_NAME = "Photo Viewer"
SLIDESHOW_INTERVALS = (2, 3, 5, 10)
DEFAULT_SLIDESHOW_SEC = 3
SETTINGS_DIR_NAME = "PhotoViewer"
GEOMETRY_KEY = "window/geometry"
VIEW_MODE_KEY = "view/mode"


def settings_path() -> str:
    """%APPDATA%\\PhotoViewer\\settings.ini (an INI file, not the registry)."""
    base = os.environ.get("APPDATA") or QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.GenericConfigLocation
    )
    return os.path.join(base, SETTINGS_DIR_NAME, "settings.ini")


def settings() -> QSettings:
    # QSettings creates the folder and file on first write.
    return QSettings(settings_path(), QSettings.Format.IniFormat)


def _human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 750)
        self.setAcceptDrops(True)

        self.folder = FolderList()
        self.cache = ImageCache(self)
        self.cache.loaded.connect(self._on_loaded)

        self.view = ImageView(self)
        self.view.zoomChanged.connect(self._update_zoom_label)
        self.view.navigate.connect(self._step)
        self.view.doubleClicked.connect(self.toggle_fullscreen)
        self.view.fileDropped.connect(self.open_path)
        self.setCentralWidget(self.view)

        self._info_label = QLabel()
        self._zoom_label = QLabel()
        self._pos_label = QLabel()
        sb = self.statusBar()
        sb.addWidget(self._info_label, 1)
        sb.addPermanentWidget(self._zoom_label)
        sb.addPermanentWidget(self._pos_label)

        self._slideshow = QTimer(self)
        self._slideshow.setInterval(DEFAULT_SLIDESHOW_SEC * 1000)
        self._slideshow.timeout.connect(lambda: self._step(1))
        self._was_maximized = False
        # Geometry from before entering fullscreen, saved instead of the
        # fullscreen state when the window is closed while fullscreen.
        self._normal_geometry: QByteArray | None = None

        self._build_actions()
        self._restore_geometry()
        self._restore_view_mode()
        self.view.show_message("Ctrl+O で画像を開くか、ここにドラッグ＆ドロップしてください")

    # ----- setup ------------------------------------------------------
    def _action(self, text, slot, shortcuts=(), checkable=False) -> QAction:
        act = QAction(text, self)
        if shortcuts:
            act.setShortcuts([QKeySequence(s) for s in shortcuts])
        act.setCheckable(checkable)
        act.triggered.connect(slot)
        # Add to the window too so shortcuts work while the menu bar is hidden.
        self.addAction(act)
        return act

    def _build_actions(self) -> None:
        mb = self.menuBar()

        m = mb.addMenu("ファイル(&F)")
        m.addAction(self._action("開く(&O)...", self.open_dialog, ["Ctrl+O"]))
        m.addSeparator()
        m.addAction(self._action("終了(&X)", self.close, ["Ctrl+W", "Alt+F4"]))

        m = mb.addMenu("移動(&G)")
        # Alt+Left/Right and the Back/Forward keys: many mouse drivers map
        # side buttons or tilt wheels to these.
        m.addAction(self._action("前の画像", lambda: self._step(-1),
                                 ["Left", "Alt+Left", "PgUp", "Backspace", "Back"]))
        m.addAction(self._action("次の画像", lambda: self._step(1),
                                 ["Right", "Alt+Right", "PgDown", "Forward"]))
        m.addAction(self._action("最初の画像", lambda: self._go_to(0), ["Home"]))
        m.addAction(self._action("最後の画像", lambda: self._go_to(len(self.folder) - 1),
                                 ["End"]))

        m = mb.addMenu("表示(&V)")
        m.addAction(self._action("拡大", lambda: self.view.zoom_by(1.25),
                                 ["+", "Ctrl++", "=", "Ctrl+="]))
        m.addAction(self._action("縮小", lambda: self.view.zoom_by(0.8),
                                 ["-", "Ctrl+-"]))
        m.addSeparator()
        # Display mode: kept while moving between images and saved on exit.
        self._mode_group = QActionGroup(self)
        self._mode_actions: dict[str, QAction] = {}
        for mode, text, keys in (
            (MODE_SHRINK, "大きい画像のみ縮小", []),
            (MODE_FIT, "ウィンドウに合わせる", ["0", "Ctrl+0"]),
            (MODE_ACTUAL, "実際のサイズ (100%)", ["1", "Ctrl+1"]),
        ):
            act = self._action(text, lambda _=False, md=mode: self._set_mode(md),
                               keys, checkable=True)
            self._mode_group.addAction(act)
            self._mode_actions[mode] = act
            m.addAction(act)
        m.addSeparator()
        self._fullscreen_act = self._action("全画面表示", self.toggle_fullscreen,
                                            ["F11"], checkable=True)
        m.addAction(self._fullscreen_act)
        self._action("全画面を終了", self._escape, ["Esc"])

        m = mb.addMenu("スライドショー(&S)")
        self._slideshow_act = self._action("開始 / 停止", self.toggle_slideshow,
                                           ["F5"], checkable=True)
        m.addAction(self._slideshow_act)
        sub = m.addMenu("間隔")
        group = QActionGroup(self)
        for sec in SLIDESHOW_INTERVALS:
            act = QAction(f"{sec} 秒", self, checkable=True)
            act.setChecked(sec == DEFAULT_SLIDESHOW_SEC)
            act.triggered.connect(lambda _=False, s=sec: self._slideshow.setInterval(s * 1000))
            group.addAction(act)
            sub.addAction(act)

        m = mb.addMenu("アニメーション(&A)")
        self._pause_act = self._action("一時停止 / 再生", self._toggle_pause,
                                       ["Space"], checkable=True)
        m.addAction(self._pause_act)

    # ----- opening ----------------------------------------------------
    def open_dialog(self) -> None:
        start = os.path.dirname(self.folder.current) if self.folder.current else ""
        path, _ = QFileDialog.getOpenFileName(self, "画像を開く", start, file_dialog_filter())
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        if not os.path.exists(path):
            self.view.show_message(f"見つかりません: {path}")
            return
        self.cache.clear()
        if not self.folder.open(path):
            self.view.show_message("このフォルダには対応する画像がありません")
            self._update_title()
            return
        self._show_current()

    # ----- navigation -------------------------------------------------
    def _step(self, step: int) -> None:
        if len(self.folder) > 1 and self.folder.move(step):
            self._show_current()
            if self._slideshow.isActive():
                self._slideshow.start()  # restart the interval after manual moves

    def _go_to(self, index: int) -> None:
        if self.folder.go_to(index):
            self._show_current()

    def _show_current(self) -> None:
        path = self.folder.current
        if path is None:
            return
        self.cache.pin(path)
        self._update_title()
        item = self.cache.get(path)
        if item is not None:
            self._display(item)
        else:
            self._info_label.setText("読み込み中...")
            self.cache.request(path)
        for p in self.folder.neighbors(1):
            self.cache.request(p)

    def _on_loaded(self, result: LoadedImage) -> None:
        if result.path == self.folder.current:
            self._display(result)

    def _display(self, img: LoadedImage) -> None:
        if not img.ok:
            self.view.show_message(
                f"この画像を開けませんでした\n\n{os.path.basename(img.path)}\n{img.error}"
            )
            self._info_label.setText(img.error or "")
            return
        self.view.set_image(img)
        parts = [f"{img.width} × {img.height}", img.format_name, _human_size(img.file_size)]
        if img.is_animated:
            parts.append(f"{len(img.frames)} フレーム")
        elif img.animation_truncated:
            parts.append("アニメーション (大きすぎるため先頭フレームのみ)")
        self._info_label.setText("    ".join(parts))

    # ----- view state -------------------------------------------------
    def _update_title(self) -> None:
        path = self.folder.current
        if path is None:
            self.setWindowTitle(APP_NAME)
            self._pos_label.setText("")
            return
        pos = f"{self.folder.index + 1} / {len(self.folder)}"
        self.setWindowTitle(f"{os.path.basename(path)} ({pos}) - {APP_NAME}")
        self._pos_label.setText(pos)

    def _update_zoom_label(self, zoom: float) -> None:
        self._zoom_label.setText(f"{zoom * 100:.0f}%" if zoom > 0 else "")

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.menuBar().show()
            self.statusBar().show()
            self.view.set_fullscreen_style(False)
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self._was_maximized = self.isMaximized()
            self._normal_geometry = self.saveGeometry()
            self.menuBar().hide()
            self.statusBar().hide()
            self.view.set_fullscreen_style(True)
            self.showFullScreen()
        self._fullscreen_act.setChecked(self.isFullScreen())

    def toggle_slideshow(self) -> None:
        if self._slideshow.isActive():
            self._slideshow.stop()
            if self.isFullScreen():
                self.toggle_fullscreen()
        else:
            if len(self.folder) == 0:
                self._slideshow_act.setChecked(False)
                return
            if not self.isFullScreen():
                self.toggle_fullscreen()
            self._slideshow.start()
        self._slideshow_act.setChecked(self._slideshow.isActive())

    def _escape(self) -> None:
        if self._slideshow.isActive():
            self.toggle_slideshow()
        elif self.isFullScreen():
            self.toggle_fullscreen()

    def _toggle_pause(self) -> None:
        self._pause_act.setChecked(self.view.toggle_pause())

    # ----- drag & drop ------------------------------------------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.open_path(url.toLocalFile())
                break

    # ----- window geometry persistence --------------------------------
    def _restore_geometry(self) -> None:
        data = settings().value(GEOMETRY_KEY)
        # restoreGeometry() also restores the maximized state and moves the
        # window back onto a visible screen if that monitor is gone.
        if isinstance(data, QByteArray) and not data.isEmpty():
            self.restoreGeometry(data)

    def _save_geometry(self) -> None:
        if self.isFullScreen() and self._normal_geometry is not None:
            data = self._normal_geometry
        else:
            data = self.saveGeometry()
        settings().setValue(GEOMETRY_KEY, data)

    # ----- display mode -----------------------------------------------
    def _set_mode(self, mode: str) -> None:
        self.view.set_mode(mode)
        self._mode_actions[self.view.mode].setChecked(True)

    def _restore_view_mode(self) -> None:
        mode = settings().value(VIEW_MODE_KEY, MODE_SHRINK)
        self._set_mode(mode if mode in MODES else MODE_SHRINK)

    def closeEvent(self, event) -> None:
        self._save_geometry()
        settings().setValue(VIEW_MODE_KEY, self.view.mode)
        self.cache.shutdown()
        super().closeEvent(event)

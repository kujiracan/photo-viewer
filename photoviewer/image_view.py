"""QGraphicsView that displays an image with zoom, pan and animation playback."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from .loader import LoadedImage

ZOOM_STEP = 1.25
MIN_ZOOM = 0.01  # in physical pixels per image pixel
MAX_ZOOM = 64.0
HQ_DELAY_MS = 60
WHEEL_NOTCH = 120  # angleDelta of one standard wheel notch

# Display modes, kept across images and saved in the settings file.
MODE_SHRINK = "shrink"  # fit only images larger than the window (default)
MODE_FIT = "fit"  # fit to window, enlarging small images too
MODE_ACTUAL = "actual"  # 100 % (1 image pixel = 1 physical pixel)
MODES = (MODE_SHRINK, MODE_FIT, MODE_ACTUAL)

BG_NORMAL = QColor(32, 32, 32)
BG_FULLSCREEN = QColor(0, 0, 0)


class ImageView(QGraphicsView):
    zoomChanged = Signal(float)  # zoom in physical pixels (1.0 == 100%)
    navigate = Signal(int)  # -1 / +1 from the mouse wheel
    doubleClicked = Signal()
    fileDropped = Signal(str)  # local path dropped onto the view

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._item = QGraphicsPixmapItem()
        self._item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self._item)
        self._message = QGraphicsSimpleTextItem()
        self._message.setBrush(QBrush(QColor(200, 200, 200)))
        self._scene.addItem(self._message)

        self.setFrameShape(QFrame.Shape.NoFrame)
        # Like Windows Photo Viewer: no scroll bars, pan by dragging.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.set_fullscreen_style(False)

        self._image: LoadedImage | None = None
        self._pixmaps: list[QPixmap] = []
        self._frame = 0
        self._mode = MODE_SHRINK
        # True while the view follows the mode; False after a manual zoom
        # (the mode is applied again on the next image or mode selection).
        self._follow_mode = True
        self._paused = False
        self._wheel_accum = 0

        self._anim_timer = QTimer(self)
        self._anim_timer.setSingleShot(True)
        self._anim_timer.timeout.connect(self._next_frame)

        # Re-render a high-quality downscaled pixmap after zooming settles.
        self._hq_timer = QTimer(self)
        self._hq_timer.setSingleShot(True)
        self._hq_timer.setInterval(HQ_DELAY_MS)
        self._hq_timer.timeout.connect(self._update_hq_pixmap)

    # ----- public API -------------------------------------------------
    @property
    def image(self) -> LoadedImage | None:
        return self._image

    @property
    def paused(self) -> bool:
        return self._paused

    def set_fullscreen_style(self, fullscreen: bool) -> None:
        self.setBackgroundBrush(QBrush(BG_FULLSCREEN if fullscreen else BG_NORMAL))

    def set_image(self, image: LoadedImage) -> None:
        self._anim_timer.stop()
        self._hq_timer.stop()
        self._image = image
        self._message.setText("")
        self._message.hide()
        self._pixmaps = [QPixmap.fromImage(f) for f in image.frames]
        self._frame = 0
        self._item.setScale(1.0)
        self._item.setPixmap(self._pixmaps[0])
        self._item.show()
        self._scene.setSceneRect(QRectF(0, 0, image.width, image.height))
        self._follow_mode = True
        self._apply_mode()
        if image.is_animated and not self._paused:
            self._anim_timer.start(image.durations[0])

    def show_message(self, text: str) -> None:
        self._anim_timer.stop()
        self._hq_timer.stop()
        self._image = None
        self._pixmaps = []
        self._item.hide()
        self._item.setPixmap(QPixmap())
        self._message.setText(text)
        self._message.show()
        self.resetTransform()
        rect = self._message.boundingRect()
        self._message.setPos(0, 0)
        self._scene.setSceneRect(rect)
        self.zoomChanged.emit(0.0)

    def clear(self) -> None:
        self.show_message("")

    def toggle_pause(self) -> bool:
        self._paused = not self._paused
        if self._image and self._image.is_animated:
            if self._paused:
                self._anim_timer.stop()
            else:
                self._anim_timer.start(self._image.durations[self._frame])
        return self._paused

    def zoom(self) -> float:
        """Current zoom in physical pixels per image pixel."""
        return self.transform().m11() * self.devicePixelRatioF()

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        """Select a display mode and apply it now (also re-applies the
        current mode after a manual zoom)."""
        if mode not in MODES:
            mode = MODE_SHRINK
        self._mode = mode
        self._follow_mode = True
        self._apply_mode()

    def zoom_by(self, factor: float) -> None:
        if not self._image:
            return
        self._follow_mode = False
        target = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom() * factor))
        self._apply_scale(target / self.devicePixelRatioF())

    # ----- internals --------------------------------------------------
    def _apply_mode(self) -> None:
        if not self._image:
            return
        dpr = self.devicePixelRatioF()
        if self._mode == MODE_ACTUAL:
            self._apply_scale(1.0 / dpr)
            # Show the middle of images larger than the window.
            self.centerOn(self._image.width / 2, self._image.height / 2)
            return
        vp = self.viewport().size()
        w, h = self._image.width, self._image.height
        scale = min(vp.width() / w, vp.height() / h)
        if self._mode == MODE_SHRINK:
            scale = min(scale, 1.0 / dpr)  # never enlarge beyond actual pixels
        self._apply_scale(scale)

    def _apply_scale(self, logical_scale: float) -> None:
        t = self.transform()
        current = t.m11() or 1.0
        self.scale(logical_scale / current, logical_scale / current)
        self.zoomChanged.emit(self.zoom())
        self._hq_timer.start()

    def _update_hq_pixmap(self) -> None:
        """For downscaled still images, pre-scale with a box filter.

        Bilinear filtering during painting aliases badly when shrinking big
        photos, so render a smoothly downscaled copy and counter-scale the item.
        """
        if not self._image or self._image.is_animated or not self._pixmaps:
            return
        z = self.zoom()
        src = self._pixmaps[0]
        if z >= 0.999:
            if self._item.scale() != 1.0:
                self._item.setScale(1.0)
                self._item.setPixmap(src)
            return
        w = max(1, round(src.width() * z))
        h = max(1, round(src.height() * z))
        scaled = src.scaled(
            w, h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._item.setPixmap(scaled)
        self._item.setScale(src.width() / w)

    def _next_frame(self) -> None:
        if not self._image or not self._image.is_animated or self._paused:
            return
        self._frame = (self._frame + 1) % len(self._pixmaps)
        self._item.setPixmap(self._pixmaps[self._frame])
        self._anim_timer.start(self._image.durations[self._frame])

    # ----- events -----------------------------------------------------
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Fit modes track the window size; actual size keeps its scale.
        if self._follow_mode and self._mode != MODE_ACTUAL:
            self._apply_mode()

    def wheelEvent(self, event) -> None:
        angle = event.angleDelta()
        event.accept()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if angle.y():
                self.zoom_by(ZOOM_STEP if angle.y() > 0 else 1 / ZOOM_STEP)
            return

        # Vertical wheel and horizontal tilt both navigate. Qt reports
        # positive values for "up" / "tilt left" -> previous image.
        # Deltas are accumulated so high-resolution wheels and touchpads
        # (many small deltas) step one image per notch, not per event.
        horizontal = abs(angle.x()) > abs(angle.y())
        delta = angle.x() if horizontal else angle.y()
        if delta == 0:
            return
        if (delta > 0) != (self._wheel_accum > 0):
            self._wheel_accum = 0  # direction changed: start over
        self._wheel_accum += delta
        while abs(self._wheel_accum) >= WHEEL_NOTCH:
            step = -1 if self._wheel_accum > 0 else 1
            self._wheel_accum += step * WHEEL_NOTCH
            self.navigate.emit(step)

    def mousePressEvent(self, event) -> None:
        # Mouse side buttons (XButton1 / XButton2).
        if event.button() == Qt.MouseButton.BackButton:
            self.navigate.emit(-1)
            event.accept()
            return
        if event.button() == Qt.MouseButton.ForwardButton:
            self.navigate.emit(1)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    # QGraphicsView normally forwards drag & drop to the scene, which has no
    # items accepting drops, so files dropped on the image area were rejected.
    # Handle local file drops here instead.
    @staticmethod
    def _local_path(event) -> str | None:
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    return url.toLocalFile()
        return None

    def dragEnterEvent(self, event) -> None:
        if self._local_path(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._local_path(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        path = self._local_path(event)
        if path:
            event.acceptProposedAction()
            self.fileDropped.emit(path)
        else:
            event.ignore()

    def keyPressEvent(self, event) -> None:
        # Let the main window handle navigation keys instead of scrolling.
        event.ignore()

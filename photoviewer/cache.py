"""Background decoding with a small LRU cache for prefetching neighbors."""

from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from .loader import LoadedImage, load_image

MAX_ENTRIES = 5
MAX_BYTES = 1024 * 1024 * 1024


class ImageCache(QObject):
    # Emitted in the GUI thread (queued) when a decode finishes.
    loaded = Signal(object)  # LoadedImage
    _finished = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._cache: OrderedDict[str, LoadedImage] = OrderedDict()
        self._pending: set[str] = set()
        self._pinned: str | None = None
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="decode")
        # Emitting from a worker thread to this GUI-thread object -> queued connection.
        self._finished.connect(self._on_finished)

    def get(self, path: str) -> LoadedImage | None:
        item = self._cache.get(path)
        if item is not None:
            self._cache.move_to_end(path)
        return item

    def pin(self, path: str | None) -> None:
        """Mark the currently displayed image so it is never evicted."""
        self._pinned = path

    def request(self, path: str) -> None:
        if path in self._cache or path in self._pending:
            return
        self._pending.add(path)
        self._pool.submit(self._work, path)

    def invalidate(self, path: str) -> None:
        self._cache.pop(path, None)

    def clear(self) -> None:
        self._cache.clear()

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _work(self, path: str) -> None:
        result = load_image(path)
        self._finished.emit(result)

    def _on_finished(self, result: LoadedImage) -> None:
        self._pending.discard(result.path)
        self._cache[result.path] = result
        self._cache.move_to_end(result.path)
        self._evict()
        self.loaded.emit(result)

    def _evict(self) -> None:
        def total() -> int:
            return sum(v.byte_size for v in self._cache.values())

        while len(self._cache) > MAX_ENTRIES or (
            len(self._cache) > 1 and total() > MAX_BYTES
        ):
            for key in self._cache:
                if key != self._pinned:
                    del self._cache[key]
                    break
            else:
                break

"""Lists the images of a folder in Explorer order and tracks the current one."""

from __future__ import annotations

import functools
import os
import re
import sys

from .formats import is_supported


def _sort_key_factory():
    if sys.platform == "win32":
        try:
            import ctypes

            cmp = ctypes.windll.shlwapi.StrCmpLogicalW
            cmp.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
            cmp.restype = ctypes.c_int
            # Same ordering as Windows Explorer ("img2" < "img10").
            return functools.cmp_to_key(
                lambda a, b: cmp(os.path.basename(a), os.path.basename(b))
            )
        except (AttributeError, OSError):
            pass

    def natural(path: str):
        name = os.path.basename(path).lower()
        return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]

    return natural


_SORT_KEY = _sort_key_factory()


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class FolderList:
    def __init__(self) -> None:
        self.files: list[str] = []
        self.index: int = -1

    @property
    def current(self) -> str | None:
        if 0 <= self.index < len(self.files):
            return self.files[self.index]
        return None

    def __len__(self) -> int:
        return len(self.files)

    def open(self, path: str) -> bool:
        """Open a file (and its siblings) or a folder. Returns False if nothing to show."""
        path = os.path.abspath(path)
        if os.path.isdir(path):
            self.files = self._scan(path)
            self.index = 0 if self.files else -1
            return bool(self.files)

        folder = os.path.dirname(path)
        self.files = self._scan(folder)
        for i, f in enumerate(self.files):
            if _same(f, path):
                self.index = i
                break
        else:
            # Unknown extension: still try to open it explicitly.
            self.files.append(path)
            self.files.sort(key=_SORT_KEY)
            self.index = self.files.index(path)
        return True

    @staticmethod
    def _scan(folder: str) -> list[str]:
        try:
            with os.scandir(folder) as it:
                files = [
                    e.path for e in it
                    if e.is_file() and is_supported(e.name)
                ]
        except OSError:
            return []
        files.sort(key=_SORT_KEY)
        return files

    def move(self, step: int, wrap: bool = True) -> bool:
        if not self.files:
            return False
        new = self.index + step
        if wrap:
            new %= len(self.files)
        else:
            new = max(0, min(len(self.files) - 1, new))
        changed = new != self.index
        self.index = new
        return changed

    def go_to(self, index: int) -> bool:
        if not self.files:
            return False
        index = max(0, min(len(self.files) - 1, index))
        changed = index != self.index
        self.index = index
        return changed

    def neighbors(self, radius: int = 1) -> list[str]:
        if len(self.files) <= 1:
            return []
        out = []
        for d in range(1, radius + 1):
            for step in (d, -d):
                p = self.files[(self.index + step) % len(self.files)]
                if p not in out and p != self.current:
                    out.append(p)
        return out

    def remove_current(self) -> None:
        if self.current is None:
            return
        del self.files[self.index]
        if self.index >= len(self.files):
            self.index = len(self.files) - 1

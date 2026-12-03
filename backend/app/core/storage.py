"""File storage for uploads (ARCHITECTURE.md §9). Used for the school logo (P2-01) and student
photos and documents (P3-03).

Files are written under UPLOAD_DIR with random names in dated folders; the original name is
kept only in the database. Paths handed back are relative to the storage root, and every path
is checked to stay inside it, so a stored name can never point elsewhere.
"""

import re
import secrets
from pathlib import Path
from typing import Protocol

from app.core import clock

_SUFFIX = re.compile(r"(\.[a-z0-9]{1,8})?")


class Storage(Protocol):
    def save(self, data: bytes, *, suffix: str) -> str: ...
    def open(self, path: str) -> bytes: ...
    def delete(self, path: str) -> None: ...


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _resolve(self, path: str) -> Path:
        full = (self.root / path).resolve()
        if not full.is_relative_to(self.root):
            raise ValueError("path escapes the storage root")
        return full

    def save(self, data: bytes, *, suffix: str) -> str:
        """Write `data` under a new random name; returns the relative path."""
        if not _SUFFIX.fullmatch(suffix):
            raise ValueError(f"bad file suffix: {suffix!r}")
        today = clock.now_utc()
        relative = f"{today:%Y}/{today:%m}/{secrets.token_hex(16)}{suffix}"
        full = self._resolve(relative)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(data)
        return relative

    def open(self, path: str) -> bytes:
        """The file's bytes. Raises FileNotFoundError when it is missing."""
        return self._resolve(path).read_bytes()

    def delete(self, path: str) -> None:
        """Remove the file if it exists."""
        self._resolve(path).unlink(missing_ok=True)

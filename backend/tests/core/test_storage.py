import re
from pathlib import Path

import pytest

from app.core.files import detect_type
from app.core.storage import LocalStorage

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 8
PDF = b"%PDF-1.7\n"


def test_save_open_delete(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)

    path = storage.save(b"hello", suffix=".png")

    assert re.fullmatch(r"\d{4}/\d{2}/[0-9a-f]{32}\.png", path)
    assert storage.open(path) == b"hello"
    storage.delete(path)
    with pytest.raises(FileNotFoundError):
        storage.open(path)
    storage.delete(path)  # deleting again is fine


def test_names_are_random(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)

    assert storage.save(b"a", suffix=".png") != storage.save(b"a", suffix=".png")


@pytest.mark.parametrize("path", ["../outside.png", "2026/../../outside.png", "/etc/passwd"])
def test_paths_cannot_leave_the_storage_root(tmp_path: Path, path: str) -> None:
    storage = LocalStorage(tmp_path / "root")

    with pytest.raises(ValueError):
        storage.open(path)


@pytest.mark.parametrize("suffix", ["png", ".PNG", "./x", "/a", ".toolongsuffix"])
def test_suffix_must_be_a_plain_extension(tmp_path: Path, suffix: str) -> None:
    with pytest.raises(ValueError):
        LocalStorage(tmp_path).save(b"x", suffix=suffix)


@pytest.mark.parametrize(
    ("data", "mime"),
    [
        (PNG, "image/png"),
        (JPEG, "image/jpeg"),
        (WEBP, "image/webp"),
        (PDF, "application/pdf"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", None),
        (b"GIF89a", None),
        (b"", None),
    ],
)
def test_detect_type_by_content(data: bytes, mime: str | None) -> None:
    assert detect_type(data) == mime

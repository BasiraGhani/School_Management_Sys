"""Recognising uploaded files by their content, not their name (ARCHITECTURE.md §9)."""

IMAGE_MAX_BYTES = 2 * 1024 * 1024
DOCUMENT_MAX_BYTES = 5 * 1024 * 1024

IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
# Scanned documents: PDF, JPEG or PNG (ARCHITECTURE.md §9).
DOCUMENT_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png"})

SUFFIXES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def detect_type(data: bytes) -> str | None:
    """The MIME type from the file's first bytes, or None if it is not a supported kind."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None

"""Re-encoding uploaded photos (ARCHITECTURE.md §9). Library: Pillow.

A photo is decoded, turned upright from its EXIF orientation, shrunk to fit a square box and
written again as JPEG. Re-encoding drops whatever else the file carried (EXIF with GPS
position, embedded data) and proves the content really is an image.
"""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import ValidationFailed
from app.core.files import IMAGE_MAX_BYTES, IMAGE_TYPES, detect_type

# A 2 MB file can still claim enormous dimensions; refuse before decoding.
MAX_PIXELS = 40_000_000


class NotAnImage(ValueError):
    """The bytes could not be decoded as a supported image."""


def reencode_photo(data: bytes, *, max_side: int = 600, quality: int = 85) -> bytes:
    """JPEG bytes of the image in `data`, at most `max_side` pixels on its longer side."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise NotAnImage("image too large to decode")
            image.load()
            upright = ImageOps.exif_transpose(image)
            if upright.mode in ("RGBA", "LA", "P"):
                rgba = upright.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                upright = flat
            elif upright.mode != "RGB":
                upright = upright.convert("RGB")
            upright.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            upright.save(out, format="JPEG", quality=quality, optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise NotAnImage(str(exc)) from exc


PHOTO_MAX_SIDE = 600


def prepare_photo(data: bytes) -> bytes:
    """An uploaded photo checked and re-encoded for storage (student and staff photos):
    JPEG, PNG or WebP up to 2 MB by content, re-encoded as JPEG of at most 600 px. Raises
    422 on `file` (`required`, `file_too_large`, `unsupported_file_type`)."""
    if not data:
        raise ValidationFailed([{"field": "file", "code": "required"}])
    if len(data) > IMAGE_MAX_BYTES:
        raise ValidationFailed([{"field": "file", "code": "file_too_large"}])
    if detect_type(data) not in IMAGE_TYPES:
        raise ValidationFailed([{"field": "file", "code": "unsupported_file_type"}])
    try:
        return reencode_photo(data, max_side=PHOTO_MAX_SIDE)
    except NotAnImage:
        raise ValidationFailed([{"field": "file", "code": "unsupported_file_type"}]) from None

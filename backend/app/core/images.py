"""Re-encoding uploaded photos (ARCHITECTURE.md §9). Library: Pillow.

A photo is decoded, turned upright from its EXIF orientation, shrunk to fit a square box and
written again as JPEG. Re-encoding drops whatever else the file carried (EXIF with GPS
position, embedded data) and proves the content really is an image.
"""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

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

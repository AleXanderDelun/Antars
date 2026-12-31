from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps

from core.media import SIZES, photo_path


def process(raw, item_id, key):
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > 24000000 or getattr(source, "is_animated", False):
                raise ValueError
            image = ImageOps.exif_transpose(source).convert("RGBA")
            image.info.clear()
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(422, "Нужна фотография JPEG, PNG или WebP до 24 Мп") from None

    original = photo_path(item_id, key, "original")
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(raw)
    for size, limit in SIZES.items():
        dest = photo_path(item_id, key, size)
        dest.parent.mkdir(parents=True, exist_ok=True)
        view = ImageOps.contain(image, (limit, limit)) if max(image.size) > limit else image
        view.save(dest, format="WEBP", quality=86)

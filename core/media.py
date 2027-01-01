import logging
from pathlib import Path
from uuid import UUID

from core.config import settings

SIZES = {"thumbnail": 300, "medium": 800, "large": 1600}


def photo_path(item_id: int, key: UUID, size: str) -> Path:
    if size not in (*SIZES, "original"):
        raise ValueError("Invalid size")
    filename = key.hex if size == "original" else key.hex + ".webp"
    return settings.media_root / "products" / str(item_id) / size / filename


def remove_files(paths):
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logging.exception("Cannot remove media file %s", path)


def category_path(category: str, key: UUID) -> Path:
    return settings.media_root / "categories" / category / (key.hex + ".webp")

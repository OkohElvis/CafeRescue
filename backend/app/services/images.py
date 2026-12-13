"""Shared validation for uploads and stored images sent for classification."""
import warnings
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


def validate_image(content: bytes, declared_type: str | None) -> tuple[str, str]:
    if not content:
        raise HTTPException(status_code=400, detail="The photo is empty. Choose another file.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Choose a photo smaller than 10 MB.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                if image.format not in IMAGE_FORMATS:
                    raise HTTPException(
                        status_code=415, detail="Choose a JPEG, PNG or WebP photo."
                    )
                content_type, extension = IMAGE_FORMATS[image.format]
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise HTTPException(
                        status_code=413, detail="Choose a photo with at most 50 megapixels."
                    )
                if getattr(image, "n_frames", 1) != 1:
                    raise HTTPException(
                        status_code=415, detail="Choose a still photo instead of an animation."
                    )
                image.verify()
            # verify() checks the structure; loading also catches truncated image data.
            with Image.open(BytesIO(content)) as image:
                image.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HTTPException(
            status_code=413, detail="Choose a photo with at most 50 megapixels."
        ) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(
            status_code=400, detail="This file is not a readable photo. Choose another file."
        ) from exc

    if declared_type not in (None, "", "application/octet-stream", content_type):
        raise HTTPException(
            status_code=415, detail="The file type does not match the photo. Export it again."
        )

    return content_type, extension

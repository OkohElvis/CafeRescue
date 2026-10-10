import logging
import warnings
from contextlib import suppress
from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import BACKEND_DIR, get_db
from app.models import Photo
from app.schemas import PhotoResponse, PhotoUploadResponse

router = APIRouter(prefix="/photos", tags=["photos"])
logger = logging.getLogger(__name__)
UPLOAD_DIR = BACKEND_DIR / "uploads"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


@router.post("", response_model=PhotoUploadResponse, status_code=201)
def upload_photo(
    file: UploadFile,
    db: Annotated[Session, Depends(get_db)],
) -> PhotoUploadResponse:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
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

    if file.content_type not in (None, "", "application/octet-stream", content_type):
        raise HTTPException(
            status_code=415, detail="The file type does not match the photo. Export it again."
        )

    photo_id = str(uuid4())
    storage_name = f"{photo_id}{extension}"
    # Use the supplied name for display only; never use it as a storage path.
    filename = Path((file.filename or "photo").replace("\\", "/")).name[:255] or "photo"
    photo = Photo(
        id=photo_id,
        filename=filename,
        storage_name=storage_name,
        content_type=content_type,
        size_bytes=len(content),
    )
    destination = UPLOAD_DIR / storage_name
    created_file = False
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as output:
            created_file = True
            output.write(content)
        db.add(photo)
        db.commit()
    except (OSError, SQLAlchemyError) as exc:
        db.rollback()
        if created_file:
            with suppress(OSError):
                destination.unlink(missing_ok=True)
        logger.exception("Could not save uploaded photo")
        raise HTTPException(
            status_code=500, detail="Could not save your photo. Please try again."
        ) from exc

    return PhotoUploadResponse(photo=PhotoResponse.model_validate(photo))


@router.get("/{photo_id}/image", response_class=FileResponse)
def get_photo_image(
    photo_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    photo = db.get(Photo, str(photo_id))
    if photo is None or not (UPLOAD_DIR / photo.storage_name).is_file():
        raise HTTPException(status_code=404, detail="Photo not found.")
    return FileResponse(
        UPLOAD_DIR / photo.storage_name,
        media_type=photo.content_type,
        filename=photo.filename,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )

import logging
from contextlib import suppress
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import BACKEND_DIR, get_db
from app.models import Photo
from app.schemas import PhotoResponse, PhotoUploadResponse
from app.services.images import MAX_UPLOAD_BYTES, validate_image
from app.services.access import require_staff

router = APIRouter(prefix="/photos", tags=["photos"])
logger = logging.getLogger(__name__)
UPLOAD_DIR = BACKEND_DIR / "uploads"

@router.post("", response_model=PhotoUploadResponse, status_code=201, dependencies=[Depends(require_staff)])
def upload_photo(
    file: UploadFile,
    db: Annotated[Session, Depends(get_db)],
) -> PhotoUploadResponse:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    content_type, extension = validate_image(content, file.content_type)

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

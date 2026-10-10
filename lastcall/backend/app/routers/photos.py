import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import BACKEND_DIR, get_db
from app.models import Photo
from app.schemas import PhotoResponse, PhotoUploadResponse
from app.services.images import MAX_UPLOAD_BYTES
from app.services.access import require_staff
from app.services.photo_storage import save_photo

router = APIRouter(prefix="/photos", tags=["photos"])
logger = logging.getLogger(__name__)
UPLOAD_DIR = BACKEND_DIR / "uploads"

@router.post("", response_model=PhotoUploadResponse, status_code=201, dependencies=[Depends(require_staff)])
def upload_photo(
    file: UploadFile,
    db: Annotated[Session, Depends(get_db)],
) -> PhotoUploadResponse:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        photo = save_photo(db, UPLOAD_DIR, content, file.filename, file.content_type)
    except (OSError, SQLAlchemyError) as exc:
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

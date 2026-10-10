from pathlib import Path
from time import time
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Photo, PhotoClassification
from app.routers import photos
from app.schemas import ClassificationResult
from app.services import classification
from app.services.images import MAX_UPLOAD_BYTES
from app.services.access import require_staff

router = APIRouter(prefix="/photos", tags=["classification"])
# Recover an interrupted server process without immediately repeating paid calls.
CLAIM_SECONDS = 300


@router.post("/{photo_id}/classify", response_model=ClassificationResult, dependencies=[Depends(require_staff)])
def classify_photo(photo_id: UUID, db: Annotated[Session, Depends(get_db)]) -> ClassificationResult:
    photo_id = str(photo_id)
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(404, "Photo not found. Upload a food photo first.")
    existing = db.get(PhotoClassification, photo_id)
    if existing and existing.result_json is not None:
        return ClassificationResult.model_validate_json(existing.result_json)
    api_key, model = classification.settings()
    image_path: Path = photos.UPLOAD_DIR / photo.storage_name
    content_type = photo.content_type
    token = str(uuid4())
    now = time()
    try:
        if existing:
            claimed = db.execute(update(PhotoClassification).where(
                PhotoClassification.photo_id == photo_id,
                PhotoClassification.result_json.is_(None),
                PhotoClassification.started_at < now - CLAIM_SECONDS,
            ).values(started_at=now, token=token, model=model))
            if not claimed.rowcount:
                db.rollback()
                raise HTTPException(409, "This photo is already being classified. Wait a moment and retry, or add food manually.")
        else:
            db.add(PhotoClassification(photo_id=photo_id, token=token, started_at=now, model=model))
        db.commit()  # Release SQLite's write lock before the network request.
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This photo is already being classified. Wait a moment and retry.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(500, "Could not start classification. You can add food manually.") from exc

    try:
        try:
            with image_path.open("rb") as file:
                content = file.read(MAX_UPLOAD_BYTES + 1)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Stored photo not found. Upload the photo again.") from exc
        except OSError as exc:
            raise HTTPException(500, "Could not read the stored photo. You can add food manually.") from exc
        result = classification.classify_image(content, content_type, api_key=api_key, model=model)
        saved = db.execute(update(PhotoClassification).where(
            PhotoClassification.photo_id == photo_id, PhotoClassification.token == token,
        ).values(result_json=result.model_dump_json()))
        if not saved.rowcount:
            raise HTTPException(409, "Classification was restarted. Retry to retrieve its result.")
        db.commit()
        return result
    except (HTTPException, SQLAlchemyError) as exc:
        db.rollback()
        try:
            db.execute(delete(PhotoClassification).where(
                PhotoClassification.photo_id == photo_id,
                PhotoClassification.token == token,
                PhotoClassification.result_json.is_(None),
            ))
            db.commit()
        except SQLAlchemyError:
            db.rollback()  # An abandoned claim expires after CLAIM_SECONDS.
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(500, "Could not save the AI suggestions. You can add food manually.") from exc

import hashlib
import logging
import os
import secrets
from datetime import timezone
from time import time
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Photo, PhotoClassification, PhotoPublication, PiUpload
from app.routers import photos
from app.routers.classification import CLAIM_SECONDS
from app.schemas import (
    ClassificationResult, PhotoResponse, PiDismissResponse, PiInboxPhoto,
    PiInboxResponse, PiUploadResponse,
)
from app.services.access import require_staff
from app.services.images import MAX_UPLOAD_BYTES
from app.services.photo_storage import save_photo

router = APIRouter(prefix="/pi/photos", tags=["Raspberry Pi"])
logger = logging.getLogger(__name__)
device_bearer = HTTPBearer(auto_error=False, scheme_name="Pi upload token")


def device_token() -> str:
    return os.getenv("PI_UPLOAD_TOKEN", "").strip()


def require_device(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(device_bearer)]):
    expected = device_token()
    if len(expected) < 24:
        raise HTTPException(503, "Pi uploads are not configured. Set PI_UPLOAD_TOKEN on the backend (at least 24 characters).")
    if not credentials or not secrets.compare_digest(credentials.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Invalid Pi upload token.", headers={"WWW-Authenticate": "Bearer"})


def replay_upload(db: Session, receipt: PiUpload, content_hash: str, response: Response) -> PiUploadResponse:
    if receipt.content_hash != content_hash:
        raise HTTPException(409, "This upload_id was already used for a different image. Use a new UUID for a new capture.")
    photo = db.get(Photo, receipt.photo_id)
    if photo is None or not (photos.UPLOAD_DIR / photo.storage_name).is_file():
        raise HTTPException(409, "The original upload is missing. Upload again with a new upload_id.")
    response.status_code = 200
    return PiUploadResponse(photo=PhotoResponse.model_validate(photo), duplicate=True)


@router.post("", response_model=PiUploadResponse, status_code=201, dependencies=[Depends(require_device)])
def receive_photo(file: UploadFile, upload_id: Annotated[UUID, Form()],
                  response: Response, db: Annotated[Session, Depends(get_db)]) -> PiUploadResponse:
    """Receive one capture. Reuse upload_id when retrying the same image."""
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    content_hash = hashlib.sha256(content).hexdigest()
    upload_id = str(upload_id)
    existing = db.scalar(select(PiUpload).where(PiUpload.upload_id == upload_id))
    if existing:
        return replay_upload(db, existing, content_hash, response)
    photo_id = str(uuid4())
    receipt = PiUpload(photo_id=photo_id, upload_id=upload_id, content_hash=content_hash)
    try:
        photo = save_photo(db, photos.UPLOAD_DIR, content, file.filename, file.content_type, receipt=receipt)
    except IntegrityError:
        # A simultaneous retry won the unique upload_id. save_photo rolled back
        # this transaction and removed only this request's newly written file.
        existing = db.scalar(select(PiUpload).where(PiUpload.upload_id == upload_id))
        if existing:
            return replay_upload(db, existing, content_hash, response)
        raise HTTPException(500, "Could not save the Pi photo. Retry with the same upload_id.")
    except (SQLAlchemyError, OSError) as exc:
        logger.exception("Could not save Pi upload")
        raise HTTPException(500, "Could not save the Pi photo. Retry with the same upload_id.") from exc
    return PiUploadResponse(photo=PhotoResponse.model_validate(photo), duplicate=False)


@router.get("", response_model=PiInboxResponse, dependencies=[Depends(require_staff)])
def get_inbox(db: Annotated[Session, Depends(get_db)]) -> PiInboxResponse:
    # Show the oldest outstanding images first. Publishing or dismissing an
    # image removes it from the inbox without deleting its stored photo.
    pending = select(Photo, PhotoClassification).join(PiUpload, PiUpload.photo_id == Photo.id).outerjoin(
        PhotoClassification, PhotoClassification.photo_id == Photo.id,
    ).outerjoin(PhotoPublication, PhotoPublication.photo_id == Photo.id).where(
        PiUpload.dismissed.is_(False), PhotoPublication.photo_id.is_(None),
    )
    total = db.scalar(select(func.count()).select_from(pending.subquery())) or 0
    inbox = []
    for photo, classification in db.execute(pending.order_by(Photo.created_at, Photo.id).limit(100)):
        status = "queued"
        count = None
        if classification and classification.result_json is not None:
            count = len(ClassificationResult.model_validate_json(classification.result_json).items)
            status = "ready" if count else "no_food"
        elif classification and classification.started_at >= time() - CLAIM_SECONDS:
            status = "processing"
        inbox.append(PiInboxPhoto(
            photo=PhotoResponse.model_validate(photo),
            received_at=photo.created_at.replace(tzinfo=timezone.utc),
            status=status, detected_products=count,
        ))
    return PiInboxResponse(photos=inbox, total=total, device_configured=len(device_token()) >= 24)


@router.post("/{photo_id}/dismiss", response_model=PiDismissResponse, dependencies=[Depends(require_staff)])
def dismiss_photo(photo_id: UUID, db: Annotated[Session, Depends(get_db)]) -> PiDismissResponse:
    receipt = db.get(PiUpload, str(photo_id))
    if receipt is None:
        raise HTTPException(404, "Pi photo not found.")
    receipt.dismissed = True
    db.commit()
    return PiDismissResponse(photo_id=str(photo_id))

from datetime import datetime, timezone
from time import time
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, or_, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Photo, PhotoClassification, PhotoPriceResearch
from app.pricing_schemas import PriceSuggestions
from app.schemas import ClassificationResult
from app.services import pricing
from app.services.access import require_staff

router = APIRouter(prefix="/photos", tags=["Dublin price research"])
CACHE_SECONDS = 24 * 60 * 60
CLAIM_SECONDS = 300


@router.post("/{photo_id}/prices", response_model=PriceSuggestions, dependencies=[Depends(require_staff)])
def photo_prices(photo_id: UUID, db: Annotated[Session, Depends(get_db)]) -> PriceSuggestions:
    photo_id = str(photo_id)
    if db.get(Photo, photo_id) is None:
        raise HTTPException(404, "Photo not found.")
    classified = db.get(PhotoClassification, photo_id)
    if classified is None or classified.result_json is None:
        raise HTTPException(409, "Classify this photo before researching its prices.")
    inventory = ClassificationResult.model_validate_json(classified.result_json)
    if not inventory.items:
        return PriceSuggestions(photo_id=photo_id, researched_at=datetime.now(timezone.utc), items=[])
    now = time()
    existing = db.get(PhotoPriceResearch, photo_id)
    if existing and existing.result_json is not None and existing.started_at > now - CACHE_SECONDS:
        return PriceSuggestions.model_validate_json(existing.result_json)
    key, model = pricing.settings()
    token = str(uuid4())
    try:
        if existing:
            claimed = db.execute(update(PhotoPriceResearch).where(
                PhotoPriceResearch.photo_id == photo_id,
                or_(
                    (PhotoPriceResearch.result_json.is_(None)) & (PhotoPriceResearch.started_at < now - CLAIM_SECONDS),
                    (PhotoPriceResearch.result_json.is_not(None)) & (PhotoPriceResearch.started_at <= now - CACHE_SECONDS),
                ),
            ).values(token=token, started_at=now, model=model, result_json=None))
            if not claimed.rowcount:
                db.rollback()
                raise HTTPException(409, "Prices are already being researched. Wait a moment and retry, or enter them manually.")
        else:
            db.add(PhotoPriceResearch(photo_id=photo_id, token=token, started_at=now, model=model))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Prices are already being researched. Wait a moment and retry.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(500, "Could not start price research. Enter prices manually.") from exc
    try:
        result = pricing.research_prices(inventory, photo_id, api_key=key, model=model)
        saved = db.execute(update(PhotoPriceResearch).where(
            PhotoPriceResearch.photo_id == photo_id, PhotoPriceResearch.token == token,
        ).values(result_json=result.model_dump_json()))
        if not saved.rowcount:
            raise HTTPException(409, "Price research was restarted. Retry to retrieve the result.")
        db.commit()
        return result
    except (HTTPException, SQLAlchemyError) as exc:
        db.rollback()
        try:
            db.execute(delete(PhotoPriceResearch).where(
                PhotoPriceResearch.photo_id == photo_id, PhotoPriceResearch.token == token,
                PhotoPriceResearch.result_json.is_(None),
            ))
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(500, "Could not save price suggestions. Enter prices manually.") from exc

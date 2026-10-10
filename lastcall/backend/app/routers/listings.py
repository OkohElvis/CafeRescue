from typing import Annotated
from uuid import UUID
from hashlib import sha256
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import CAFE_ID
from app.services.access import require_staff
from app.models import Listing, Photo, PhotoPublication
from app.schemas import (
    ListingResponse, ListingsResponse, PublishListingsRequest,
    SingleListingResponse, UpdateStockRequest,
)

router = APIRouter(prefix="/listings", tags=["listings"])


@router.get("", response_model=ListingsResponse)
def get_listings(db: Annotated[Session, Depends(get_db)]) -> ListingsResponse:
    listings = db.scalars(
        select(Listing).where(Listing.cafe_id == CAFE_ID).order_by(Listing.created_at.desc(), Listing.id)
    ).all()
    return ListingsResponse(
        listings=[ListingResponse.model_validate(listing) for listing in listings],
        total=len(listings),
    )


@router.post("", response_model=ListingsResponse, status_code=201, dependencies=[Depends(require_staff)])
def publish_listings(
    body: PublishListingsRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ListingsResponse:
    photo_id = str(body.photo_id)
    request_hash = sha256(json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def replay(previous: PhotoPublication) -> ListingsResponse:
        if previous.request_hash != request_hash:
            raise HTTPException(409, "This photo has already been published. Manage its offers on the dashboard, or upload a new photo for another batch.")
        return ListingsResponse.model_validate_json(previous.response_json)

    previous = db.get(PhotoPublication, photo_id)
    if previous:
        return replay(previous)
    if db.get(Photo, str(body.photo_id)) is None:
        raise HTTPException(status_code=404, detail="Photo not found. Upload a food photo first.")
    listings = [Listing(**item.model_dump(), photo_id=photo_id) for item in body.items]
    try:
        publication = PhotoPublication(photo_id=photo_id, request_hash=request_hash, response_json="")
        db.add(publication)
        db.flush()  # Unique photo_id also protects concurrent confirmation requests.
        db.add_all(listings)
        db.flush()
        response = ListingsResponse(
            listings=[ListingResponse.model_validate(listing) for listing in listings],
            total=len(listings),
        )
        publication.response_json = response.model_dump_json()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        previous = db.get(PhotoPublication, photo_id)
        if previous:
            return replay(previous)
        raise HTTPException(500, "Could not publish your offers. Please try again.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not publish your offers. Please try again.") from exc
    return response


@router.patch("/{listing_id}", response_model=SingleListingResponse, dependencies=[Depends(require_staff)])
def update_stock(
    listing_id: UUID,
    body: UpdateStockRequest,
    db: Annotated[Session, Depends(get_db)],
) -> SingleListingResponse:
    try:
        result = db.execute(
            update(Listing)
            .where(Listing.id == str(listing_id), Listing.cafe_id == CAFE_ID, Listing.quantity_available == body.expected_quantity)
            .values(quantity_available=body.quantity_available)
        )
        if result.rowcount == 0:
            db.rollback()
            if db.get(Listing, str(listing_id)) is None:
                raise HTTPException(status_code=404, detail="Offer not found.")
            raise HTTPException(status_code=409, detail="Stock has changed. Refresh the dashboard and try again.")
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update stock. Please try again.") from exc
    return SingleListingResponse(listing=ListingResponse.model_validate(db.get(Listing, str(listing_id))))

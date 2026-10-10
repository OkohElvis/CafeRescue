from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Listing, Photo
from app.schemas import (
    ListingResponse, ListingsResponse, PublishListingsRequest,
    SingleListingResponse, UpdateStockRequest,
)

router = APIRouter(prefix="/listings", tags=["listings"])


@router.get("", response_model=ListingsResponse)
def get_listings(db: Annotated[Session, Depends(get_db)]) -> ListingsResponse:
    listings = db.scalars(
        select(Listing).order_by(Listing.created_at.desc(), Listing.id)
    ).all()
    return ListingsResponse(
        listings=[ListingResponse.model_validate(listing) for listing in listings],
        total=len(listings),
    )


@router.post("", response_model=ListingsResponse, status_code=201)
def publish_listings(
    body: PublishListingsRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ListingsResponse:
    if db.get(Photo, str(body.photo_id)) is None:
        raise HTTPException(status_code=404, detail="Photo not found. Upload a food photo first.")
    listings = [Listing(**item.model_dump(), photo_id=str(body.photo_id)) for item in body.items]
    try:
        db.add_all(listings)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not publish your offers. Please try again.") from exc
    return ListingsResponse(
        listings=[ListingResponse.model_validate(listing) for listing in listings],
        total=len(listings),
    )


@router.patch("/{listing_id}", response_model=SingleListingResponse)
def update_stock(
    listing_id: UUID,
    body: UpdateStockRequest,
    db: Annotated[Session, Depends(get_db)],
) -> SingleListingResponse:
    try:
        result = db.execute(
            update(Listing)
            .where(Listing.id == str(listing_id), Listing.quantity_available == body.expected_quantity)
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

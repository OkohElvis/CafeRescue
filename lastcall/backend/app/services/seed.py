from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Listing


def seed_demo_listings(db: Session) -> None:
    """Seed an empty local database without duplicating rows on restart."""
    if db.scalar(select(Listing.id).limit(1)) is not None:
        return

    db.add_all(
        [
            Listing(
                name="Demo — Butter croissant",
                description="Sample surplus pastry for the LastCall demo.",
                quantity_available=5,
                price_cents=150,
            ),
            Listing(
                name="Demo — Vegetable sandwich",
                description="Sample surplus sandwich for the LastCall demo.",
                quantity_available=3,
                price_cents=250,
            ),
            Listing(
                name="Demo — Blueberry muffin",
                description="Sample surplus muffin for the LastCall demo.",
                quantity_available=4,
                price_cents=100,
            ),
        ]
    )
    db.commit()

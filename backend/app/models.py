from datetime import datetime, timezone
from uuid import uuid4
from time import time

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (
        CheckConstraint("quantity_available >= 0", name="quantity_nonnegative"),
        CheckConstraint("price_cents >= 0", name="price_nonnegative"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(80), default="Other")
    cafe_id: Mapped[str] = mapped_column(String(80), default="campus-hub")
    quantity_available: Mapped[int] = mapped_column(Integer)
    price_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="eur")
    photo_id: Mapped[str | None] = mapped_column(ForeignKey("photos.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    storage_name: Mapped[str] = mapped_column(String(64), unique=True)
    content_type: Mapped[str] = mapped_column(String(20))
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class PiUpload(Base):
    __tablename__ = "pi_uploads"

    photo_id: Mapped[str] = mapped_column(ForeignKey("photos.id"), primary_key=True)
    upload_id: Mapped[str] = mapped_column(String(36), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)


class PhotoClassification(Base):
    __tablename__ = "photo_classifications"

    photo_id: Mapped[str] = mapped_column(ForeignKey("photos.id"), primary_key=True)
    token: Mapped[str] = mapped_column(String(36))
    started_at: Mapped[float] = mapped_column(Float, default=time)
    model: Mapped[str] = mapped_column(String(200))
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class PhotoPriceResearch(Base):
    __tablename__ = "photo_price_research"

    photo_id: Mapped[str] = mapped_column(ForeignKey("photos.id"), primary_key=True)
    token: Mapped[str] = mapped_column(String(36))
    started_at: Mapped[float] = mapped_column(Float, default=time)
    model: Mapped[str] = mapped_column(String(200))
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class PhotoPublication(Base):
    __tablename__ = "photo_publications"

    # One confirmation per photo, shared by the manual and AI review flows.
    photo_id: Mapped[str] = mapped_column(ForeignKey("photos.id"), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    response_json: Mapped[str] = mapped_column(Text)


class BrowserSession(Base):
    __tablename__ = "browser_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[float] = mapped_column(Float)
    staff_cafe_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    staff_expires_at: Mapped[float] = mapped_column(Float, default=0)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("student_id", "request_id", name="unique_checkout_request"),
        CheckConstraint("quantity > 0 AND total_price_cents >= 50", name="valid_order_amount"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    student_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    cafe_id: Mapped[str] = mapped_column(String(80), index=True)
    cafe_name: Mapped[str] = mapped_column(String(200))
    collection_location: Mapped[str] = mapped_column(String(300))
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id"))
    product_name: Mapped[str] = mapped_column(String(200))
    photo_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_cents: Mapped[int] = mapped_column(Integer)
    total_price_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="pending_payment", index=True)
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checkout_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Exact params survive retries after a timeout or process restart.
    checkout_params: Mapped[str] = mapped_column(Text)
    collection_code: Mapped[str | None] = mapped_column(String(16), unique=True, nullable=True)
    created_at: Mapped[float] = mapped_column(Float, default=time)
    paid_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    collected_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    reservation_expires_at: Mapped[float] = mapped_column(Float, index=True)


class RateLimit(Base):
    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    resets_at: Mapped[float] = mapped_column(Float)

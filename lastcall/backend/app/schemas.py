from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from app.config import cafe_name, collection_location


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["lastcall-api"] = "lastcall-api"


class ListingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    cafe_id: str = "campus-hub"
    cafe_name: str = Field(default_factory=cafe_name)
    collection_location: str = Field(default_factory=collection_location)
    name: str
    description: str
    category: str = "Other"
    quantity_available: int = Field(ge=0)
    price_cents: int = Field(ge=0)
    currency: str = "eur"
    photo_id: str | None = None
    created_at: AwareDatetime

    @field_validator("created_at", mode="before")
    @classmethod
    def ensure_utc(cls, value: object) -> object:
        # SQLite drops timezone information; stored timestamps are always UTC.
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)
        return value


class ListingsResponse(BaseModel):
    listings: list[ListingResponse]
    total: int = Field(ge=0)


class ListingInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="Other", min_length=1, max_length=80)
    quantity_available: int = Field(strict=True, ge=1, le=10000)
    price_cents: int = Field(strict=True, ge=0, le=1000000)
    currency: Literal["eur"] = "eur"


class PublishListingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    photo_id: UUID
    items: list[ListingInput] = Field(min_length=1, max_length=100)


class UpdateStockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity_available: int = Field(strict=True, ge=0, le=10000)
    # Reject stale edits rather than overwriting another staff member's update.
    expected_quantity: int = Field(strict=True, ge=0)


class SingleListingResponse(BaseModel):
    listing: ListingResponse


class PhotoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: int = Field(gt=0)


class PhotoUploadResponse(BaseModel):
    photo: PhotoResponse


class PiUploadResponse(PhotoUploadResponse):
    duplicate: bool


class PiInboxPhoto(BaseModel):
    photo: PhotoResponse
    received_at: AwareDatetime
    status: Literal["queued", "processing", "ready", "no_food"]
    detected_products: int | None


class PiInboxResponse(BaseModel):
    photos: list[PiInboxPhoto]
    total: int
    device_configured: bool


class PiDismissResponse(BaseModel):
    photo_id: str
    dismissed: Literal[True] = True


class FoodDetection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    quantity_estimate: int | None = Field(ge=1, le=10000)
    description: str = Field(min_length=1, max_length=2000)
    category: str = Field(min_length=1, max_length=80)


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    items: list[FoodDetection] = Field(max_length=100)

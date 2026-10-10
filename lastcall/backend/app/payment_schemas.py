from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StaffLoginRequest(BaseModel):
    access_code: str = Field(min_length=1, max_length=200)


class SessionResponse(BaseModel):
    staff: bool
    cafe_name: str


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    listing_id: UUID
    quantity: int = Field(strict=True, ge=1, le=10000)
    request_id: UUID


class CheckoutResponse(BaseModel):
    order_id: str
    checkout_url: str | None


class CollectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    collection_code: str = Field(min_length=1, max_length=32)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    listing_id: str
    product_name: str
    photo_id: str | None
    cafe_name: str
    collection_location: str
    quantity: int
    total_price_cents: int
    currency: Literal["eur"] = "eur"
    status: Literal["pending_payment", "ready_for_collection", "collected", "cancelled", "expired", "payment_failed"]
    collection_code: str | None
    created_at: datetime
    paid_at: datetime | None
    collected_at: datetime | None
    reservation_expires_at: datetime
    checkout_url: str | None


class OrdersResponse(BaseModel):
    orders: list[OrderResponse]
    total: int

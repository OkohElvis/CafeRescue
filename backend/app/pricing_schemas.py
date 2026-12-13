from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, field_validator


class MenuPrice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    cafe_name: str = Field(min_length=1, max_length=200)
    product_name: str = Field(min_length=1, max_length=200)
    price_cents: int = Field(ge=1, le=1000000)
    # Keep the provider JSON schema's URL a plain string: some strict-output
    # providers reject format:uri. Validate HTTP(S) URLs locally nonetheless.
    url: str = Field(min_length=1, max_length=2048)
    evidence_quote: str = Field(min_length=1, max_length=500)

    @field_validator("url")
    @classmethod
    def http_url(cls, value: str) -> str:
        return str(HttpUrl(value))


class ResearchedItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    item_index: int = Field(ge=0, le=99)
    samples: list[MenuPrice] = Field(max_length=5)


class MenuResearch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    items: list[ResearchedItem] = Field(max_length=100)


class ItemPriceSuggestion(BaseModel):
    item_index: int
    name: str
    average_price_cents: int | None
    samples: list[MenuPrice]
    note: str


class PriceSuggestions(BaseModel):
    photo_id: str
    currency: Literal["eur"] = "eur"
    location: Literal["Dublin"] = "Dublin"
    researched_at: AwareDatetime
    items: list[ItemPriceSuggestion]

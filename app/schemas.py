from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class ListingData(BaseModel):
    source: str
    external_id: str
    url: HttpUrl
    title: str = Field(min_length=1)
    description: str = ''
    property_type: Literal['casa', 'departamento', 'ph', 'terreno']
    operation: Literal['venta', 'alquiler']
    price: Decimal | None = Field(default=None, ge=0)
    currency: Literal['USD', 'ARS'] | None = None
    expenses: Decimal | None = Field(default=None, ge=0)
    expenses_currency: Literal['USD', 'ARS'] | None = None
    covered_area: Decimal | None = Field(default=None, ge=0)
    total_area: Decimal | None = Field(default=None, ge=0)
    land_area: Decimal | None = Field(default=None, ge=0)
    rooms: int | None = Field(default=None, ge=0)
    bedrooms: int | None = Field(default=None, ge=0)
    bathrooms: int | None = Field(default=None, ge=0)
    parking: int | None = Field(default=None, ge=0)
    age: int | None = Field(default=None, ge=0)
    address: str | None = None
    neighborhood: str | None = None
    locality: str | None = None
    municipality: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    photos: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    quality_warnings: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def quality(self):
        if self.covered_area is not None and self.total_area is not None and self.total_area < self.covered_area:
            warning = 'La superficie total informada es menor que la cubierta. Confirmar con la fuente.'
            if warning not in self.quality_warnings:
                self.quality_warnings.append(warning)
        if self.price is not None and self.currency is None:
            raise ValueError('Precio sin moneda')
        return self


class ListingOut(ListingData):
    model_config = ConfigDict(from_attributes=True)
    id: str
    first_seen_at: datetime
    last_seen_at: datetime
    status: str


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1000)

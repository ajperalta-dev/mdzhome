from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from .models import Listing


class Filters(BaseModel):
    operation: Literal['venta', 'alquiler'] = 'venta'
    property_type: Literal['casa', 'departamento', 'ph', 'terreno'] | None = None
    municipality: list[str] = Field(default_factory=list)
    source: Literal['rem', 'calle'] | None = None
    currency: Literal['USD', 'ARS'] | None = None
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    min_bedrooms: int | None = Field(default=None, ge=0, le=30)
    min_area: Decimal | None = Field(default=None, ge=0)
    max_area: Decimal | None = Field(default=None, ge=0)
    sort: Literal['newest', 'price_asc', 'price_desc', 'area_desc'] = 'newest'
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)

    @model_validator(mode='after')
    def ranges(self):
        if (self.min_price is not None or self.max_price is not None or self.sort.startswith('price')) and not self.currency:
            raise ValueError('Elegí moneda para filtrar u ordenar precios')
        for minimum, maximum in [(self.min_price, self.max_price), (self.min_area, self.max_area)]:
            if minimum is not None and maximum is not None and minimum > maximum:
                raise ValueError('El mínimo no puede superar al máximo')
        return self


def filtered_query(filters: Filters):
    query = select(Listing).where(Listing.status == 'activa', Listing.operation == filters.operation)
    for field in ('property_type', 'source', 'currency'):
        if getattr(filters, field):
            query = query.where(getattr(Listing, field) == getattr(filters, field))
    if filters.municipality:
        query = query.where(Listing.municipality.in_(filters.municipality))
    for name, column, op in [('min_price', Listing.price, 'ge'), ('max_price', Listing.price, 'le'),
                              ('min_bedrooms', Listing.bedrooms, 'ge'), ('min_area', Listing.covered_area, 'ge'),
                              ('max_area', Listing.covered_area, 'le')]:
        value = getattr(filters, name)
        if value is not None:
            query = query.where(column >= value if op == 'ge' else column <= value)
    order = {'newest': Listing.first_seen_at.desc(), 'price_asc': Listing.price.asc().nulls_last(),
             'price_desc': Listing.price.desc().nulls_last(), 'area_desc': Listing.covered_area.desc().nulls_last()}
    return query.order_by(order[filters.sort], Listing.id)

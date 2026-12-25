"""What the API sends back."""

from typing import Literal

from pydantic import BaseModel, Field

Availability = Literal["in_stock", "low", "sold_out"]
FilterName = Literal["category", "pattern", "colour", "size", "max_price"]


class CategoryOut(BaseModel):
    slug: str
    name: str
    blurb: str


class PatternOut(BaseModel):
    slug: str
    name: str
    story: str


class ColourOut(BaseModel):
    slug: str
    name: str
    swatch: str


class PictureOut(BaseModel):
    name: str
    alt: str
    colour: str | None


class ProductCard(BaseModel):
    """What a product needs to appear in a list."""

    slug: str
    name: str
    kind: str
    pattern: str
    lowest_price: int
    has_price_range: bool
    colours: list[ColourOut]
    picture: PictureOut
    availability: Availability


class VariantOut(BaseModel):
    sku: str
    size: str
    colour: str | None
    price: int
    availability: Availability
    # Filled in only when stock is low, so rivals cannot read our stock.
    left: int | None


class PatternChoice(BaseModel):
    slug: str
    name: str
    # Empty when this item is not made in the pattern.
    product: str | None


class ProductOut(BaseModel):
    slug: str
    name: str
    kind: str
    description: str
    details: str
    category: CategoryOut
    pattern: PatternOut
    colours: list[ColourOut]
    sizes: list[str]
    variants: list[VariantOut]
    pictures: list[PictureOut]
    patterns: list[PatternChoice]
    also_in_pattern: list[ProductCard]


class CatalogueOut(BaseModel):
    """The menu and the pattern strip, needed on every page."""

    categories: list[CategoryOut]
    patterns: list[PatternOut]


class Option(BaseModel):
    """One choice in a filter, and how many products it would show."""

    value: str
    label: str
    count: int
    chosen: bool


class Listing(BaseModel):
    products: list[ProductCard]
    # Filter name to its choices. Filters with no use here are left out.
    options: dict[FilterName, list[Option]]
    # The words really searched for, when spelling was corrected.
    corrected: str | None


class CategoryPage(BaseModel):
    category: CategoryOut
    listing: Listing


Sort = Literal["featured", "price_up", "price_down"]


class Filters(BaseModel):
    """What a shopper asked for. In one filter, any choice counts."""

    q: str = Field("", max_length=80)
    category: list[str] = []
    pattern: list[str] = []
    colour: list[str] = []
    size: list[str] = []
    # In pesewas.
    max_price: int | None = Field(None, gt=0)
    in_stock: bool = False
    sort: Sort = "featured"


class PatternPage(BaseModel):
    pattern: PatternOut
    products: list[ProductCard]
    # Names of the items that are not made in this pattern.
    not_made: list[str]

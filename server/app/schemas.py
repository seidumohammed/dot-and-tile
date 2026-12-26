"""What the API sends back."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from app.models import ReturnReason, ReturnStatus, Role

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


class Problems(BaseModel):
    """What to put right. The field "form" means the form as a whole."""

    problems: dict[str, str]


class Me(BaseModel):
    """What the top of every page shows."""

    # Empty for a guest.
    email: str | None
    # Has the shopper shown that the email is theirs?
    confirmed: bool
    # Set for people who work in the shop.
    role: Role | None
    basket_count: int
    # The addresses of saved products.
    wished: list[str]


class Key(BaseModel):
    """The secret for a cookie. It is shown once and never stored."""

    key: str


def clean_email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(
        r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+", value
    ):
        raise ValueError("Enter an email address, such as ama@example.com")
    return value


def check_new_password(value: str) -> str:
    if len(value) < 12:
        raise ValueError("Use at least 12 characters. A few words work well.")
    if len(value) > 128:
        raise ValueError("Use at most 128 characters.")
    return value


Email = Annotated[str, AfterValidator(clean_email)]
NewPassword = Annotated[str, AfterValidator(check_new_password)]
# Long input is refused before the slow password check.
OldPassword = Annotated[str, Field(max_length=128)]


class SignUp(BaseModel):
    email: Email
    password: NewPassword


class SignIn(BaseModel):
    email: Email
    password: OldPassword


class PasswordChange(BaseModel):
    current: OldPassword
    new: NewPassword


class BasketAdd(BaseModel):
    sku: str = Field(max_length=80)
    quantity: int = Field(1, ge=1, le=100)


class BasketSet(BaseModel):
    quantity: int = Field(ge=1, le=100)


class BasketChange(BaseModel):
    # Why the basket has fewer than were asked for.
    message: str | None
    # Set when this change started a guest's basket.
    new_key: str | None


class BasketLineOut(BaseModel):
    sku: str
    product: str
    name: str
    size: str
    colour: ColourOut | None
    picture: str
    price: int
    # The price when it was added, if that was different.
    old_price: int | None
    quantity: int
    # The highest quantity that can be chosen now.
    most: int
    total: int
    problem: Literal["gone", "sold_out", "fewer"] | None
    left: int | None


class BasketOut(BaseModel):
    lines: list[BasketLineOut]
    # Leaves out what cannot be bought.
    subtotal: int
    # True when everything in it can be bought as it is.
    ready: bool
    # False until the shop can take payments.
    can_check_out: bool


REGIONS = (
    "Ahafo",
    "Ashanti",
    "Bono",
    "Bono East",
    "Central",
    "Eastern",
    "Greater Accra",
    "North East",
    "Northern",
    "Oti",
    "Savannah",
    "Upper East",
    "Upper West",
    "Volta",
    "Western",
    "Western North",
)


def filled(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Fill this in.")
    if len(value) > 100:
        raise ValueError("Use at most 100 characters.")
    return value


def clean_phone(value: str) -> str:
    digits = re.sub(r"[\s().-]", "", value)
    match = re.fullmatch(r"(?:\+?233|0)([235]\d{8})", digits)
    if not match:
        raise ValueError("Enter a Ghana mobile number, such as 020 000 0000")
    return f"+233{match[1]}"


def check_region(value: str) -> str:
    if value not in REGIONS:
        raise ValueError("Choose a region.")
    return value


def clean_digital_address(value: str) -> str:
    value = re.sub(r"[\s-]", "", value).upper()
    if not value:
        return ""
    match = re.fullmatch(r"([A-Z][A-Z0-9])(\d{3,4})(\d{4})", value)
    if not match:
        raise ValueError("Enter it like GA-123-4567, or leave it empty.")
    return "-".join(match.groups())


Filled = Annotated[str, AfterValidator(filled)]


class AddressIn(BaseModel):
    full_name: Filled
    phone: Annotated[str, AfterValidator(clean_phone)]
    street: Filled
    area: Filled
    town: Filled
    region: Annotated[str, AfterValidator(check_region)]
    # GhanaPostGPS. Many people do not know theirs.
    digital_address: Annotated[str, AfterValidator(clean_digital_address)] = ""


class AddressOut(AddressIn):
    id: int
    is_usual: bool


class FormHelp(BaseModel):
    """What the address form offers."""

    regions: list[str]


class ResetRequest(BaseModel):
    email: Email


class ResetUse(BaseModel):
    key: str = Field(max_length=100)
    new: NewPassword


class Confirmation(BaseModel):
    key: str = Field(max_length=100)


class AccountDeletion(BaseModel):
    password: OldPassword


class DeliveryWay(BaseModel):
    slug: str
    name: str
    price: int


class CheckoutOut(BaseModel):
    open: bool
    confirmed: bool
    basket: BasketOut
    addresses: list[AddressOut]
    # The chosen address and delivery, or the first ones on offer.
    address_id: int | None
    ways: list[DeliveryWay]
    delivery: str | None
    delivery_price: int
    total: int


class OrderIn(BaseModel):
    address_id: int
    delivery: str = Field(max_length=40)
    # What the page showed. It is only compared with the real total, so
    # nobody pays an amount they have not seen.
    total: int


class OrderStarted(BaseModel):
    number: str
    pay_url: str


OrderState = Literal[
    "awaiting_payment",
    "paid",
    "packed",
    "sent",
    "delivered",
    "cancelled",
    "expired",
]


class OrderLineOut(BaseModel):
    id: int
    product: str
    name: str
    size: str
    colour: str
    picture: str
    price: int
    quantity: int
    total: int


class PostalAddress(BaseModel):
    full_name: str
    phone: str
    street: str
    area: str
    town: str
    region: str
    digital_address: str


class OrderSteps(BaseModel):
    """When each step happened, as far as the order has come."""

    paid: datetime | None
    packed: datetime | None
    sent: datetime | None
    delivered: datetime | None


class RefundOut(BaseModel):
    id: int
    amount: int
    reason: str
    status: Literal["waiting", "sent", "done", "failed"]
    at: datetime


class ReturnLineOut(BaseModel):
    line: int
    quantity: int
    good: int
    damaged: int


class ReturnOut(BaseModel):
    id: int
    status: ReturnStatus
    reason: ReturnReason
    note: str
    answer: str
    lines: list[ReturnLineOut]
    at: datetime


class Returnable(BaseModel):
    line: int
    most: int


class ReturnLineIn(BaseModel):
    line: int
    quantity: int = Field(ge=1, le=100)


class ReturnIn(BaseModel):
    reason: ReturnReason
    note: str = Field("", max_length=500)
    lines: list[ReturnLineIn] = Field(max_length=100)


class OrderOut(BaseModel):
    number: str
    status: OrderState
    placed_at: datetime
    hold_until: datetime
    lines: list[OrderLineOut]
    items: int
    delivery: str
    delivery_price: int
    total: int
    address: PostalAddress
    # Set while the order can still be paid.
    pay_url: str | None
    can_cancel: bool
    steps: OrderSteps
    courier: str
    tracking: str
    refunds: list[RefundOut]
    returns: list[ReturnOut]
    # Until when, and how many of each line, can still be sent back.
    return_until: datetime | None
    returnable: list[Returnable]


class OrderCard(BaseModel):
    number: str
    status: OrderState
    placed_at: datetime
    total: int

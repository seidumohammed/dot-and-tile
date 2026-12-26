"""What the staff area sends and accepts."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from app.models import OrderStatus, ReturnReason, Role
from app.schemas import (
    ColourOut,
    Email,
    OrderLineOut,
    OrderSteps,
    PostalAddress,
    RefundOut,
    ReturnOut,
)


def tidy(text: str) -> str:
    return " ".join(text.split())


def size(text: str) -> str:
    text = tidy(text)
    # A size becomes part of the address of the stock page.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .-]{0,19}", text):
        raise ValueError("Use letters and numbers, such as M or 300 ml.")
    return text


def words(least: int, most: int) -> AfterValidator:
    def check(text: str) -> str:
        text = tidy(text)
        if not least <= len(text) <= most:
            raise ValueError(f"Write between {least} and {most} characters.")
        return text

    return AfterValidator(check)


def price(pesewas: int) -> int:
    if not 100 <= pesewas <= 1_000_000:
        raise ValueError("Enter a price from GH₵ 1 to GH₵ 10,000.")
    return pesewas


def amount(number: int) -> int:
    if not 0 <= number <= 10_000:
        raise ValueError("Enter a whole number up to 10,000.")
    return number


Price = Annotated[int, AfterValidator(price)]
Description = Annotated[str, words(20, 600)]
Details = Annotated[str, words(5, 600)]


class Proof(BaseModel):
    password: str = Field(max_length=200)


class StaffMe(BaseModel):
    email: str
    role: Role
    # False when the password has to be typed again.
    proved: bool


class StaffHome(BaseModel):
    # Empty for someone whose role does not include orders.
    to_pack: int | None
    to_send: int | None
    on_the_way: int | None
    returns_asked: int | None
    returns_coming: int | None
    refunds_stuck: int | None
    sold_out: int
    low: int
    hidden: int


class MemberOut(BaseModel):
    id: int
    email: str
    role: Role
    added_at: datetime
    is_me: bool


class MemberIn(BaseModel):
    email: Email
    role: Role


class RoleIn(BaseModel):
    role: Role


class ActivityOut(BaseModel):
    # Empty when that person's account is gone.
    who: str | None
    subject: str
    path: str
    detail: str
    at: datetime


class ActivityPage(BaseModel):
    lines: list[ActivityOut]
    more: bool


Shelf = Literal["paid", "packed", "sent", "delivered"]


class StaffOrderCard(BaseModel):
    number: str
    status: OrderStatus
    placed_at: datetime
    delivery: str
    region: str
    pieces: int


class StaffOrderPage(BaseModel):
    orders: list[StaffOrderCard]
    more: bool


class StaffLine(OrderLineOut):
    sku: str


class StaffOrder(BaseModel):
    number: str
    status: OrderStatus
    placed_at: datetime
    lines: list[StaffLine]
    delivery: str
    total: int
    # Empty when this person has no need for it, or it was removed.
    address: PostalAddress | None
    # Why it is empty.
    no_address: Literal["account_deleted", "not_needed"] | None
    forward: OrderStatus | None
    back: OrderStatus | None
    can_cancel: bool
    steps: OrderSteps
    courier: str
    tracking: str
    refunds: list[RefundOut]
    # How much of the payment has not been given back.
    left: int
    returns: list[ReturnOut]


class Move(BaseModel):
    # What the page said when the button was pressed.
    seen: OrderStatus
    to: OrderStatus
    # Only for a parcel that is being sent.
    courier: Annotated[str, words(0, 60)] = ""
    tracking: Annotated[str, words(0, 60)] = ""


class CancelOrder(BaseModel):
    reason: Annotated[str, words(5, 200)]


class GiveBack(BaseModel):
    amount: int = Field(gt=0, le=100_000_000)
    reason: Annotated[str, words(5, 200)]
    # What was left to refund on the page.
    seen: int


class StuckRefund(BaseModel):
    number: str
    amount: int
    # False when Paystack has not answered us yet.
    failed: bool


class ReturnAnswer(BaseModel):
    agree: bool
    answer: Annotated[str, words(10, 500)]


class ArrivedLine(BaseModel):
    line: int
    good: int = Field(ge=0, le=100)
    damaged: int = Field(ge=0, le=100)


class Arrived(BaseModel):
    lines: list[ArrivedLine] = Field(max_length=100)


class ReturnCard(BaseModel):
    id: int
    number: str
    reason: ReturnReason
    pieces: int
    at: datetime


class ReturnPage(BaseModel):
    returns: list[ReturnCard]
    more: bool


class StockRow(BaseModel):
    sku: str
    product: str
    name: str
    size: str
    colour: str
    on_hand: int
    # In orders that are being paid for right now.
    held: int


class StockPage(BaseModel):
    rows: list[StockRow]
    more: bool


class MovementOut(BaseModel):
    change: int
    reason: str
    note: str
    at: datetime


class StockCard(StockRow):
    history: list[MovementOut]


class StockChange(BaseModel):
    action: Literal["received", "damaged", "counted"]
    amount: Annotated[int, AfterValidator(amount)]
    # The count on the page. It stops a double click counting twice.
    seen: int
    note: Annotated[str, words(0, 200)] = ""


class StaffProductCard(BaseModel):
    slug: str
    name: str
    is_listed: bool
    picture: str | None
    versions: int
    on_hand: int


class StaffVersion(BaseModel):
    sku: str
    size: str
    colour: str
    price: int
    on_hand: int
    # Only a version that never had stock can be removed.
    can_remove: bool


class StaffPicture(BaseModel):
    id: int
    name: str
    alt: str
    colour: str


class StaffProduct(BaseModel):
    slug: str
    name: str
    is_listed: bool
    kind: str
    # How many products share the words below.
    shared_with: int
    description: str
    details: str
    versions: list[StaffVersion]
    pictures: list[StaffPicture]
    colours: list[ColourOut]


class Choice(BaseModel):
    slug: str
    name: str


class NewProductHelp(BaseModel):
    kinds: list[Choice]
    patterns: list[Choice]
    categories: list[Choice]


class NewProduct(BaseModel):
    kind: str
    pattern: str


class NewKind(BaseModel):
    name: Annotated[str, words(2, 40)]
    category: str
    description: Description
    details: Details


class Made(BaseModel):
    slug: str


class Listed(BaseModel):
    is_listed: bool


class Words(BaseModel):
    description: Description
    details: Details


class NewVersion(BaseModel):
    size: Annotated[str, AfterValidator(size)]
    colour: str = ""
    price: Price


class PriceChange(BaseModel):
    price: Price
    seen: int

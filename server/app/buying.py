"""The checkout, orders, and messages from Paystack."""

import json
from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app import orders, payments, paystack, schemas, worker
from app.db import wait_to_pay
from app.private import Database, Member

router = APIRouter(prefix="/api")

# Listed on the route, so it comes before the database connection.
ASKS_PAYSTACK = [Depends(wait_to_pay)]


@router.get("/checkout")
def read_checkout(
    session: Database,
    account: Member,
    address_id: int | None = None,
    delivery: str | None = None,
) -> schemas.CheckoutOut:
    return orders.quote(session, account, address_id, delivery)


@router.post("/orders", status_code=201, dependencies=ASKS_PAYSTACK)
def place_order(
    form: schemas.OrderIn, session: Database, account: Member
) -> schemas.OrderStarted:
    started = payments.start(session, account, form)
    worker.wake.set()
    return started


@router.get("/orders")
def read_orders(session: Database, account: Member) -> list[schemas.OrderCard]:
    return orders.history(session, account)


@router.get("/orders/{number}", dependencies=ASKS_PAYSTACK)
def read_order(
    number: str, session: Database, account: Member
) -> schemas.OrderOut:
    """Show an order, after asking Paystack if it is still unpaid.

    Someone who has just paid gets here before Paystack's message does.
    """
    orders.own(session, account, number)
    with suppress(OSError):
        payments.settle(session, number)
    return orders.read(session, account, number)


@router.post("/orders/{number}/cancel", status_code=204)
def cancel_order(number: str, session: Database, account: Member) -> None:
    orders.cancel(session, account, number)


async def read_body(request: Request) -> bytes:
    return await request.body()


@router.post(
    "/paystack",
    status_code=204,
    include_in_schema=False,
    dependencies=ASKS_PAYSTACK,
)
def hear_from_paystack(
    session: Database,
    body: Annotated[bytes, Depends(read_body)],
    signature: Annotated[str, Header(alias="X-Paystack-Signature")] = "",
) -> None:
    """Take a signed message. After an error, Paystack repeats it."""
    if not paystack.is_signed(body, signature):
        raise HTTPException(401, "The signature is wrong")
    try:
        message = json.loads(body)
    except ValueError as error:
        raise HTTPException(400, "This is not JSON") from error
    if not isinstance(message, dict):
        raise HTTPException(400, "This is not a message")
    try:
        payments.hear(session, message)
    except OSError as error:
        raise HTTPException(503, "Paystack did not answer us") from error

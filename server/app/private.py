"""Everything that depends on who is asking.

The website keeps two secrets in cookies and sends them on as headers.
X-Session is a signed-in browser. X-Basket is a guest's basket.
"""

from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header
from sqlalchemy.orm import Session

from app import (
    accounts,
    baskets,
    mail,
    models,
    saved,
    schemas,
    team,
    worker,
)
from app.db import get_session
from app.problems import ShopperError

router = APIRouter(prefix="/api")

Database = Annotated[Session, Depends(get_session)]
SessionKey = Annotated[str | None, Header(alias="X-Session")]
BasketKey = Annotated[str | None, Header(alias="X-Basket")]


def visitor(
    session: Database, key: SessionKey = None
) -> models.Account | None:
    return accounts.account_for(session, key)


Visitor = Annotated[models.Account | None, Depends(visitor)]


def member(account: Visitor) -> models.Account:
    if account is None:
        raise ShopperError("form", "Sign in first.", 401)
    return account


Member = Annotated[models.Account, Depends(member)]


@router.get("/me")
def read_me(
    session: Database, account: Visitor, basket: BasketKey = None
) -> schemas.Me:
    return schemas.Me(
        email=account.email if account else None,
        confirmed=bool(account and account.confirmed_at),
        role=team.role_of(session, account) if account else None,
        basket_count=baskets.count(session, account, basket),
        wished=saved.wished(session, account) if account else [],
    )


@router.get("/form-help")
def read_form_help() -> schemas.FormHelp:
    return schemas.FormHelp(regions=list(schemas.REGIONS))


@router.post("/account", status_code=201)
def sign_up(
    form: schemas.SignUp,
    session: Database,
    later: BackgroundTasks,
    basket: BasketKey = None,
) -> schemas.Key:
    key = accounts.sign_up(session, form.email, form.password, basket)
    # The account is made either way. They can ask for the email again.
    with suppress(ShopperError):
        ask_to_confirm(session, accounts.account_for(session, key), later)
    return schemas.Key(key=key)


@router.post("/account/confirmation", status_code=202)
def ask_to_confirm(
    session: Database, account: Member, later: BackgroundTasks
) -> None:
    key = accounts.start_confirm(session, account)
    if key:
        later.add_task(mail.send_confirm, account.email, key)


@router.post("/account/confirm", status_code=204)
def confirm_email(
    form: schemas.Confirmation, session: Database, account: Member
) -> None:
    accounts.confirm_email(session, account, form.key)


@router.put("/account/password")
def change_password(
    form: schemas.PasswordChange, session: Database, account: Member
) -> schemas.Key:
    return schemas.Key(
        key=accounts.change_password(session, account, form.current, form.new)
    )


@router.post(
    "/account/delete",
    status_code=204,
    # Orders that have not left are refunded.
    dependencies=[Depends(worker.wake_after)],
)
def delete_account(
    form: schemas.AccountDeletion, session: Database, account: Member
) -> None:
    accounts.delete_account(session, account, form.password)


@router.post("/password-resets", status_code=202)
def ask_for_reset(
    form: schemas.ResetRequest, session: Database, later: BackgroundTasks
) -> None:
    key = accounts.start_reset(session, form.email)
    if key:
        # Sent after the answer. Waiting for it would show that the
        # account exists.
        later.add_task(mail.send_reset, form.email, key)


@router.post("/password-resets/use")
def use_reset(
    form: schemas.ResetUse, session: Database, basket: BasketKey = None
) -> schemas.Key:
    return schemas.Key(
        key=accounts.reset_password(session, form.key, form.new, basket)
    )


@router.post("/session", status_code=201)
def sign_in(
    form: schemas.SignIn, session: Database, basket: BasketKey = None
) -> schemas.Key:
    return schemas.Key(
        key=accounts.sign_in(session, form.email, form.password, basket)
    )


@router.delete("/session", status_code=204)
def sign_out(session: Database, key: SessionKey = None) -> None:
    accounts.sign_out(session, key)


@router.get("/basket")
def read_basket(
    session: Database, account: Visitor, basket: BasketKey = None
) -> schemas.BasketOut:
    return baskets.read(session, account, basket)


@router.post("/basket/lines")
def add_to_basket(
    form: schemas.BasketAdd,
    session: Database,
    account: Visitor,
    basket: BasketKey = None,
) -> schemas.BasketChange:
    return baskets.add(session, account, basket, form.sku, form.quantity)


@router.put("/basket/lines/{sku}")
def change_basket(
    sku: str,
    form: schemas.BasketSet,
    session: Database,
    account: Visitor,
    basket: BasketKey = None,
) -> schemas.BasketChange:
    return baskets.change(session, account, basket, sku, form.quantity)


@router.delete("/basket/lines/{sku}", status_code=204)
def remove_from_basket(
    sku: str, session: Database, account: Visitor, basket: BasketKey = None
) -> None:
    baskets.remove(session, account, basket, sku)


@router.get("/addresses")
def read_addresses(
    session: Database, account: Member
) -> list[schemas.AddressOut]:
    return saved.addresses(session, account)


@router.post("/addresses", status_code=204)
def add_address(
    form: schemas.AddressIn, session: Database, account: Member
) -> None:
    saved.add_address(session, account, form)


@router.put("/addresses/{address_id}", status_code=204)
def change_address(
    address_id: int,
    form: schemas.AddressIn,
    session: Database,
    account: Member,
) -> None:
    saved.change_address(session, account, address_id, form)


@router.put("/addresses/{address_id}/usual", status_code=204)
def make_address_usual(
    address_id: int, session: Database, account: Member
) -> None:
    saved.make_usual(session, account, address_id)


@router.delete("/addresses/{address_id}", status_code=204)
def remove_address(
    address_id: int, session: Database, account: Member
) -> None:
    saved.remove_address(session, account, address_id)


@router.get("/wishes")
def read_wishes(
    session: Database, account: Member
) -> list[schemas.ProductCard]:
    return saved.wish_list(session, account)


@router.put("/wishes/{slug}", status_code=204)
def add_wish(slug: str, session: Database, account: Member) -> None:
    saved.add_wish(session, account, slug)


@router.delete("/wishes/{slug}", status_code=204)
def remove_wish(slug: str, session: Database, account: Member) -> None:
    saved.remove_wish(session, account, slug)

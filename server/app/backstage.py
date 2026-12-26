"""The staff area's addresses.

Every route names the roles it is for. A test goes through all of them
and fails when one is missing from its list.
"""

from asyncio import Semaphore
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select

from app import (
    catalogue,
    models,
    packing,
    pictures,
    products,
    refunds,
    returns,
    stockroom,
    team,
    worker,
)
from app import staff_schemas as forms
from app.models import OrderStatus, ReturnStatus, Role
from app.private import Database, Member, SessionKey

router = APIRouter(prefix="/api/staff")


def needs(*roles: Role) -> team.Checker:
    """Make a check for a route. An owner may do everything."""
    allowed = {Role.OWNER, *roles}

    def check(
        session: Database, account: Member, key: SessionKey = None
    ) -> models.Account:
        return team.check(session, account, key or "", allowed)

    return check


def on_the_team(session: Database, account: Member) -> models.Account:
    return team.on_the_team(session, account)


OnTeam = Annotated[models.Account, Depends(on_the_team)]
Anyone = Annotated[models.Account, Depends(needs(*Role))]
Owner = Annotated[models.Account, Depends(needs())]
Packer = Annotated[models.Account, Depends(needs(Role.PACKER))]
Editor = Annotated[models.Account, Depends(needs(Role.EDITOR))]
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
Find = Annotated[str, Query(max_length=80)]


@router.get("/me")
def read_staff_me(
    session: Database, account: OnTeam, key: SessionKey = None
) -> forms.StaffMe:
    """Say who is asking, even when the password is needed again."""
    return forms.StaffMe(
        email=account.email,
        role=team.role_of(session, account),
        proved=team.has_proof(session, key or ""),
    )


@router.post("/proof", status_code=204)
def prove_it_is_me(
    form: forms.Proof,
    session: Database,
    account: OnTeam,
    key: SessionKey = None,
) -> None:
    team.prove(session, account, key or "", form.password)


@router.get("/home")
def read_staff_home(session: Database, me: Anyone) -> forms.StaffHome:
    role = team.role_of(session, me)
    sees_orders = role != Role.EDITOR
    orders = packing.counts(session) if sees_orders else {}

    def waiting(status: OrderStatus) -> int | None:
        return orders.get(status, 0) if sees_orders else None

    def coming_back(status: ReturnStatus) -> int | None:
        return (
            session.scalar(
                select(func.count()).where(models.Return.status == status)
            )
            if sees_orders
            else None
        )

    sold_out, low = session.execute(
        select(
            func.count().filter(models.Variant.on_hand == 0),
            func.count().filter(
                models.Variant.on_hand.between(1, catalogue.LOW_STOCK)
            ),
        )
    ).one()
    return forms.StaffHome(
        to_pack=waiting(OrderStatus.PAID),
        to_send=waiting(OrderStatus.PACKED),
        on_the_way=waiting(OrderStatus.SENT),
        returns_asked=coming_back(ReturnStatus.ASKED),
        returns_coming=coming_back(ReturnStatus.AGREED),
        refunds_stuck=session.scalar(
            select(func.count()).where(refunds.needs_a_look())
        )
        if role == Role.OWNER
        else None,
        sold_out=sold_out,
        low=low,
        hidden=session.scalar(
            select(func.count()).where(~models.Product.is_listed)
        ),
    )


@router.get("/orders")
def read_shelf(
    session: Database,
    me: Packer,
    status: forms.Shelf = "paid",
    find: Find = "",
    page: PageNumber = 1,
) -> forms.StaffOrderPage:
    return packing.shelf(session, OrderStatus(status), find, page)


@router.get("/orders/{number}")
def read_staff_order(
    number: str, session: Database, me: Packer
) -> forms.StaffOrder:
    return packing.read(session, me, number)


# The worker sends the emails and refunds that these leave behind.
WAKES = [Depends(worker.wake_after)]


@router.post("/orders/{number}/move", status_code=204, dependencies=WAKES)
def move_order(
    number: str, form: forms.Move, session: Database, me: Packer
) -> None:
    packing.move(session, me, number, form)


@router.post("/orders/{number}/cancel", status_code=204, dependencies=WAKES)
def cancel_for_shopper(
    number: str, form: forms.CancelOrder, session: Database, me: Owner
) -> None:
    packing.cancel(session, me, number, form)


@router.post("/orders/{number}/refunds", status_code=204, dependencies=WAKES)
def refund_part(
    number: str, form: forms.GiveBack, session: Database, me: Owner
) -> None:
    packing.refund(session, me, number, form)


@router.post(
    "/orders/{number}/refunds/{refund_id}/again",
    status_code=204,
    dependencies=WAKES,
)
def refund_again(
    number: str, refund_id: int, session: Database, me: Owner
) -> None:
    packing.refund_again(session, me, number, refund_id)


@router.get("/refunds")
def read_stuck_refunds(
    session: Database, me: Owner
) -> list[forms.StuckRefund]:
    return packing.refunds_to_look_at(session)


@router.get("/returns")
def read_returns(
    session: Database,
    me: Packer,
    status: Literal["asked", "agreed", "received", "refused"] = "asked",
    page: PageNumber = 1,
) -> forms.ReturnPage:
    return returns.shelf(session, ReturnStatus(status), page)


@router.post(
    "/orders/{number}/returns/{return_id}/answer",
    status_code=204,
    dependencies=WAKES,
)
def answer_return(
    number: str,
    return_id: int,
    form: forms.ReturnAnswer,
    session: Database,
    me: Packer,
) -> None:
    returns.decide(session, me, number, return_id, form)


@router.post(
    "/orders/{number}/returns/{return_id}/arrived",
    status_code=204,
    dependencies=WAKES,
)
def receive_return(
    number: str,
    return_id: int,
    form: forms.Arrived,
    session: Database,
    me: Packer,
) -> None:
    returns.receive(session, me, number, return_id, form)


@router.get("/stock")
def read_stock(
    session: Database,
    me: Anyone,
    find: Find = "",
    only: Literal["", "low", "sold_out"] = "",
    page: PageNumber = 1,
) -> forms.StockPage:
    return stockroom.shelves(session, find, only, page)


@router.get("/stock/{sku}")
def read_stock_card(
    sku: str, session: Database, me: Anyone
) -> forms.StockCard:
    return stockroom.read(session, sku)


@router.post("/stock/{sku}", status_code=204)
def change_stock(
    sku: str, form: forms.StockChange, session: Database, me: Packer
) -> None:
    stockroom.change(session, me, sku, form)


@router.get("/products")
def read_staff_products(
    session: Database, me: Editor
) -> list[forms.StaffProductCard]:
    return products.cards(session)


@router.get("/product-help")
def read_product_help(session: Database, me: Editor) -> forms.NewProductHelp:
    return products.help_for_new(session)


@router.post("/kinds", status_code=201)
def add_kind(form: forms.NewKind, session: Database, me: Editor) -> forms.Made:
    return forms.Made(slug=products.add_kind(session, me, form))


@router.post("/products", status_code=201)
def add_product(
    form: forms.NewProduct, session: Database, me: Editor
) -> forms.Made:
    return forms.Made(slug=products.add_product(session, me, form))


@router.get("/products/{slug}")
def read_staff_product(
    slug: str, session: Database, me: Editor
) -> forms.StaffProduct:
    return products.read(session, slug)


@router.put("/products/{slug}/listed", status_code=204)
def set_listed(
    slug: str, form: forms.Listed, session: Database, me: Editor
) -> None:
    products.set_listed(session, me, slug, form.is_listed)


@router.put("/products/{slug}/words", status_code=204)
def set_words(
    slug: str, form: forms.Words, session: Database, me: Editor
) -> None:
    products.set_words(session, me, slug, form)


@router.post("/products/{slug}/versions", status_code=204)
def add_version(
    slug: str, form: forms.NewVersion, session: Database, me: Editor
) -> None:
    products.add_version(session, me, slug, form)


@router.put("/versions/{sku}/price", status_code=204)
def set_price(
    sku: str, form: forms.PriceChange, session: Database, me: Editor
) -> None:
    products.set_price(session, me, sku, form)


@router.delete("/versions/{sku}", status_code=204)
def remove_version(sku: str, session: Database, me: Editor) -> None:
    products.remove_version(session, me, sku)


one_picture = Semaphore(1)


async def one_at_a_time() -> AsyncIterator[None]:
    """Prepare one picture at a time, because each needs much memory."""
    async with one_picture:
        yield


async def read_upload(request: Request, me: Editor) -> bytes:
    """Read a file, but only from someone who may send one."""
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > pictures.MOST_BYTES:
            raise pictures.refuse("Choose a file of 10 MB or less.")
    return bytes(data)


# The semaphore comes first, before the database connection.
@router.post(
    "/products/{slug}/pictures",
    status_code=204,
    dependencies=[Depends(one_at_a_time)],
)
def add_picture(
    slug: str,
    session: Database,
    me: Editor,
    data: Annotated[bytes, Depends(read_upload)],
    alt: Annotated[str, Query(max_length=300)] = "",
    colour: Annotated[str, Query(max_length=40)] = "",
) -> None:
    products.add_picture(session, me, slug, alt, colour, data)


@router.put("/pictures/{picture_id}/first", status_code=204)
def show_picture_first(picture_id: int, session: Database, me: Editor) -> None:
    products.show_first(session, me, picture_id)


@router.delete("/pictures/{picture_id}", status_code=204)
def remove_picture(picture_id: int, session: Database, me: Editor) -> None:
    products.remove_picture(session, me, picture_id)


@router.get("/team")
def read_team(session: Database, me: Owner) -> list[forms.MemberOut]:
    return team.members(session, me)


@router.post("/team", status_code=204)
def add_to_team(form: forms.MemberIn, session: Database, me: Owner) -> None:
    team.add(session, me, form.email, form.role)


@router.put("/team/{account_id}", status_code=204)
def change_role(
    account_id: int, form: forms.RoleIn, session: Database, me: Owner
) -> None:
    team.change(session, me, account_id, form.role)


@router.delete("/team/{account_id}", status_code=204)
def remove_from_team(account_id: int, session: Database, me: Owner) -> None:
    team.change(session, me, account_id, None)


@router.get("/activity")
def read_activity(
    session: Database, me: Owner, page: PageNumber = 1
) -> forms.ActivityPage:
    return team.activity(session, page)

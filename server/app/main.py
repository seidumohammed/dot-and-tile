"""The Dot & Tile API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm import Session

from app import (
    backstage,
    buying,
    catalogue,
    listing,
    paystack,
    pictures,
    private,
    schemas,
    worker,
)
from app.db import get_session
from app.problems import ShopperError, answer_bad_input, answer_problem


@asynccontextmanager
async def running(_: FastAPI) -> AsyncIterator[None]:
    if paystack.is_open():
        worker.start()
    yield


app = FastAPI(
    lifespan=running,
    title="Dot & Tile",
    version="0.1.0",
    # Short names make the generated TypeScript types easy to read.
    generate_unique_id_function=lambda route: route.name,
    responses={"4XX": {"model": schemas.Problems}},
)
app.add_exception_handler(ShopperError, answer_problem)
app.add_exception_handler(RequestValidationError, answer_bad_input)
app.include_router(private.router)
app.include_router(buying.router)
app.include_router(backstage.router)

Database = Annotated[Session, Depends(get_session)]
Wanted = Annotated[schemas.Filters, Query()]
MISSING = {404: {"description": "There is no such page"}}


def found[T](page: T | None) -> T:
    if page is None:
        raise HTTPException(404, "There is no such page")
    return page


@app.get("/healthz", include_in_schema=False)
def healthz() -> dict[str, str]:
    """Say the app is up. Leaves the database asleep on purpose."""
    return {"status": "ok"}


@app.get("/api/menu")
def read_menu(session: Database) -> schemas.CatalogueOut:
    return catalogue.menu(session)


@app.get("/api/products")
def read_products(session: Database, filters: Wanted) -> schemas.Listing:
    return listing.find(session, filters)


@app.get("/api/products/{slug}", responses=MISSING)
def read_product(slug: str, session: Database) -> schemas.ProductOut:
    return found(catalogue.product_page(session, slug))


@app.get(
    "/api/pictures/{name}", include_in_schema=False, response_class=Response
)
def read_picture(name: str, session: Database) -> Response:
    """Send a picture that staff uploaded."""
    data = found(pictures.read(session, name))
    kind = "image/jpeg" if name.endswith(".jpg") else "image/webp"
    return Response(data, media_type=kind)


@app.get("/api/categories/{slug}", responses=MISSING)
def read_category(
    slug: str, session: Database, filters: Wanted
) -> schemas.CategoryPage:
    return found(listing.category_page(session, slug, filters))


@app.get("/api/patterns/{slug}", responses=MISSING)
def read_pattern(slug: str, session: Database) -> schemas.PatternPage:
    return found(catalogue.pattern_page(session, slug))

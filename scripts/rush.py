"""Let a crowd compete for the last few mugs, and check the result.

    python scripts/rush.py [shoppers] [mugs]

Run it from the server folder. It starts its own API and its own
stand-in for Paystack. It wipes the database it uses, so that database's
name must end in _test. Set RUSH_DATABASE_URL to choose another one.
"""

import collections
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Thread

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "server")]
URL = os.environ.get(
    "RUSH_DATABASE_URL",
    "postgresql+psycopg://dot_tile:dev_dot_tile@127.0.0.1:5441/dot_tile_test",
)
PORT = 8052
os.environ["DATABASE_URL"] = URL

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from scripts.fake_paystack import KEY, Paystack  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import (  # noqa: E402
    accounts,
    check_money,
    check_stock,
    models,
)
from app.db import get_engine  # noqa: E402
from seed.load import load  # noqa: E402

HOME = dict(  # noqa: C408
    full_name="Ama Sample",
    phone="+233200000001",
    street="12 Kite Lane",
    area="Osu",
    town="Accra",
    region="Greater Accra",
    digital_address="",
)
Answer = tuple[int, dict, float]


def prepare(shoppers: int, mugs: int) -> list[str]:
    """Build a fresh shop, and give every shopper a mug to buy."""
    engine = get_engine()
    if not engine.url.database.endswith("_test"):
        sys.exit("Stopped: the database's name does not end in _test")
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    config = Config(ROOT / "server" / "alembic.ini")
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    with Session(engine) as session, session.begin():
        load(session)
    keys = []
    with Session(engine) as session:
        mug = session.scalars(
            select(models.Variant).where(models.Variant.on_hand > 0).limit(1)
        ).one()
        session.add(
            models.StockMovement(
                variant_id=mug.id,
                change=mugs - mug.on_hand,
                reason=models.StockReason.CORRECTED,
            )
        )
        for i in range(shoppers):
            account = models.Account(
                email=f"rush-{i}@example.com",
                password_hash="none",  # noqa: S106 - nobody signs in
                confirmed_at=func.now(),
            )
            session.add(account)
            session.flush()
            basket = models.Basket(account_id=account.id)
            session.add(basket)
            session.flush()
            session.add(
                models.BasketLine(
                    basket_id=basket.id,
                    variant_id=mug.id,
                    quantity=1,
                    price_seen=mug.price_pesewas,
                )
            )
            keys.append(accounts.start_sign_in(session, account))
            session.add(models.Address(account_id=account.id, **HOME))
        session.commit()
    return keys


def call(path: str, key: str, body: dict | None = None) -> Answer:
    request = urllib.request.Request(  # noqa: S310
        f"http://127.0.0.1:{PORT}/api{path}",
        json.dumps(body).encode() if body else None,
        {"X-Session": key, "Content-Type": "application/json"},
    )
    began = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310
            status, text_ = answer.status, answer.read()
    except urllib.error.HTTPError as error:
        status, text_ = error.code, error.read()
    took = time.perf_counter() - began
    return status, json.loads(text_ or "{}"), took


def rush(keys: list[str], bank: Paystack) -> list[tuple[Answer, Answer]]:
    """Everybody opens the checkout and pays at the same moment."""
    ready = Barrier(len(keys))

    def shop(key: str) -> tuple[Answer, Answer]:
        ready.wait()
        page = call("/checkout", key)
        if page[0] != 200:
            return page, page
        form = {k: page[1][k] for k in ("address_id", "delivery", "total")}
        order = call("/orders", key, form)
        if order[0] == 201:
            bank.pay(order[1]["number"])
            with ThreadPoolExecutor(3) as pool:
                seen = [
                    pool.submit(call, f"/orders/{order[1]['number']}", key)
                    for _ in range(3)
                ]
            order = (order[0], seen[-1].result()[1], order[2])
        return page, order

    with ThreadPoolExecutor(len(keys)) as pool:
        return list(pool.map(shop, keys))


def report(name: str, answers: list[Answer]) -> None:
    times = sorted(took for _, _, took in answers)
    codes = dict(collections.Counter(status for status, _, _ in answers))
    slowest = times[int(len(times) * 0.95) - 1]
    print(
        f"{name}: {codes}, half within {statistics.median(times):.1f} s, "
        f"95% within {slowest:.1f} s"
    )


def main(shoppers: int = 200, mugs: int = 10) -> None:
    keys = prepare(shoppers, mugs)
    bank = Paystack()
    Thread(target=bank.serve_forever, daemon=True).start()
    api = subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)]
        + ["--log-level", "error"],
        cwd=ROOT / "server",
        env={
            **os.environ,
            "PAYSTACK_URL": bank.url,
            "PAYSTACK_SECRET_KEY": KEY,
        },
    )
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/healthz")
                break
            except OSError:
                time.sleep(0.2)
        began = time.perf_counter()
        answers = rush(keys, bank)
        took = time.perf_counter() - began
    finally:
        api.terminate()
        api.wait()
    print(f"{shoppers} shoppers wanted {mugs} mugs. It took {took:.1f} s.")
    report("Opening the checkout", [page for page, _ in answers])
    report("Placing the order", [order for _, order in answers])
    with Session(get_engine()) as session:
        sold = session.scalar(
            select(func.count()).where(models.Order.status == "paid")
        )
        count, wrong = check_money.check(session)
        wrong += [str(row) for row in check_stock.differences(session)]
    print(f"{sold} sold, {len(bank.refunds)} refunded, {count} orders")
    failed = [
        order
        for _, order in answers
        if order[0] != 409 and order[1].get("status") != "paid"
    ]
    if sold != mugs or wrong or failed:
        sys.exit(f"FAILED: {wrong[:5]} {failed[:3]}")
    print("Every mug was sold once, and the money and stock add up")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))

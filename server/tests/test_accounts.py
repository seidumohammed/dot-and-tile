"""Accounts, sign-in, addresses and wish lists."""

import json
import re

import pytest
from sqlalchemy import func, select, update

from app import accounts, mail, models
from app.settings import get_settings

PASSWORD = "kite lane tile street"
ADDRESS = {
    "full_name": "Ama Sample",
    "phone": "020 000 0009",
    "street": "9 Test Road",
    "area": "Osu",
    "town": "Accra",
    "region": "Greater Accra",
}


@pytest.fixture
def join_up(client):
    """Return a function that makes an account and its headers."""

    def make(name: str = "ama", **headers: str) -> dict[str, str]:
        answer = client.post(
            "/api/account",
            json={"email": f"{name}@example.com", "password": PASSWORD},
            headers=headers,
        )
        assert answer.status_code == 201, answer.text
        return {"X-Session": answer.json()["key"]}

    return make


def try_sign_in(client, email="ama@example.com", password=PASSWORD):
    return client.post(
        "/api/session", json={"email": email, "password": password}
    )


def test_signing_up_in_and_out(client, join_up):
    first = join_up()
    assert client.get("/api/me", headers=first).json() == {
        "email": "ama@example.com",
        "confirmed": False,
        "role": None,
        "basket_count": 0,
        "wished": [],
    }
    second = {
        "X-Session": try_sign_in(client, " AMA@Example.com ").json()["key"]
    }
    client.delete("/api/session", headers=first)
    assert client.get("/api/me", headers=first).json()["email"] is None
    # The other browser is not affected.
    assert client.get("/api/me", headers=second).json()["email"]


def test_secrets_are_not_stored(client, join_up, session):
    key = join_up()["X-Session"]
    account = session.scalar(select(models.Account))
    assert PASSWORD not in account.password_hash
    assert account.password_hash.startswith("$argon2id$")
    stored = session.scalar(select(models.SignIn.key_hash))
    assert stored != key
    assert (
        client.get("/api/me", headers={"X-Session": stored}).json()["email"]
        is None
    )


def test_wrong_password_and_unknown_email_look_the_same(client, join_up):
    join_up()
    wrong = try_sign_in(client, password="not the password")
    unknown = try_sign_in(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_unknown_email_still_checks_a_password(client, monkeypatch):
    checked = []
    monkeypatch.setattr(
        accounts, "is_password", lambda *seen: checked.append(seen)
    )
    try_sign_in(client, email="nobody@example.com")
    assert checked == [(accounts.NOBODY, PASSWORD)]


def test_password_guesses_are_limited(client, join_up, session):
    join_up()
    for _ in range(10):
        assert try_sign_in(client, password="a guess").status_code == 401
    # Even the right password must wait now.
    assert try_sign_in(client).status_code == 429
    # Another person is not affected.
    join_up("kofi")
    assert try_sign_in(client, "kofi@example.com").status_code == 201
    session.execute(
        update(models.Attempt).values(
            at=func.now() - accounts.timedelta(minutes=16)
        )
    )
    assert try_sign_in(client).status_code == 201


def test_a_right_password_clears_the_count(client, join_up):
    join_up()
    for _ in range(3):
        for _ in range(6):
            try_sign_in(client, password="a guess")
        assert try_sign_in(client).status_code == 201


def test_sign_in_ends_after_a_month(client, join_up, session):
    headers = join_up()
    session.execute(
        update(models.SignIn).values(
            expires_at=func.now() - accounts.timedelta(seconds=1)
        )
    )
    assert client.get("/api/me", headers=headers).json()["email"] is None


def test_one_account_for_each_email(client, join_up):
    join_up()
    again = client.post(
        "/api/account",
        json={"email": "AMA@example.com", "password": PASSWORD},
    )
    assert again.status_code == 409
    assert "email" in again.json()["problems"]


def test_bad_input_is_explained_but_never_repeated(client):
    answer = client.post(
        "/api/account", json={"email": "ama", "password": "short"}
    )
    assert answer.status_code == 422
    assert set(answer.json()["problems"]) == {"email", "password"}
    assert "12 characters" in answer.json()["problems"]["password"]
    assert '"short"' not in answer.text


def test_changing_the_password_signs_out_other_browsers(client, join_up):
    thief = join_up()
    owner = {"X-Session": try_sign_in(client).json()["key"]}
    new = "a completely new one"
    wrong = client.put(
        "/api/account/password",
        json={"current": "a guess", "new": new},
        headers=owner,
    )
    assert wrong.status_code == 403
    right = client.put(
        "/api/account/password",
        json={"current": PASSWORD, "new": new},
        headers=owner,
    )
    kept = {"X-Session": right.json()["key"]}
    assert client.get("/api/me", headers=thief).json()["email"] is None
    assert client.get("/api/me", headers=owner).json()["email"] is None
    assert client.get("/api/me", headers=kept).json()["email"]
    assert try_sign_in(client).status_code == 401
    assert try_sign_in(client, password=new).status_code == 201


@pytest.fixture
def post(monkeypatch) -> dict[str, list[tuple[str, str, str]]]:
    """Collect emails by subject instead of sending them."""
    seen = {"Confirm your email": [], "Choose a new password": []}
    monkeypatch.setattr(mail, "can_send", lambda: True)
    monkeypatch.setattr(
        mail, "send", lambda *email: seen[email[1]].append(email)
    )
    return seen


@pytest.fixture
def inbox(post) -> list[tuple[str, str, str]]:
    return post["Choose a new password"]


@pytest.fixture
def confirms(post) -> list[tuple[str, str, str]]:
    return post["Confirm your email"]


def key_in(email: tuple[str, str, str]) -> str:
    return email[2].split("?key=")[1].split()[0]


def confirm(client, key, headers):
    return client.post(
        "/api/account/confirm", json={"key": key}, headers=headers
    )


def is_confirmed(client, headers) -> bool:
    return client.get("/api/me", headers=headers).json()["confirmed"]


def ask_again(client, headers):
    return client.post("/api/account/confirmation", headers=headers)


def test_a_new_email_can_be_confirmed(client, join_up, confirms, session):
    ama = join_up()
    [email] = confirms
    assert email[0] == "ama@example.com"
    assert "http://localhost:5680/confirm-email?key=" in email[2]
    assert not is_confirmed(client, ama)
    key = key_in(email)
    assert session.scalar(select(models.Account.confirm_key_hash)) != key
    assert confirm(client, "a guess", ama).status_code == 409
    assert confirm(client, key, ama).status_code == 204
    assert is_confirmed(client, ama)
    # Pressing it twice, or asking again, does no harm.
    assert confirm(client, key, ama).status_code == 204
    assert ask_again(client, ama).status_code == 202
    assert len(confirms) == 1


def test_a_link_confirms_only_its_own_account(client, join_up, confirms):
    stranger, owner = join_up("ama"), join_up("kofi")
    amas = key_in(confirms[0])
    assert confirm(client, amas, {}).status_code == 401
    assert confirm(client, amas, owner).status_code == 409
    assert not is_confirmed(client, stranger)
    assert not is_confirmed(client, owner)


def test_only_the_newest_link_works_and_it_runs_out(
    client, join_up, confirms, session
):
    ama = join_up()
    ask_again(client, ama)
    first, second = map(key_in, confirms)
    assert confirm(client, first, ama).status_code == 409
    session.execute(
        update(models.Account).values(
            confirm_until=func.now() - accounts.timedelta(seconds=1)
        )
    )
    assert confirm(client, second, ama).status_code == 409
    codes = [ask_again(client, ama).status_code for _ in range(2)]
    assert codes == [202, 429]


def test_signing_up_works_when_no_email_can_be_sent(
    client, join_up, monkeypatch
):
    monkeypatch.setattr(mail, "can_send", lambda: False)
    ama = join_up()
    assert not is_confirmed(client, ama)
    assert ask_again(client, ama).status_code == 503


def test_a_reset_also_confirms_the_email(client, join_up, inbox):
    join_up()
    ask_for_reset(client)
    key = use_reset(client, key_in(inbox[0])).json()["key"]
    assert is_confirmed(client, {"X-Session": key})


def ask_for_reset(client, email="ama@example.com"):
    return client.post("/api/password-resets", json={"email": email})


def use_reset(client, key, new="a completely new one"):
    return client.post(
        "/api/password-resets/use", json={"key": key, "new": new}
    )


def test_a_forgotten_password_can_be_reset_once(client, join_up, inbox):
    thief = join_up()
    assert ask_for_reset(client).status_code == 202
    [(to, _, text)] = inbox
    assert to == "ama@example.com"
    key = re.search(r"http://localhost:5680/reset-password\?key=(\S+)", text)[
        1
    ]
    # A refused password does not use the link up.
    assert use_reset(client, key, "short").status_code == 422
    owner = {"X-Session": use_reset(client, key).json()["key"]}
    assert client.get("/api/me", headers=owner).json()["email"]
    assert client.get("/api/me", headers=thief).json()["email"] is None
    assert try_sign_in(client).status_code == 401
    assert try_sign_in(client, password="a completely new one").is_success
    assert use_reset(client, key, "yet another password").status_code == 409


def test_a_reset_does_not_say_who_has_an_account(client, join_up, inbox):
    join_up()
    known, unknown = (
        ask_for_reset(client, f"{name}@example.com") for name in ("ama", "no")
    )
    assert known.status_code == unknown.status_code == 202
    assert known.text == unknown.text
    assert [to for to, *_ in inbox] == ["ama@example.com"]


def test_reset_links_are_hashed_and_run_out(client, join_up, inbox, session):
    join_up()
    ask_for_reset(client)
    key = inbox[0][2].split("key=")[1].split()[0]
    stored = session.scalar(select(models.PasswordReset.key_hash))
    assert stored != key
    assert use_reset(client, stored).status_code == 409
    session.execute(
        update(models.PasswordReset).values(
            expires_at=func.now() - accounts.timedelta(seconds=1)
        )
    )
    assert use_reset(client, key).status_code == 409


def test_nobody_can_fill_an_inbox(client, join_up, inbox):
    join_up()
    codes = [ask_for_reset(client).status_code for _ in range(5)]
    assert codes == [202, 202, 202, 429, 429]
    assert len(inbox) == 3


def test_a_reset_ends_a_lock_out(client, join_up, inbox):
    join_up()
    for _ in range(11):
        try_sign_in(client, password="a guess")
    ask_for_reset(client)
    use_reset(client, inbox[0][2].split("key=")[1].split()[0])
    assert try_sign_in(client, password="a completely new one").is_success


def test_a_reset_says_when_email_is_not_set_up(client, monkeypatch):
    monkeypatch.setattr(mail, "can_send", lambda: False)
    assert ask_for_reset(client).status_code == 503


def test_deleting_an_account_leaves_nothing(client, join_up, inbox, session):
    ama, kofi = join_up("ama"), join_up("kofi")
    for headers in (ama, kofi):
        client.post("/api/addresses", json=ADDRESS, headers=headers)
        client.put("/api/wishes/mug-night-bus", headers=headers)
        client.post(
            "/api/basket/lines",
            json={"sku": "TEE-NIGHT-BUS-WHITE-M"},
            headers=headers,
        )
    ask_for_reset(client)

    def delete_with(password: str) -> int:
        return client.post(
            "/api/account/delete", json={"password": password}, headers=ama
        ).status_code

    assert delete_with("a guess") == 403
    assert client.get("/api/me", headers=ama).json()["email"]
    assert delete_with(PASSWORD) == 204
    assert client.get("/api/me", headers=ama).json()["email"] is None
    assert session.scalars(select(models.Account.email)).all() == [
        "kofi@example.com"
    ]
    kofis = session.scalar(select(models.Account.id))
    owned = [
        table
        for table in models.Base.metadata.sorted_tables
        if "account_id" in table.c
    ]
    assert len(owned) == 8
    for table in owned:
        owners = session.scalars(select(table.c.account_id)).all()
        assert set(owners) <= {kofis}, table.name
    assert len(client.get("/api/addresses", headers=kofi).json()) == 1


def test_brevo_gets_the_email_and_failures_are_quiet(monkeypatch, caplog):
    settings = get_settings()
    monkeypatch.setattr(settings, "mail_to_log", False)
    monkeypatch.setattr(settings, "brevo_api_key", "a key")
    monkeypatch.setattr(settings, "mail_from", "shop@example.com")
    sent = []

    def refuse(request, timeout):
        sent.append(request)
        raise OSError("no answer")

    monkeypatch.setattr(mail.urllib.request, "urlopen", refuse)
    mail.send("ama@example.com", "Hello", "Some words")
    [request] = sent
    body = json.loads(request.data)
    assert request.get_header("Api-key") == "a key"
    assert body["to"] == [{"email": "ama@example.com"}]
    assert body["sender"]["email"] == "shop@example.com"
    assert "not sent" in caplog.text
    assert "ama@example.com" not in caplog.text


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/addresses"),
        ("POST", "/api/addresses"),
        ("PUT", "/api/addresses/1"),
        ("PUT", "/api/addresses/1/usual"),
        ("DELETE", "/api/addresses/1"),
        ("GET", "/api/wishes"),
        ("PUT", "/api/wishes/mug-night-bus"),
        ("DELETE", "/api/wishes/mug-night-bus"),
        ("PUT", "/api/account/password"),
        ("POST", "/api/account/delete"),
        ("POST", "/api/account/confirmation"),
        ("POST", "/api/account/confirm"),
    ],
)
def test_private_things_need_a_sign_in(client, method, path):
    assert client.request(method, path, json={}).status_code == 401
    wrong = {"X-Session": "made up"}
    answer = client.request(method, path, json={}, headers=wrong)
    assert answer.status_code == 401


def test_nobody_reaches_another_persons_address(client, join_up):
    ama, kofi = join_up("ama"), join_up("kofi")
    client.post("/api/addresses", json=ADDRESS, headers=ama)
    [address] = client.get("/api/addresses", headers=ama).json()
    path = f"/api/addresses/{address['id']}"
    assert client.get("/api/addresses", headers=kofi).json() == []
    changed = {**ADDRESS, "town": "Kumasi"}
    for answer in (
        client.put(path, json=changed, headers=kofi),
        client.put(f"{path}/usual", headers=kofi),
        client.delete(path, headers=kofi),
    ):
        assert answer.status_code == 404
    assert client.get("/api/addresses", headers=ama).json() == [address]


def test_there_is_always_one_usual_address(client, join_up):
    headers = join_up()

    def usual() -> list[str]:
        rows = client.get("/api/addresses", headers=headers).json()
        return [row["town"] for row in rows if row["is_usual"]]

    for town in ("Accra", "Kumasi", "Tamale"):
        client.post(
            "/api/addresses", json={**ADDRESS, "town": town}, headers=headers
        )
    assert usual() == ["Accra"]
    rows = client.get("/api/addresses", headers=headers).json()
    ids = {row["town"]: row["id"] for row in rows}
    client.put(f"/api/addresses/{ids['Tamale']}/usual", headers=headers)
    assert usual() == ["Tamale"]
    client.delete(f"/api/addresses/{ids['Tamale']}", headers=headers)
    assert usual() == ["Accra"]
    client.delete(f"/api/addresses/{ids['Kumasi']}", headers=headers)
    assert usual() == ["Accra"]


def test_addresses_are_tidied_and_checked(client, join_up):
    headers = join_up()
    typed = {
        **ADDRESS,
        "full_name": "  Ama   Sample ",
        "phone": "+233 20-000-0009",
        "digital_address": "ga 123 4567",
    }
    client.post("/api/addresses", json=typed, headers=headers)
    [saved] = client.get("/api/addresses", headers=headers).json()
    assert saved["full_name"] == "Ama Sample"
    assert saved["phone"] == "+233200000009"
    assert saved["digital_address"] == "GA-123-4567"
    bad = {
        **ADDRESS,
        "town": " ",
        "phone": "12345",
        "region": "Elsewhere",
        "digital_address": "somewhere",
    }
    answer = client.post("/api/addresses", json=bad, headers=headers)
    assert set(answer.json()["problems"]) == {
        "town",
        "phone",
        "region",
        "digital_address",
    }


def test_saved_phone_can_be_saved_again(client, join_up):
    headers = join_up()
    client.post("/api/addresses", json=ADDRESS, headers=headers)
    [saved] = client.get("/api/addresses", headers=headers).json()
    answer = client.put(
        f"/api/addresses/{saved['id']}",
        json={**saved, "town": "Tema"},
        headers=headers,
    )
    assert answer.status_code == 204
    [after] = client.get("/api/addresses", headers=headers).json()
    assert after == {**saved, "town": "Tema"}


def test_address_book_has_a_limit(client, join_up):
    headers = join_up()
    codes = [
        client.post(
            "/api/addresses", json=ADDRESS, headers=headers
        ).status_code
        for _ in range(11)
    ]
    assert codes == [204] * 10 + [409]


def test_wish_list(client, join_up, session):
    ama, kofi = join_up("ama"), join_up("kofi")

    def wished(headers) -> set[str]:
        rows = client.get("/api/wishes", headers=headers).json()
        return {row["slug"] for row in rows}

    for slug in ("mug-night-bus", "tee-kite-tail", "mug-night-bus"):
        answer = client.put(f"/api/wishes/{slug}", headers=ama)
        assert answer.status_code == 204
    assert wished(ama) == {"mug-night-bus", "tee-kite-tail"}
    me = client.get("/api/me", headers=ama).json()
    assert me["wished"] == ["mug-night-bus", "tee-kite-tail"]
    assert wished(kofi) == set()
    assert client.put("/api/wishes/nothing", headers=ama).status_code == 404
    client.delete("/api/wishes/tee-kite-tail", headers=kofi)
    client.delete("/api/wishes/mug-night-bus", headers=ama)
    assert wished(ama) == {"tee-kite-tail"}
    session.execute(update(models.Product).values(is_listed=False))
    assert wished(ama) == set()

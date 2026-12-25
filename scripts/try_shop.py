"""Walk through a running shop as a shopper whose scripts are off.

    python scripts/try_shop.py http://localhost:10000 https://a.example
    python scripts/try_shop.py ... ... "docker logs shop"

The first address is where the shop runs. The second is its public
address, the one it was started with in SITE_URL. The script acts as the
host does: it receives https and passes the visit on as http.

The last part is a command that prints the shop's log. With it, the
script also confirms an email and buys something. That needs a shop with
MAIL_TO_LOG=true and scripts/fake_paystack.py to pay.
"""

import re
import secrets
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TEE = "/products/tee-night-bus?size=M"


class StayHere(urllib.request.HTTPRedirectHandler):
    """Report a redirect instead of following it."""

    def redirect_request(self, *_: object) -> None:
        return None


class Browser:
    def __init__(self, address: str, public: str) -> None:
        self.address = address
        self.public = public
        self.cookies: dict[str, str] = {}
        self.opener = urllib.request.build_opener(StayHere)

    def visit(
        self,
        path: str,
        form: dict[str, str] | None = None,
        origin: str | None = None,
    ) -> tuple[int, str, dict[str, str]]:
        """Open a page, or send a form. Return what came back."""
        headers = {
            "Host": urllib.parse.urlsplit(self.public).netloc,
            "X-Forwarded-Proto": urllib.parse.urlsplit(self.public).scheme,
            "Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items()),
        }
        body = None
        if form is not None:
            # Only a browser says where a form came from.
            if origin != "":
                headers["Origin"] = origin or self.public
            body = urllib.parse.urlencode(form).encode()
        request = urllib.request.Request(  # noqa: S310
            self.address + path, body, headers
        )
        try:
            answer = self.opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            answer = error
        with answer:
            for cookie in answer.headers.get_all("Set-Cookie", []):
                self.keep(cookie)
            text = answer.read().decode()
            found = {k.lower(): v for k, v in answer.headers.items()}
            return answer.status, text, found

    def keep(self, cookie: str) -> None:
        pair, *rules = cookie.split("; ")
        name, value = pair.split("=", 1)
        check("HttpOnly" in rules, f"scripts cannot read {name}")
        check("SameSite=Lax" in rules, f"other sites cannot use {name}")
        if self.public.startswith("https"):
            check("Secure" in rules, f"{name} needs https")
            check(name.startswith("__Host-"), f"{name} is for this site only")
        if "Max-Age=0" in rules:
            self.cookies.pop(name, None)
        else:
            self.cookies[name] = value


def check(passed: bool, what: str) -> None:
    if not passed:
        sys.exit(f"FAILED: {what}")
    if what not in seen:
        seen.append(what)
        print(f"ok  {what}")


seen: list[str] = []


def confirm_email(shopper: Browser, log: str) -> None:
    """Find the link that was emailed and open it."""
    for _ in range(20):
        answer = subprocess.run(  # noqa: S603
            shlex.split(log), capture_output=True, text=True, check=True
        )
        # Each new link replaces the one before.
        links = re.findall(
            r"/confirm-email\?key=[\w-]+", answer.stdout + answer.stderr
        )
        if links and shopper.visit(links[-1], {})[0] in {200, 302}:
            return
        time.sleep(0.5)
    check(False, "the emailed link confirms the email")


def buy(shopper: Browser, stranger: Browser, log: str) -> None:
    _, page, _ = shopper.visit("/checkout")
    check("Confirm your email first" in page, "paying needs a real email")
    confirm_email(shopper, log)
    _, page, headers = shopper.visit("/checkout")
    check("This is a test payment" in page, "the checkout opens")
    form = {
        "address": re.search(r'name="address"[^>]*value="(\d+)"', page)[1],
        "delivery": "next-day",
        "total": "1",
    }
    status, page, _ = shopper.visit("/checkout", form)
    check(
        status == 409 and "The total has changed" in page,
        "a made-up price is refused",
    )
    form["total"] = re.search(r'name="total"[^>]*value="(\d+)"', page)[1]
    status, _, answer = shopper.visit("/checkout", form)
    pay = answer.get("location", "")
    check(status == 302 and "/pay/DT-" in pay, "paying opens Paystack")
    site = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(pay))
    rules = headers["content-security-policy"].split("; ")
    allowed = next(r for r in rules if r.startswith("form-action")).split()
    check(site in allowed, "the browser may follow the Pay button there")

    order = "/orders/" + pay.rpartition("/")[2]
    _, page, _ = shopper.visit(order)
    check("Continue to payment" in page, "an unpaid order can be continued")
    status, _, _ = stranger.visit(order)
    check(status == 302, "a stranger cannot open the order")
    status, _, _ = shopper.visit("/paystack", {"event": "x"}, "")
    check(status == 401, "a message without a signature is refused")

    paid = urllib.parse.urlencode({"answer": "pay"}).encode()
    try:
        shopper.opener.open(pay, paid, timeout=30)
    except urllib.error.HTTPError as answer:
        back = urllib.parse.urlsplit(answer.headers["Location"])
    status, _, _ = shopper.visit(f"{back.path}?{back.query}")
    check(status == 302, "coming back settles the order")
    _, page, _ = shopper.visit(order)
    check("your order is paid" in page, "the order is paid")
    _, page, _ = shopper.visit("/basket")
    check("It is empty" in page, "the basket is empty again")
    _, page, _ = shopper.visit("/account")
    check(order in page, "the account lists the order")


def main(address: str, public: str, log: str = "") -> None:
    shopper = Browser(address, public)
    status, page, headers = shopper.visit(TEE)
    check(status == 200 and "Add to basket" in page, "a product opens")
    rules = headers["content-security-policy"]
    number = re.search(r"'nonce-([^']+)'", rules)[1]
    # Facts for search engines sit in a script tag too, but never run.
    scripts = [
        tag for tag in re.findall(r"<script[^>]*>", page) if "json" not in tag
    ]
    check(
        bool(scripts) and all(f'nonce="{number}"' in s for s in scripts),
        "every script written in the page has its one-time number",
    )

    sku = re.search(r'name="sku" value="([^"]+)"', page)[1]
    add = {"intent": "add", "sku": sku}
    status, _, _ = shopper.visit("/basket", add, "https://elsewhere.example")
    check(status == 400, "a form from another site is refused")
    status, _, headers = shopper.visit("/basket", add)
    check(
        (status, headers.get("location")) == (302, "/basket"),
        "a guest can add to the basket without scripts",
    )
    _, page, headers = shopper.visit("/basket")
    check("Tee in Night Bus" in page, "the basket remembers it")
    check(headers["cache-control"] == "no-store", "nobody keeps a copy of it")

    status, _, headers = shopper.visit("/account")
    check(
        (status, headers.get("location")) == (302, "/sign-in?next=%2Faccount"),
        "the account page asks a guest to sign in",
    )
    number = secrets.randbelow(10**9)
    details = {
        "email": f"try-{number}@example.com",
        "password": secrets.token_urlsafe(),
    }
    status, page, _ = shopper.visit("/sign-up", {**details, "password": "x"})
    check(
        status == 422 and "at least 12 characters" in page,
        "a short password is explained",
    )
    status, _, _ = shopper.visit("/sign-up", details)
    check(status == 302, "an account can be created")
    check(len(shopper.cookies) == 1, "the guest cookie is gone")
    _, page, _ = shopper.visit("/basket")
    check("Tee in Night Bus" in page, "the basket came along")
    _, page, _ = shopper.visit("/account")
    check(details["email"] in page, "the account page opens")

    home = {
        "full_name": "Ama Sample",
        "phone": "020 000 0001",
        "street": "12 Kite Lane",
        "area": "Osu",
        "town": "Accra",
        "region": "Greater Accra",
        "digital_address": "",
    }
    status, page, _ = shopper.visit(
        "/account/addresses/new", {**home, "phone": "12"}
    )
    check(
        status == 422 and "12 Kite Lane" in page,
        "a wrong phone number keeps the rest of the form",
    )
    shopper.visit("/account/addresses/new", home)
    _, page, _ = shopper.visit("/account", {"intent": "confirm"})
    check("A new link is on its way" in page, "a new link can be asked for")
    status, _, _ = shopper.visit("/confirm-email?key=wrong", {})
    check(status == 409, "a wrong confirmation link is refused")
    _, page, _ = shopper.visit("/account")
    check("12 Kite Lane" in page, "an address can be saved")
    shopper.visit("/wish-list", {"slug": "mug-night-bus", "intent": "save"})
    _, page, _ = shopper.visit("/wish-list")
    check("Mug in Night Bus" in page, "the wish list remembers a mug")
    if log:
        buy(shopper, Browser(address, public), log)

    before = dict(shopper.cookies)
    shopper.visit("/sign-out", {})
    check(not shopper.cookies, "signing out clears the cookie")
    shopper.cookies = before
    status, _, _ = shopper.visit("/account")
    check(status == 302, "a copied cookie does not work after signing out")

    email = {"email": details["email"]}
    _, page, _ = shopper.visit("/forgot-password", email)
    check("a link is on its way" in page, "a reset link can be asked for")
    _, _, headers = shopper.visit("/reset-password?key=wrong")
    check(
        headers["referrer-policy"] == "no-referrer",
        "a reset link is not passed on",
    )
    status, _, _ = shopper.visit(
        "/reset-password?key=wrong", {"new": "a completely new one"}
    )
    check(status == 409, "a wrong reset link is refused")

    shopper.visit("/sign-in", details)
    password = {"password": details["password"]}
    shopper.visit("/account/delete", password)
    check(not shopper.cookies, "an account can be deleted")
    status, _, _ = shopper.visit("/sign-in", details)
    check(status == 401, "a deleted account cannot sign in")
    print(f"All {len(seen)} checks passed")


if __name__ == "__main__":
    main(*(argument.rstrip("/") for argument in sys.argv[1:]))

"""A stand-in for Paystack, for tests and local work.

    python scripts/fake_paystack.py --webhook URL

It copies the few parts of Paystack that the shop uses: opening, looking
up and refunding a payment, a page to pay on, and signed messages. It
moves no money and knows nothing about cards. To use it, start the API
with these settings:

    PAYSTACK_URL=http://127.0.0.1:8051
    PAYSTACK_SECRET_KEY=sk_test_local
"""

import argparse
import hashlib
import hmac
import html
import json
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread

KEY = "sk_test_local"

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Pretend payment</title>
<body style="font: 18px sans-serif; max-width: 26rem; margin: 3rem auto;
padding: 0 1rem">
<h1>Pretend payment</h1>
<p>This page stands in for Paystack. No money moves.</p>
<p>{reference}<br><strong>GHS {amount:.2f}</strong><br>{email}</p>
<form method="post"><button name="answer" value="pay">Pay</button>
<button name="answer" value="leave">Leave without paying</button></form>
"""


class Paystack(ThreadingHTTPServer):
    """The server, and everything it remembers."""

    daemon_threads = True
    # Many shoppers may knock in the same moment.
    request_queue_size = 256

    def __init__(
        self,
        port: int = 0,
        host: str = "127.0.0.1",
        public: str = "",
        webhook: str = "",
    ) -> None:
        super().__init__((host, port), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.public = public or self.url
        self.webhook = webhook
        self.lock = Lock()
        self.payments: dict[str, dict] = {}
        self.refunds: dict[str, dict] = {}
        self.is_down = False

    def pay(self, reference: str, amount: int | None = None) -> None:
        payment = self.payments[reference]
        payment["status"] = "success"
        if amount:
            payment["amount"] = amount

    def tell(self, event: str, data: dict) -> None:
        """Send a signed message, as Paystack does after a payment."""
        if self.webhook:
            body = json.dumps({"event": event, "data": data}).encode()
            Thread(target=self.post, args=(body,), daemon=True).start()

    def post(self, body: bytes) -> None:
        request = urllib.request.Request(  # noqa: S310
            self.webhook,
            body,
            {
                "Content-Type": "application/json",
                "X-Paystack-Signature": sign(body),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30):  # noqa: S310
                pass
        except OSError as error:
            print(f"The shop did not take a message: {error}")


def sign(body: bytes) -> str:
    return hmac.new(KEY.encode(), body, hashlib.sha512).hexdigest()


class Handler(BaseHTTPRequestHandler):
    server: Paystack

    def log_message(self, *_: object) -> None:
        """Stay quiet."""

    def reply(self, code: int, message: str, data: object = None) -> None:
        answer = {"status": code == 200, "message": message, "data": data}
        self.send(code, json.dumps(answer), "application/json")

    def send(self, code: int, text: str, kind: str, **extra: str) -> None:
        body = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in extra.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def is_refused(self) -> bool:
        if self.server.is_down:
            self.reply(500, "Out of order")
        elif self.headers["Authorization"] != f"Bearer {KEY}":
            self.reply(401, "Invalid key")
        else:
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802 - the name is fixed
        path, _, reference = self.path.rpartition("/")
        payment = self.server.payments.get(reference)
        if path == "/pay" and payment:
            page = PAGE.format(
                reference=html.escape(reference),
                email=html.escape(payment["email"]),
                amount=payment["amount"] / 100,
            )
            self.send(200, page, "text/html")
        elif path == "/transaction/verify":
            if self.is_refused():
                return
            if payment is None:
                self.reply(404, "Transaction reference not found")
            else:
                self.reply(200, "Verification successful", payment)
        else:
            self.reply(404, "Not found")

    def do_POST(self) -> None:  # noqa: N802 - the name is fixed
        size = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(size).decode()
        if self.path.startswith("/pay/"):
            self.leave_page(self.path.rpartition("/")[2], body)
        elif self.is_refused():
            return
        elif self.path == "/transaction/initialize":
            self.open_payment(json.loads(body))
        elif self.path == "/refund":
            self.give_back(json.loads(body))
        else:
            self.reply(404, "Not found")

    def open_payment(self, asked: dict) -> None:
        reference = asked["reference"]
        with self.server.lock:
            if reference in self.server.payments:
                self.reply(400, "Duplicate Transaction Reference")
                return
            self.server.payments[reference] = {
                "reference": reference,
                "status": "abandoned",
                "amount": asked["amount"],
                "currency": asked["currency"],
                "email": asked["email"],
                "callback_url": asked["callback_url"],
            }
        self.reply(
            200,
            "Authorization URL created",
            {
                "authorization_url": f"{self.server.public}/pay/{reference}",
                "access_code": "pretend",
                "reference": reference,
            },
        )

    def leave_page(self, reference: str, body: str) -> None:
        payment = self.server.payments[reference]
        if urllib.parse.parse_qs(body).get("answer") == ["pay"]:
            self.server.pay(reference)
            self.server.tell("charge.success", payment)
        query = urllib.parse.urlencode(
            {"trxref": reference, "reference": reference}
        )
        back = f"{payment['callback_url']}?{query}"
        self.send(302, "", "text/plain", Location=back)

    def give_back(self, asked: dict) -> None:
        payment = self.server.payments.get(asked["transaction"])
        with self.server.lock:
            if asked["reference"] in self.server.refunds:
                self.reply(409, "This refund already exists")
                return
            if not payment or payment["status"] != "success":
                self.reply(400, "Transaction cannot be refunded")
                return
            back = asked["amount"] + sum(
                refund["amount"]
                for refund in self.server.refunds.values()
                if refund["transaction"] == asked["transaction"]
            )
            if back > payment["amount"]:
                self.reply(400, "Refund amount is too large")
                return
            if back == payment["amount"]:
                payment["status"] = "reversed"
            self.server.refunds[asked["reference"]] = asked
        self.reply(200, "Refund has been queued", {"status": "pending"})
        self.server.tell(
            "refund.processed",
            {
                "transaction_reference": asked["transaction"],
                "refund_reference": asked["reference"],
                "amount": asked["amount"],
                "status": "processed",
            },
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="A stand-in for Paystack")
    parser.add_argument("--port", type=int, default=8051)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--public", default="", help="address of its pages")
    parser.add_argument("--webhook", default="http://localhost:5680/paystack")
    asked = parser.parse_args()
    server = Paystack(asked.port, asked.host, asked.public, asked.webhook)
    print(f"The stand-in for Paystack is at {server.public}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

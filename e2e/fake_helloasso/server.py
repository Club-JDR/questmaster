"""A fake HelloAsso API for the E2E stack: no dependency, all state in memory.

It answers what ``core/client/helloasso.py`` calls (token, create and read a checkout
intent) the way HelloAsso's v5 API does, and serves the payment page the member is sent
to: « Payer » pays the intent and returns to its ``returnUrl`` as HelloAsso does
(``?checkoutIntentId=…&code=succeeded&orderId=…``). ``e2e/helloasso.ts`` steers it
through ``/__fake__/``, which HelloAsso has not:

- ``GET /__fake__/state``: the intents (body, state, order id);
- ``POST /__fake__/intents/<id>/refund``: refund a paid intent, as the back office would.

``PUBLIC_URL`` is where the browser reaches it (the API is reached on ``PORT`` by the back).
"""

import html
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, urlsplit

PORT = 8300
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:8103")
INTENT_PATH = re.compile(r"^/v5/organizations/[^/]+/checkout-intents(?:/(\d+))?$")
PAY_PATH = re.compile(r"^/pay/(\d+)$")
REFUND_PATH = re.compile(r"^/__fake__/intents/(\d+)/refund$")


class FakeHelloAsso:
    """The checkout intents and what happened to them."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.intents: dict[int, dict] = {}
        self.next_id = 7_000_000

    def create(self, body: dict) -> dict:
        """Store a checkout intent; HelloAsso's answer."""
        with self.lock:
            self.next_id += 1
            self.intents[self.next_id] = {"body": body, "state": None, "order_id": None}
            return {"id": self.next_id, "redirectUrl": f"{PUBLIC_URL}/pay/{self.next_id}"}

    def read(self, intent_id: int) -> dict | None:
        """The intent as HelloAsso returns it: an ``order`` once paid."""
        intent = self.intents.get(intent_id)
        if intent is None:
            return None
        body = intent["body"]
        answer = {
            "id": intent_id,
            "metadata": body.get("metadata") or {},
            "redirectUrl": f"{PUBLIC_URL}/pay/{intent_id}",
        }
        if intent["state"]:
            answer["order"] = {
                "id": intent["order_id"],
                "payer": body.get("payer") or {},
                "amount": {"total": body.get("totalAmount")},
                "payments": [
                    {"id": intent["order_id"], "state": intent["state"], "amount": body.get("totalAmount")}
                ],
            }
        return answer

    def pay(self, intent_id: int) -> str | None:
        """Pay an intent; the return URL the member is sent back to."""
        with self.lock:
            intent = self.intents.get(intent_id)
            if intent is None:
                return None
            intent["state"] = "Authorized"
            intent["order_id"] = intent_id + 1_000_000
            query = urlencode(
                {"checkoutIntentId": intent_id, "code": "succeeded", "orderId": intent["order_id"]}
            )
            return f"{intent['body']['returnUrl']}?{query}"

    def refund(self, intent_id: int) -> bool:
        """Refund a paid intent."""
        with self.lock:
            intent = self.intents.get(intent_id)
            if intent is None or intent["state"] != "Authorized":
                return False
            intent["state"] = "Refunded"
            return True


FAKE = FakeHelloAsso()

PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>HelloAsso (factice)</title></head>
<body><main><h1>Paiement HelloAsso (factice)</h1>
<p>{item} : {amount} €</p>
<form method="post"><button type="submit">Payer</button></form>
<p><a href="{back}">Retour</a></p></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: object = None, location: str | None = None) -> None:
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_GET(self) -> None:  # noqa: N802 - http.server's name
        path = urlsplit(self.path).path
        if path == "/__fake__/state":
            return self._send(200, {str(k): v for k, v in FAKE.intents.items()})
        if match := INTENT_PATH.match(path):
            intent = FAKE.read(int(match.group(1) or 0))
            return self._send(200, intent) if intent else self._send(404, {"errors": []})
        if match := PAY_PATH.match(path):
            intent = FAKE.intents.get(int(match.group(1)))
            if intent is None:
                return self._send(404)
            body = intent["body"]
            page = PAGE.format(
                item=html.escape(str(body.get("itemName"))),
                amount=f"{body.get('totalAmount', 0) / 100:.2f}",
                back=html.escape(str(body.get("backUrl"))),
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return None
        return self._send(404, {"errors": []})

    def do_POST(self) -> None:  # noqa: N802 - http.server's name
        path = urlsplit(self.path).path
        raw = self._body()
        if path == "/oauth2/token":
            return self._send(200, {"access_token": "e2e", "token_type": "bearer", "expires_in": 1800})
        if INTENT_PATH.match(path):
            return self._send(200, FAKE.create(json.loads(raw or b"{}")))
        if match := PAY_PATH.match(path):
            back = FAKE.pay(int(match.group(1)))
            return self._send(303, location=back) if back else self._send(404)
        if match := REFUND_PATH.match(path):
            return self._send(200, {}) if FAKE.refund(int(match.group(1))) else self._send(409)
        return self._send(404, {"errors": []})

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - http.server's name
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

"""支払い（F5）。

- StripePayments: Stripe Checkout でカードを仮押さえし（capture_method=manual）、承認で確定、差し戻しで取り消す。
  追加の依存を避け、標準ライブラリの urllib で Stripe の API を呼ぶ。
- FakePayments: 手元・テスト用。自前の「テスト用の支払い画面」で仮押さえしたことにする。本番では選べない。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from ..domain.models import Record, new_id, utcnow
from ..domain.ports import Checkout, CheckoutStatus

STRIPE_API = "https://api.stripe.com"


class PaymentError(RuntimeError):
    pass


class StripePayments:
    def __init__(self, secret_key: str, webhook_secret: str = "", api_base: str = STRIPE_API,
                 timeout: float = 20.0):
        if not secret_key:
            raise ValueError("STRIPE_SECRET_KEY を設定してください")
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout

    def _call(self, method: str, path: str, params: Optional[list[tuple[str, str]]] = None,
              idempotency_key: str = "") -> dict:
        data = urllib.parse.urlencode(params or []).encode() if method == "POST" else None
        url = self.api_base + path
        if method == "GET" and params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
            **({"Idempotency-Key": idempotency_key} if idempotency_key else {}),
        })
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                return json.loads(res.read().decode())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            raise PaymentError(f"Stripe が {e.code} を返しました: {detail}") from e
        except urllib.error.URLError as e:
            raise PaymentError(f"Stripe につながりません: {e.reason}") from e

    def create_checkout(self, *, reference: str, amount: int, description: str, email: str,
                        success_url: str, cancel_url: str, expires_at: datetime) -> Checkout:
        # 期限は日付の押さえと同じ時刻にする（Q-28）。Stripe は30分より短い期限を受け付けないため、それより短ければ延ばす
        # （押さえより長くなった分は、戻ったときに空きを確かめ直す）
        expires = max(int(expires_at.timestamp()), int(time.time()) + 30 * 60 + 60)
        params = [
            ("mode", "payment"),
            ("line_items[0][quantity]", "1"),
            ("line_items[0][price_data][currency]", "jpy"),
            ("line_items[0][price_data][unit_amount]", str(int(amount))),
            ("line_items[0][price_data][product_data][name]", description),
            ("payment_intent_data[capture_method]", "manual"),  # 承認まで確定しない（FR-502）
            ("payment_intent_data[metadata][application_id]", reference),
            ("customer_email", email),
            ("client_reference_id", reference),
            ("metadata[application_id]", reference),
            ("success_url", success_url),
            ("cancel_url", cancel_url),
            ("expires_at", str(expires)),
            ("locale", "ja"),
        ]
        body = self._call("POST", "/v1/checkout/sessions", params,
                          idempotency_key=f"checkout-{reference}-{expires}")
        return Checkout(body["id"], body["url"])

    def checkout_status(self, checkout_id: str) -> CheckoutStatus:
        body = self._call("GET", f"/v1/checkout/sessions/{urllib.parse.quote(checkout_id)}",
                          [("expand[]", "payment_intent")])
        intent = body.get("payment_intent") or {}
        if body.get("status") == "complete" and isinstance(intent, dict) \
                and intent.get("status") == "requires_capture":
            return CheckoutStatus(True, intent["id"])
        return CheckoutStatus(False)

    def capture(self, payment_id: str) -> None:
        self._call("POST", f"/v1/payment_intents/{urllib.parse.quote(payment_id)}/capture",
                   idempotency_key=f"capture-{payment_id}")

    def cancel(self, payment_id: str) -> None:
        self._call("POST", f"/v1/payment_intents/{urllib.parse.quote(payment_id)}/cancel",
                   idempotency_key=f"cancel-{payment_id}")

    def parse_webhook(self, payload: bytes, signature: str, tolerance: int = 300,
                      now: Optional[float] = None) -> Optional[dict]:
        """Stripe-Signature を確かめて通知の中身を返す。確かめられなければ None。"""
        if not self.webhook_secret:
            return None
        parts = {}
        for item in (signature or "").split(","):
            k, _, v = item.partition("=")
            parts.setdefault(k.strip(), []).append(v.strip())
        try:
            ts = int(parts.get("t", ["0"])[0])
        except ValueError:
            return None
        if abs((now or time.time()) - ts) > tolerance:
            return None
        expected = hmac.new(self.webhook_secret.encode(), f"{ts}.".encode() + payload,
                            hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected, v) for v in parts.get("v1", [])):
            return None
        return json.loads(payload.decode())


@dataclass
class FakeCheckout(Record):
    id: str
    reference: str
    amount: int
    description: str
    email: str
    success_url: str
    cancel_url: str
    state: str = "open"          # open / authorized / captured / canceled
    payment_id: str = ""
    created_at: datetime = field(default_factory=utcnow)


class FakePayments:
    """手元・テスト用。checkout_url は自前の「テスト用の支払い画面」を指す。"""

    def __init__(self, repo, checkout_url: str = "/pay/fake/{id}"):
        self.repo = repo
        self.checkout_url = checkout_url

    def create_checkout(self, *, reference, amount, description, email, success_url,
                        cancel_url, expires_at) -> Checkout:
        co = FakeCheckout(id="fake_cs_" + new_id(), reference=reference, amount=amount,
                          description=description, email=email, success_url=success_url,
                          cancel_url=cancel_url)
        self.repo.save(co)
        return Checkout(co.id, self.checkout_url.format(id=co.id))

    def get(self, checkout_id: str) -> Optional[FakeCheckout]:
        return self.repo.get(checkout_id)

    def authorize(self, checkout_id: str) -> FakeCheckout:
        co = self.repo.get(checkout_id)
        if co is None:
            raise PaymentError("支払い画面が見つかりません")
        if co.state == "open":
            co.state, co.payment_id = "authorized", "fake_pi_" + new_id()
            self.repo.save(co)
        return co

    def checkout_status(self, checkout_id: str) -> CheckoutStatus:
        co = self.repo.get(checkout_id)
        if co is None or co.state == "open":
            return CheckoutStatus(False)
        return CheckoutStatus(True, co.payment_id)

    def _by_payment(self, payment_id: str) -> FakeCheckout:
        co = next((c for c in self.repo.list() if c.payment_id == payment_id), None)
        if co is None:
            raise PaymentError("支払いが見つかりません")
        return co

    def capture(self, payment_id: str) -> None:
        co = self._by_payment(payment_id)
        if co.state != "authorized":
            raise PaymentError(f"確定できない状態です: {co.state}")
        co.state = "captured"
        self.repo.save(co)

    def cancel(self, payment_id: str) -> None:
        co = self._by_payment(payment_id)
        if co.state == "captured":
            raise PaymentError("確定済みの支払いは取り消せません（返金で扱う）")
        co.state = "canceled"
        self.repo.save(co)

    def state_of(self, reference: str) -> Optional[str]:
        mine = [c for c in self.repo.list() if c.reference == reference]
        return max(mine, key=lambda c: c.created_at).state if mine else None

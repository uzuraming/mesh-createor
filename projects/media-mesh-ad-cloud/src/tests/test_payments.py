"""Stripe の呼び方の試験。手元に立てた偽の Stripe（HTTP サーバー）に向けて呼ぶ。標準ライブラリのみ。"""
import json
import threading
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

from mmcloud.adapters.payments import PaymentError, StripePayments


class FakeStripe(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *a):
        pass

    def _reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(n).decode())
        self.calls.append(("POST", self.path, form, dict(self.headers)))
        if self.path == "/v1/checkout/sessions":
            return self._reply(200, {"id": "cs_test_1", "url": "https://checkout.example/cs_test_1"})
        if self.path.endswith("/capture") and "pi_bad" in self.path:
            return self._reply(400, {"error": {"message": "already captured"}})
        return self._reply(200, {"id": self.path.split("/")[3], "status": "ok"})

    def do_GET(self):
        self.calls.append(("GET", self.path, {}, dict(self.headers)))
        if self.path.startswith("/v1/checkout/sessions/cs_done"):
            return self._reply(200, {"status": "complete",
                                     "payment_intent": {"id": "pi_1", "status": "requires_capture"}})
        return self._reply(200, {"status": "open", "payment_intent": None})


class StripePaymentsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeStripe)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        FakeStripe.calls.clear()
        self.p = StripePayments("sk_test_x", api_base=self.base, timeout=5)

    def test_checkout_is_manual_capture_in_yen(self):
        soon = datetime.now(timezone.utc) + timedelta(minutes=5)
        co = self.p.create_checkout(reference="app1", amount=1000, description="お祝い 1日",
                                    email="a@example.com", success_url="http://x/ok",
                                    cancel_url="http://x/ng", expires_at=soon)
        self.assertEqual((co.id, co.url), ("cs_test_1", "https://checkout.example/cs_test_1"))
        _, _, form, headers = FakeStripe.calls[0]
        self.assertEqual(form["payment_intent_data[capture_method]"], ["manual"])
        self.assertEqual(form["line_items[0][price_data][currency]"], ["jpy"])
        self.assertEqual(form["line_items[0][price_data][unit_amount]"], ["1000"])
        self.assertEqual(form["client_reference_id"], ["app1"])
        self.assertEqual(headers["Authorization"], "Bearer sk_test_x")
        self.assertTrue(headers["Idempotency-Key"].startswith("checkout-app1-"))
        # Stripe は30分未満の期限を断るため、31分以上先へ延ばす
        self.assertGreaterEqual(int(form["expires_at"][0]),
                                int(datetime.now(timezone.utc).timestamp()) + 30 * 60)

    def test_status(self):
        st = self.p.checkout_status("cs_done")
        self.assertTrue(st.authorized)
        self.assertEqual(st.payment_id, "pi_1")
        self.assertFalse(self.p.checkout_status("cs_open").authorized)
        self.assertIn("expand%5B%5D=payment_intent", FakeStripe.calls[0][1])

    def test_capture_and_cancel(self):
        self.p.capture("pi_1")
        self.p.cancel("pi_2")
        self.assertEqual([c[1] for c in FakeStripe.calls],
                         ["/v1/payment_intents/pi_1/capture", "/v1/payment_intents/pi_2/cancel"])
        with self.assertRaises(PaymentError):
            self.p.capture("pi_bad")

    def test_unreachable(self):
        p = StripePayments("sk_test_x", api_base="http://127.0.0.1:9", timeout=2)
        with self.assertRaises(PaymentError):
            p.checkout_status("cs_x")

    def test_needs_key(self):
        with self.assertRaises(ValueError):
            StripePayments("")


if __name__ == "__main__":
    unittest.main()

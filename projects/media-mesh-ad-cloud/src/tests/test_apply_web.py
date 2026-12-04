"""QR 申込の画面の試験。Flask が要る（無ければ飛ばす）。支払いは「テスト用の支払い画面」（fake）を使う。"""
import hashlib
import hmac
import json
import os
import re
import tempfile
import time
import unittest
from datetime import date, timedelta

try:
    import flask  # noqa: F401
    from mmcloud.web.app import create_app
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False

from mmcloud.adapters.memory import FakeRenderer
from mmcloud.domain.models import APP_APPROVED, APP_REJECTED, APP_WAITING

CSRF = re.compile(r'name="csrf" value="([^"]+)"')


@unittest.skipUnless(HAVE_FLASK, "Flask が要る")
class ApplyWebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = {"MMCLOUD_DEV_ADMIN": "admin@example.com", "MMCLOUD_DATA_DIR": self.tmp.name,
               "MMCLOUD_TASK_TOKEN": "t0ken", "MMCLOUD_PAYMENT": "fake"}
        self._old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        from mmcloud.config import build_services
        self.s = build_services()
        self.s.design.renderer = FakeRenderer()
        self.app = create_app(self.s)
        self.admin = self.app.test_client()
        self.token = self._make_panel_with_qr()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    @staticmethod
    def csrf(client, path):
        r = client.get(path)
        return CSRF.search(r.get_data(as_text=True)).group(1)

    def _make_panel_with_qr(self):
        t = self.csrf(self.admin, "/login")
        self.admin.post("/login", data={"csrf": t, "email": "admin@example.com"})
        self.admin.post("/sites", data={"csrf": t, "name": "商店街"})
        site = self.s.site_repo.list()[0]
        self.admin.post("/panels/new", data={
            "csrf": t, "name": "1号 駅前", "site_id": site.id, "address": "札幌", "latitude": "43",
            "longitude": "141", "width": "135", "height": "70", "orientation": "北",
            "lit_from": "07:00", "lit_until": "22:00"})
        self.panel = self.s.panels.panels.list()[0]
        self.admin_csrf = t
        r = self.admin.post(f"/panels/{self.panel.id}/qr", data={"csrf": t})
        self.assertEqual(r.status_code, 302)
        return self.s.panels.panels.get(self.panel.id).qr_token

    def _apply_until_checkout(self, client):
        r = client.get(f"/q/{self.token}")
        self.assertEqual(r.status_code, 302)
        start = r.location
        t = self.csrf(client, start)
        r = client.post(start, data={"csrf": t, "plan": "personal", "message": "結婚おめでとう"})
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:500])
        app_id = r.location.split("/")[2]
        r = client.post(f"/apply/{app_id}/design", data={"csrf": t, "chosen": "0"})
        self.assertEqual(r.status_code, 302)
        page = client.get(f"/apply/{app_id}/date").get_data(as_text=True)
        first = re.search(r'name="start_date" value="([0-9-]+)"(?![^>]*disabled)', page).group(1)
        r = client.post(f"/apply/{app_id}/date", data={"csrf": t, "start_date": first})
        self.assertEqual(r.status_code, 302)
        r = client.post(f"/apply/{app_id}/confirm", data={
            "csrf": t, "email": "hanako@example.com",
            "agree_rules": "1", "agree_law": "1", "agree_refund": "1"})
        self.assertEqual(r.status_code, 303)
        return app_id, t, r.location

    def test_qr_page_and_images(self):
        self.assertIn(self.token, self.admin.get(f"/panels/{self.panel.id}/qr").get_data(as_text=True))
        svg = self.admin.get(f"/panels/{self.panel.id}/qr.svg")
        self.assertEqual(svg.mimetype, "image/svg+xml")
        png = self.admin.get(f"/panels/{self.panel.id}/qr.png?download=1")
        self.assertTrue(png.data.startswith(b"\x89PNG"))
        self.assertIn("attachment", png.headers["Content-Disposition"])
        self.assertEqual(self.app.test_client().get(f"/panels/{self.panel.id}/qr.png").status_code, 302)

    def test_unknown_or_reissued_qr_is_404(self):
        self.assertEqual(self.app.test_client().get("/q/nope").status_code, 404)
        old = self.token
        self.admin.post(f"/panels/{self.panel.id}/qr", data={"csrf": self.admin_csrf, "reissue": "1"})
        self.assertEqual(self.app.test_client().get(f"/q/{old}").status_code, 404)

    def test_full_flow_with_fake_payment_and_approve(self):
        c = self.app.test_client()
        app_id, t, pay_url = self._apply_until_checkout(c)
        self.assertTrue(pay_url.startswith("/pay/fake/"))
        r = c.post(pay_url, data={"csrf": t})
        self.assertEqual(r.status_code, 302)
        r = c.get(r.location)  # /apply/<id>/paid → 状態の画面へ
        self.assertEqual(r.status_code, 302)
        status = c.get(r.location).get_data(as_text=True)
        self.assertIn(APP_WAITING, status)
        self.assertEqual(self.s.apps.get(app_id).status, APP_WAITING)

        listing = self.admin.get("/applications").get_data(as_text=True)
        self.assertIn("1,000円", listing)
        self.assertIn(f"/applications/{app_id}", listing)
        self.assertEqual(self.admin.get(f"/applications/{app_id}").status_code, 200)
        self.assertEqual(self.admin.get(f"/applications/{app_id}/preview.png").mimetype, "image/png")
        r = self.admin.post(f"/applications/{app_id}/approve", data={"csrf": self.admin_csrf})
        self.assertEqual(r.status_code, 302)
        a = self.s.apps.get(app_id)
        self.assertEqual(a.status, APP_APPROVED)
        self.assertTrue(a.display_id)
        self.assertEqual(self.s.payments.state_of(app_id), "captured")

    def test_competitor_check_shown_to_admin(self):
        site = self.s.site_repo.list()[0]
        r = self.admin.post(f"/sites/{site.id}", data={"csrf": self.admin_csrf, "competitors": "バーガー太郎、ドラッグ花子"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.s.site_repo.get(site.id).competitors, "バーガー太郎\nドラッグ花子")
        self.assertIn("バーガー太郎、ドラッグ花子", self.admin.get("/sites").get_data(as_text=True))
        c = self.app.test_client()
        start = c.get(f"/q/{self.token}").location
        t = self.csrf(c, start)
        r = c.post(start, data={"csrf": t, "plan": "notice", "kind": "セール", "shop_name": "山田商店",
                                "message": "バーガー太郎より安い", "address_or_url": "札幌"})
        app_id = r.location.split("/")[2]
        c.post(f"/apply/{app_id}/design", data={"csrf": t, "chosen": "0"})
        page = c.get(f"/apply/{app_id}/date").get_data(as_text=True)
        first = re.search(r'name="start_date" value="([0-9-]+)"(?![^>]*disabled)', page).group(1)
        c.post(f"/apply/{app_id}/date", data={"csrf": t, "start_date": first})
        pay = c.post(f"/apply/{app_id}/confirm", data={"csrf": t, "email": "a@example.com", "agree_rules": "1",
                                                       "agree_law": "1", "agree_refund": "1"}).location
        c.post(pay, data={"csrf": t})
        c.get(f"/apply/{app_id}/paid")
        self.assertIn("指摘 1件", self.admin.get("/applications").get_data(as_text=True))
        show = self.admin.get(f"/applications/{app_id}").get_data(as_text=True)
        self.assertIn("競合", show)
        self.assertIn("バーガー太郎", show)

    def test_personal_plan_kind(self):
        c = self.app.test_client()
        start = c.get(f"/q/{self.token}").location
        t = self.csrf(c, start)
        r = c.post(start, data={"csrf": t, "plan": "personal", "personal_kind": "その他", "message": "発表会"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.s.apps.get(r.location.split("/")[2]).request.kind, "その他")
        r = c.post(start, data={"csrf": t, "plan": "personal", "personal_kind": "企業広告", "message": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn('id="m-personal_kind"', r.get_data(as_text=True))

    def test_reject_needs_reason_and_cancels(self):
        c = self.app.test_client()
        app_id, t, pay_url = self._apply_until_checkout(c)
        c.post(pay_url, data={"csrf": t})
        c.get(f"/apply/{app_id}/paid")
        self.admin.post(f"/applications/{app_id}/reject", data={"csrf": self.admin_csrf, "reason": ""})
        self.assertEqual(self.s.apps.get(app_id).status, APP_WAITING)
        from mmcloud.domain.applications import REJECT_REASONS
        self.admin.post(f"/applications/{app_id}/reject",
                        data={"csrf": self.admin_csrf, "reason": REJECT_REASONS[0]})
        self.assertEqual(self.s.apps.get(app_id).status, APP_REJECTED)
        self.assertEqual(self.s.payments.state_of(app_id), "canceled")

    def test_other_browser_cannot_see_application(self):
        app_id, _, _ = self._apply_until_checkout(self.app.test_client())
        other = self.app.test_client()
        for path in (f"/apply/{app_id}", f"/apply/{app_id}/design", f"/apply/{app_id}/preview/0.png"):
            self.assertEqual(other.get(path).status_code, 404, path)

    def test_public_post_needs_csrf(self):
        c = self.app.test_client()
        c.get(f"/q/{self.token}")
        r = c.post(f"/apply/p/{self.token}", data={"plan": "personal", "message": "おめでとう"})
        self.assertEqual(r.status_code, 400)

    def test_admin_pages_need_login(self):
        c = self.app.test_client()
        for path in ("/applications", f"/panels/{self.panel.id}/qr"):
            self.assertEqual(c.get(path).status_code, 302, path)

    def test_daily_task_needs_token(self):
        c = self.app.test_client()
        self.assertEqual(c.post("/tasks/daily").status_code, 403)
        self.assertEqual(c.post("/tasks/daily", headers={"X-Task-Token": "t0ken"}).status_code, 200)

    def test_webhook_unavailable_with_fake(self):
        self.assertEqual(self.app.test_client().post("/webhooks/stripe", data=b"{}").status_code, 404)

    def test_legal_pages(self):
        c = self.app.test_client()
        for sec in ("rules", "law", "refund"):
            self.assertEqual(c.get(f"/legal/{sec}").status_code, 200, sec)
        self.assertEqual(c.get("/legal/other").status_code, 404)


@unittest.skipUnless(HAVE_FLASK, "Flask が要る")
class StripeWebhookWebTest(unittest.TestCase):
    """Stripe の通知は署名を確かめてから受け付ける。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from mmcloud.adapters.payments import StripePayments
        from mmcloud.config import build_services
        env = {"MMCLOUD_DEV_ADMIN": "admin@example.com", "MMCLOUD_DATA_DIR": self.tmp.name}
        self._old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.s = build_services()
        self.s.payments = StripePayments("sk_test_x", webhook_secret="whsec_test")
        self.s.apps.payments = self.s.payments
        self.c = create_app(self.s).test_client()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def sign(self, body, secret="whsec_test", ts=None):
        ts = ts or int(time.time())
        sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        return f"t={ts},v1={sig}"

    def test_signature(self):
        body = json.dumps({"type": "ping"}).encode()
        self.assertEqual(self.c.post("/webhooks/stripe", data=body,
                                     headers={"Stripe-Signature": self.sign(body)}).status_code, 200)
        self.assertEqual(self.c.post("/webhooks/stripe", data=body,
                                     headers={"Stripe-Signature": self.sign(body, "wrong")}).status_code, 400)
        old = int(time.time()) - 3600
        self.assertEqual(self.c.post("/webhooks/stripe", data=body,
                                     headers={"Stripe-Signature": self.sign(body, ts=old)}).status_code, 400)

    def test_unknown_application_is_ignored(self):
        body = json.dumps({"type": "checkout.session.completed",
                           "data": {"object": {"metadata": {"application_id": "nope"}}}}).encode()
        self.assertEqual(self.c.post("/webhooks/stripe", data=body,
                                     headers={"Stripe-Signature": self.sign(body)}).status_code, 200)


if __name__ == "__main__":
    unittest.main()

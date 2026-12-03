"""管理画面の試験。Flask が要る（無ければ飛ばす）。外のサービスは使わない。"""
import os
import re
import tempfile
import unittest

try:
    import flask  # noqa: F401
    from mmcloud.web.app import create_app
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False

from mmcloud.adapters.memory import FakeRenderer


@unittest.skipUnless(HAVE_FLASK, "Flask が要る")
class WebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = {"MMCLOUD_DEV_ADMIN": "admin@example.com", "MMCLOUD_DATA_DIR": self.tmp.name,
               "MMCLOUD_TASK_TOKEN": "t0ken"}
        self._old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        from mmcloud.config import build_services
        services = build_services()
        services.design.renderer = FakeRenderer()  # ffmpeg を使わない
        self.s = services
        self.app = create_app(services)
        self.c = self.app.test_client()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def csrf(self, path="/login"):
        return re.search(r'name="csrf" value="([^"]+)"', self.c.get(path).get_data(as_text=True)).group(1)

    def login(self):
        t = self.csrf()
        self.c.post("/login", data={"csrf": t, "email": "admin@example.com"})
        return t

    def test_requires_login(self):
        for path in ("/panels", "/designs/new", "/displays", "/users", "/audit"):
            r = self.c.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertIn("/login", r.location)

    def test_unknown_email_cannot_login(self):
        t = self.csrf()
        self.c.post("/login", data={"csrf": t, "email": "nobody@example.com"})
        self.assertEqual(self.c.get("/panels").status_code, 302)

    def test_post_without_csrf_rejected(self):
        self.login()
        self.assertEqual(self.c.post("/sites", data={"name": "x"}).status_code, 400)

    def test_flow_site_panel_design_export(self):
        t = self.login()
        self.assertEqual(self.c.post("/sites", data={"csrf": t, "name": "商店街"}).status_code, 302)
        site = self.s.site_repo.list()[0]
        r = self.c.post("/panels/new", data={
            "csrf": t, "name": "1号", "site_id": site.id, "address": "札幌", "latitude": "43",
            "longitude": "141", "width": "135", "height": "70", "orientation": "北",
            "lit_from": "07:00", "lit_until": "22:00"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("1号", self.c.get("/panels").get_data(as_text=True))
        r = self.c.post("/designs/new", data={"csrf": t, "kind": "セール", "message": "冬のセール",
                                              "shop_name": "山田商店", "address_or_url": "札幌"})
        self.assertEqual(r.status_code, 302)
        draft_url = r.location
        self.assertEqual(self.c.get(draft_url).status_code, 200)
        did = draft_url.rsplit("/", 1)[1]
        panel = self.s.panels.panels.list()[0]
        r = self.c.post(f"/designs/{did}/edit/0", data={
            "csrf": t, "line1": "本日限り", "line2": "半額", "band": "札幌", "template": "snow",
            "fg": "#ffffff", "bg": "#000000", "seconds": "10", "panel_ids": [panel.id]})
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True))
        page = self.c.get(r.location).get_data(as_text=True)
        files = re.findall(r'href="(/files/[^"]+)"', page)
        self.assertEqual(len(files), 2)
        self.assertEqual(self.c.get(files[0].replace("&amp;", "&")).status_code, 200)

    def test_bad_edit_shows_errors(self):
        t = self.login()
        r = self.c.post("/designs/new", data={"csrf": t, "kind": "セール", "message": "m",
                                              "shop_name": "s", "address_or_url": "a"})
        did = r.location.rsplit("/", 1)[1]
        r = self.c.post(f"/designs/{did}/edit/0", data={
            "csrf": t, "line1": "七文字の一行目", "band": "a", "template": "snow",
            "fg": "#ffffff", "bg": "#000000", "seconds": "10"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("6文字以内", r.get_data(as_text=True))

    def test_files_outside_displays_forbidden(self):
        self.login()
        self.assertEqual(self.c.get("/files/../secret").status_code, 404)
        self.assertEqual(self.c.get("/files/other/x.png").status_code, 404)

    def test_task_requires_token(self):
        self.assertEqual(self.c.post("/tasks/check-silent").status_code, 403)
        r = self.c.post("/tasks/check-silent", headers={"X-Task-Token": "t0ken"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"newly_silent": []})

    def test_production_refuses_emulators(self):
        from mmcloud.config import ConfigError, build_services
        env = {"MMCLOUD_ENV": "production", "MMCLOUD_STORE": "gcp", "MMCLOUD_AI": "gemini",
               "MMCLOUD_AUTH": "firebase", "MMCLOUD_MAIL": "sendgrid", "MMCLOUD_SECRET_KEY": "x" * 40,
               "FIRESTORE_EMULATOR_HOST": "emulators:8080"}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            with self.assertRaises(ConfigError) as cm:
                build_services()
            self.assertIn("FIRESTORE_EMULATOR_HOST", str(cm.exception))
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_production_refuses_dev_settings(self):
        from mmcloud.config import ConfigError, build_services
        os.environ["MMCLOUD_ENV"] = "production"
        try:
            with self.assertRaises(ConfigError):
                build_services()
        finally:
            os.environ.pop("MMCLOUD_ENV")


if __name__ == "__main__":
    unittest.main()

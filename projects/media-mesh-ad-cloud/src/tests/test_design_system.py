"""ZIGEN デザインシステムの取り込みの試験。"""
import json
import unittest
from pathlib import Path

from mmcloud.web.static.zigen.build_tokens import build

ZIGEN = Path(__file__).resolve().parent.parent / "mmcloud" / "web" / "static" / "zigen"

try:
    import flask  # noqa: F401
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False


class TokensTest(unittest.TestCase):
    def test_tokens_css_is_built_from_tokens_json(self):
        data = json.loads((ZIGEN / "tokens.json").read_text(encoding="utf-8"))
        self.assertEqual((ZIGEN / "tokens.css").read_text(encoding="utf-8"), build(data),
                         "tokens.json を変えたら build_tokens.py で tokens.css を作り直す")

    def test_every_variable_the_bundle_uses_is_defined(self):
        import re
        css = (ZIGEN / "tokens.css").read_text(encoding="utf-8")
        defined = set(re.findall(r"--([a-z0-9-]+):", css))
        used = set(re.findall(r"var\(--([a-z0-9-]+)", (ZIGEN / "bundle.css").read_text(encoding="utf-8")))
        self.assertEqual(used - defined - {"zg-fill"}, set())


@unittest.skipUnless(HAVE_FLASK, "Flask が要る")
class StatusMacroTest(unittest.TestCase):
    def render(self, text):
        from flask import Flask, render_template_string
        app = Flask("t", template_folder=str(ZIGEN.parent.parent / "templates"))
        with app.app_context():
            return render_template_string('{% from "_macros.html" import status %}{{ status(t) }}', t=text)

    def test_status_has_icon_and_words_not_only_color(self):
        silent = self.render("連絡なし")
        self.assertIn("zg-object-status--negative", silent)
        self.assertIn('data-zg-icon="x-circle"', silent)
        self.assertIn("連絡なし", silent)
        self.assertIn("zg-object-status--positive", self.render("正常"))
        never = self.render("未接続")
        self.assertNotIn("--negative", never)
        self.assertIn("未接続", never)

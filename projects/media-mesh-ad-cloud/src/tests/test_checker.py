"""AI の確認（FR-601）の試験。Gemini は呼ばず、返ってきた JSON の読み方と手元用の代わりを確かめる。"""
import json
import types
import unittest

from mmcloud.adapters.gemini import GeminiChecker
from mmcloud.adapters.memory import FakeChecker
from mmcloud.domain.models import DesignRequest, Proposal


def _req(message, shop=""):
    return DesignRequest(kind="セール", message=message, shop_name=shop, address_or_url="札幌")


class StubClient:
    model = "stub"

    def __init__(self, reply):
        self.prompts = []
        self._types = types.SimpleNamespace(GenerateContentConfig=lambda **kw: kw)
        outer = self

        class Models:
            def generate_content(self, model, contents, config):
                outer.prompts.append(contents)
                return types.SimpleNamespace(text=json.dumps(reply, ensure_ascii=False))
        self._client = types.SimpleNamespace(models=Models())


class GeminiCheckerTest(unittest.TestCase):
    def test_keeps_only_known_categories_and_passes_competitors(self):
        client = StubClient([{"category": "競合", "detail": "バーガー太郎の宣伝"},
                             {"category": "天気", "detail": "知らない項目"}])
        found = GeminiChecker(client).check(plan="notice", request=_req("新メニュー"),
                                            proposal=Proposal("新作", "登場", "札幌", "snow", "#ffffff", "#000000"),
                                            competitors="バーガー太郎\nドラッグ花子")
        self.assertEqual([(f.category, f.detail) for f in found], [("競合", "バーガー太郎の宣伝")])
        self.assertIn("バーガー太郎 / ドラッグ花子", client.prompts[0])

    def test_empty_reply(self):
        self.assertEqual(GeminiChecker(StubClient([])).check(
            plan="personal", request=_req("おめでとう"), proposal=None, competitors=""), [])


class FakeCheckerTest(unittest.TestCase):
    def test_rules(self):
        c = FakeChecker()
        cats = lambda msg, comp="": [f.category for f in c.check(plan="notice", request=_req(msg),
                                                                  proposal=None, competitors=comp)]
        self.assertEqual(cats("冬のセール"), [])
        self.assertEqual(cats("バカ安い"), ["悪口"])
        self.assertEqual(cats("電話 011-123-4567"), ["個人情報"])
        self.assertEqual(cats("バーガー太郎より安い", "バーガー太郎"), ["競合"])


if __name__ == "__main__":
    unittest.main()

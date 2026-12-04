"""Vertex AI の Gemini で表示案を作る（F2）。

短い文を JSON で返させるだけ。文字数の決まりはドメイン側でも検査し、守らない案は採用しない。
"""
from __future__ import annotations

import json
from typing import Iterable

from ..domain.models import CHECK_CATEGORIES, PLAN_PERSONAL, CheckFinding, DesignRequest, Proposal
from ..domain.text_rules import LINE1_MAX, LINE2_MAX

PROMPT = """あなたは商店街の LED パネル（ドット数が少ない電光表示）の文案担当です。
次の依頼から、方向の違う表示案を{count}つ作ってください。

決まり:
- line1 は{line1_max}文字以内、line2 は{line2_max}文字以内（全角・半角とも1文字と数える）
- 遠くから一瞬で読める短い言葉にする。記号や絵文字は使わない
- 他人の名前（依頼者の店名を除く）、個人情報、悪口、性的な内容、政治・宗教の主張は入れない
- template は次から選ぶ: {templates}
- fg（文字色）と bg（背景色）は #rrggbb。暗い背景に明るい文字にする
- direction はその案の狙いを15文字以内で書く

依頼:
- 種類: {kind}
- 伝えたいこと: {message}
- 店名: {shop_name}
- 期間: {period}
"""

SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "line1": {"type": "STRING"},
            "line2": {"type": "STRING"},
            "template": {"type": "STRING"},
            "fg": {"type": "STRING"},
            "bg": {"type": "STRING"},
            "direction": {"type": "STRING"},
        },
        "required": ["line1", "line2", "template", "fg", "bg", "direction"],
    },
}


class GeminiClient:
    def __init__(self, project: str, location: str, model: str, timeout_seconds: float = 25.0):
        from google import genai  # 依存は本番だけで使う
        from google.genai import types

        self._types = types
        self._client = genai.Client(
            vertexai=True, project=project, location=location,
            http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )
        self.model = model

    def propose(self, request: DesignRequest, count: int,
                templates: Iterable[str]) -> list[Proposal]:
        prompt = PROMPT.format(
            count=count, line1_max=LINE1_MAX, line2_max=LINE2_MAX,
            templates=", ".join(templates), kind=request.kind, message=request.message,
            shop_name=request.shop_name or "（なし）", period=request.period or "（なし）",
        )
        response = self._client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self._types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=SCHEMA,
                temperature=0.9,
                max_output_tokens=1024,
            ),
        )
        items = json.loads(response.text or "[]")
        return [Proposal(line1=str(i.get("line1", "")), line2=str(i.get("line2", "")),
                         band=request.address_or_url, template=str(i.get("template", "")),
                         fg=str(i.get("fg", "")), bg=str(i.get("bg", "")),
                         direction=str(i.get("direction", "")), source="ai")
                for i in items if isinstance(i, dict)]


CHECK_PROMPT = """あなたは商店街の LED パネルに出す申込の内容を確かめる担当です。
次の申込に、下の項目に当たる点があれば挙げてください。なければ空の配列を返してください。
決めるのは人なので、迷うものは挙げてかまいません。挙げるときは detail に、どの言葉がなぜ気になるかを40文字以内で書いてください。

項目: {categories}
- 他人の名前: 依頼者の店名を除く、実在の人や店の名前。{personal_note}
- 個人情報: 住所、電話番号、メールアドレス、フルネームなど個人を特定できるもの
- 競合: 次の店・業種（このパネルの設置先が競合として扱うもの）を宣伝している、またはそれに当たる店の告知である
  競合として扱う店・業種: {competitors}

申込:
- 種類: {kind}
- 伝えたいこと: {message}
- 店名: {shop_name}
- 下の帯: {band}
- 表示する文: {lines}
"""

CHECK_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {"category": {"type": "STRING", "enum": list(CHECK_CATEGORIES)},
                       "detail": {"type": "STRING"}},
        "required": ["category", "detail"],
    },
}


class GeminiChecker:
    """申込の内容を Gemini で確かめる（FR-601）。結果は参考で、決めるのは ZIGEN（FR-602）。"""

    def __init__(self, client: GeminiClient):
        self._client = client

    def check(self, *, plan, request: DesignRequest, proposal, competitors: str) -> list[CheckFinding]:
        prompt = CHECK_PROMPT.format(
            categories="、".join(CHECK_CATEGORIES),
            personal_note=("個人のお祝いなどで、相手の下の名前や愛称だけのものは挙げない（仮の扱い）"
                           if plan == PLAN_PERSONAL else ""),
            competitors=" / ".join(c for c in (competitors or "").splitlines() if c) or "（なし）",
            kind=request.kind, message=request.message, shop_name=request.shop_name or "（なし）",
            band=request.address_or_url or "（なし）",
            lines=f"{proposal.line1} {proposal.line2}" if proposal else "（なし）",
        )
        c = self._client
        response = c._client.models.generate_content(
            model=c.model, contents=prompt,
            config=c._types.GenerateContentConfig(
                response_mime_type="application/json", response_schema=CHECK_SCHEMA,
                temperature=0.0, max_output_tokens=512),
        )
        items = json.loads(response.text or "[]")
        return [CheckFinding(str(i.get("category", "")), str(i.get("detail", ""))[:80])
                for i in items if isinstance(i, dict) and i.get("category") in CHECK_CATEGORIES]

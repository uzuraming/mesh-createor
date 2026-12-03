"""表示文の決まり（FR-202）。1行目6文字以内、2行目7文字以内、下の帯に住所かURL。

文字数は「見た目の1文字＝1」で数える。全角・半角を区別しない。
結合文字（濁点の分解形など）は NFC で正規化してから数える。
"""
from __future__ import annotations

import re
import unicodedata

LINE1_MAX = 6
LINE2_MAX = 7
BAND_MAX = 80

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", (text or "").strip())


def length(text: str) -> int:
    return len(normalize(text))


def check_lines(line1: str, line2: str, band: str) -> dict[str, str]:
    """問題があれば {項目: 理由} を返す。空なら合格。"""
    errors: dict[str, str] = {}
    for name, value, limit, required in (
        ("line1", line1, LINE1_MAX, True),
        ("line2", line2, LINE2_MAX, False),
        ("band", band, BAND_MAX, True),
    ):
        value = normalize(value)
        if required and not value:
            errors[name] = "入力してください"
        elif length(value) > limit:
            errors[name] = f"{limit}文字以内にしてください（今は{length(value)}文字）"
        elif "\n" in value or "\r" in value:
            errors[name] = "改行は使えません"
    return errors


def check_color(value: str) -> bool:
    return bool(_COLOR.match(value or ""))


def truncate(text: str, limit: int) -> str:
    return normalize(text)[:limit]

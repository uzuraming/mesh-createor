"""絵柄の型（FR-203）。

組み込みの11種に加えて、ディレクトリに JSON を置くと型を追加できる（コード変更なし）。

追加の型の JSON 例（templates/sakura.json）:
    {"id": "sakura", "label": "桜", "bg": "#2a0a1a", "fg": "#ffd6e7",
     "kinds": ["季節", "行事"], "image": "sakura.png"}
image は同じディレクトリの PNG。パネルのドット数に合わせて縮小して背景に敷く。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class TemplateDef:
    id: str
    label: str
    bg: str
    fg: str
    kinds: tuple[str, ...] = ()
    image: Optional[str] = None  # 追加の型で使う背景画像の絶対パス
    builtin: bool = True


BUILTIN_TEMPLATES: tuple[TemplateDef, ...] = (
    TemplateDef("snow", "雪景色", "#0b1d3a", "#ffffff", ("季節", "行事")),
    TemplateDef("tree", "ツリー", "#08240f", "#ffe066", ("季節", "行事", "セール")),
    TemplateDef("price_tag", "値札", "#3a0000", "#ffee00", ("セール", "新商品")),
    TemplateDef("storefront", "店先", "#1a1a1a", "#ffffff", ("開店", "新商品", "セール")),
    TemplateDef("cup", "カップ", "#2b1608", "#ffe8c7", ("新商品", "開店", "季節")),
    TemplateDef("travel", "旅行", "#002a4a", "#ffffff", ("企業広告", "季節")),
    TemplateDef("phone", "スマホ", "#101028", "#7fe7ff", ("企業広告", "新商品")),
    TemplateDef("car", "車", "#141414", "#ffffff", ("企業広告",)),
    TemplateDef("house", "家", "#10261a", "#ffffff", ("企業広告",)),
    TemplateDef("festival", "祭り", "#2a0505", "#ffd200", ("行事", "季節")),
    TemplateDef("celebration", "お祝い", "#2a0a24", "#ffffff", ("お祝い", "開店")),
)


@dataclass
class TemplateCatalog:
    templates: dict[str, TemplateDef] = field(default_factory=dict)

    @classmethod
    def load(cls, extra_dir: Optional[str] = None) -> "TemplateCatalog":
        catalog = cls({t.id: t for t in BUILTIN_TEMPLATES})
        if extra_dir and os.path.isdir(extra_dir):
            for name in sorted(os.listdir(extra_dir)):
                if name.endswith(".json"):
                    catalog._load_file(os.path.join(extra_dir, name))
        return catalog

    def _load_file(self, path: str) -> None:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        image = data.get("image")
        if image:
            image = os.path.join(os.path.dirname(path), image)
        t = TemplateDef(
            id=data["id"], label=data.get("label", data["id"]),
            bg=data.get("bg", "#000000"), fg=data.get("fg", "#ffffff"),
            kinds=tuple(data.get("kinds", ())), image=image, builtin=False,
        )
        self.templates[t.id] = t

    def get(self, template_id: str) -> Optional[TemplateDef]:
        return self.templates.get(template_id)

    def ids(self) -> list[str]:
        return list(self.templates)

    def all(self) -> list[TemplateDef]:
        return list(self.templates.values())

    def for_kind(self, kind: str) -> list[TemplateDef]:
        """種類に合う型（合うものがなければ全部）。"""
        matched = [t for t in self.templates.values() if kind in t.kinds]
        return matched or self.all()

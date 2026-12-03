"""tokens.json（ZIGEN デザインシステム）から tokens.css を作る。

    python3 mmcloud/web/static/zigen/build_tokens.py

テーマは <html data-theme="dark|light">。指定がなければダーク（ZIGEN の基本）。
tokens.json・bundle.css・bundle.js はデザインシステムから写したもので、手で直さない。
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent


def build(tokens: dict) -> str:
    themed: dict[str, dict[str, str]] = {"dark": {}, "light": {}}
    common: dict[str, str] = {}
    for t in tokens["color"]["tokens"]:
        for theme in themed:
            themed[theme][t["name"]] = t["value"][theme]
    for t in tokens["shadow"]["tokens"]:
        for theme in themed:
            themed[theme][t["name"]] = t["value"][theme]
    for group in ("spacing", "radius", "size"):
        for t in tokens[group]["tokens"]:
            common[t["name"]] = t["value"]
    for name, family in tokens["type"]["families"].items():
        common[f"font-{name}"] = family

    def block(selector: str, values: dict[str, str]) -> str:
        body = "\n".join(f"  --{k}: {v};" for k, v in values.items())
        return f"{selector} {{\n{body}\n}}\n"

    return ("/* tokens.json から build_tokens.py で生成。手で直さない */\n"
            + block(":root", common)
            + block(':root, [data-theme="dark"]', themed["dark"])
            + block('[data-theme="light"]', themed["light"])
            + ':root { color-scheme: dark; }\n[data-theme="light"] { color-scheme: light; }\n')


if __name__ == "__main__":
    data = json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))
    (HERE / "tokens.css").write_text(build(data), encoding="utf-8")

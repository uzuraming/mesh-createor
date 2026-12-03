"""パネルのドット数に合わせた書き出し（FR-205, FR-207）。Pillow と ffmpeg を使う。

LED のドットにそのまま載るよう、文字はアンチエイリアスなし（1ドット単位）で描く。
配置:
    ┌──────────────┐
    │   1行目（6字）  │  文字領域の上 55%
    │   2行目（7字）  │  文字領域の下 45%
    ├──────────────┤
    │ 住所かURL（帯）  │  高さの約18%。入りきらなければ動画では横に流す
    └──────────────┘

動画の符号化は libx264。ドット数が奇数（例 135×70）だと yuv420p で書けないため yuv444p にする。
既存製品（media_processing.py）が読める形式と一致しているかは、既存製品のソースで確認が要る。
環境変数 MMCLOUD_VIDEO_PIX_FMT で固定できる。
"""
from __future__ import annotations

import io
import logging
import os
import random
import shutil
import subprocess
import tempfile
from functools import lru_cache
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageSequence

log = logging.getLogger(__name__)

DEFAULT_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)


def find_font(explicit: Optional[str] = None) -> str:
    for path in ((explicit,) if explicit else ()) + DEFAULT_FONT_CANDIDATES:
        if path and os.path.exists(path):
            return path
    raise RuntimeError("日本語フォントが見つかりません。MMCLOUD_FONT で指定してください")


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


@lru_cache(maxsize=256)
def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


# ---- 絵柄（型）ごとの背景 ----------------------------------------------------
# 各関数は (draw, w, h, t, fg, bg) を受け取り、文字の邪魔にならない淡さで描く。
# t は秒。動画では t を進めて少し動かす。

def _motif_snow(d, w, h, t, fg, bg):
    rng = random.Random(1)
    c = _mix(bg, (255, 255, 255), 0.55)
    for _ in range(max(6, w * h // 70)):
        x, y0, v = rng.randrange(w), rng.randrange(h), rng.uniform(4, 10)
        d.point((x, int(y0 + t * v) % h), fill=c)


def _motif_tree(d, w, h, t, fg, bg):
    green = _mix(bg, (40, 200, 90), 0.5)
    cx, top, base = w - max(6, w // 10), max(1, h // 12), int(h * 0.8)
    half = max(3, (base - top) // 3)
    d.polygon([(cx, top), (cx - half, base), (cx + half, base)], fill=green)
    d.point((cx, top), fill=_mix(bg, (255, 230, 80), 0.9))
    rng = random.Random(2)
    for i in range(6):
        y = rng.randrange(top + 2, base)
        span = int(half * (y - top) / max(1, base - top))
        on = (int(t * 2) + i) % 2 == 0
        d.point((cx + rng.randint(-span, span), y), fill=(255, 80, 80) if on else green)


def _motif_price_tag(d, w, h, t, fg, bg):
    c = _mix(bg, (255, 220, 0), 0.4)
    x0, y0 = w - max(10, w // 5), max(1, h // 10)
    d.polygon([(x0, y0 + 3), (x0 + 3, y0), (w - 2, y0), (w - 2, y0 + h // 3), (x0 + 3, y0 + h // 3),
               (x0, y0 + h // 3 - 3)], fill=c)
    d.point((x0 + 3, y0 + h // 6), fill=bg)


def _motif_storefront(d, w, h, t, fg, bg):
    a, b = _mix(bg, (220, 40, 40), 0.5), _mix(bg, (255, 255, 255), 0.35)
    stripe = max(2, w // 16)
    for i, x in enumerate(range(0, w, stripe)):
        d.rectangle([x, 0, x + stripe - 1, max(1, h // 14)], fill=a if i % 2 == 0 else b)


def _motif_cup(d, w, h, t, fg, bg):
    c = _mix(bg, (255, 240, 220), 0.45)
    s = max(6, h // 5)
    x0, y0 = w - s - max(3, s // 2), int(h * 0.45)
    d.rectangle([x0, y0, x0 + s, y0 + s], fill=c)
    d.rectangle([x0 + s, y0 + s // 4, x0 + s + max(1, s // 4), y0 + s // 2], outline=c)
    steam = _mix(bg, (255, 255, 255), 0.3)
    for i in range(3):
        d.point((x0 + 2 + i * (s // 3), y0 - 2 - int(t * 3 + i) % 4), fill=steam)


def _motif_travel(d, w, h, t, fg, bg):
    c = _mix(bg, (255, 255, 255), 0.4)
    x = int(w - (t * 12) % (w + 12))
    y = max(2, h // 8)
    d.polygon([(x, y), (x + 8, y - 1), (x + 10, y), (x + 8, y + 1)], fill=c)
    d.line([(x + 4, y - 3), (x + 6, y + 3)], fill=c)


def _motif_phone(d, w, h, t, fg, bg):
    c = _mix(bg, (120, 220, 255), 0.45)
    pw, ph = max(5, w // 10), max(9, int(h * 0.55))
    x0, y0 = w - pw - 3, (h - ph) // 3
    d.rectangle([x0, y0, x0 + pw, y0 + ph], outline=c)
    if int(t * 2) % 2 == 0:
        d.rectangle([x0 + 2, y0 + 2, x0 + pw - 2, y0 + ph - 3], fill=_mix(bg, c, 0.4))


def _motif_car(d, w, h, t, fg, bg):
    c = _mix(bg, (255, 255, 255), 0.35)
    cw, ch = max(12, w // 6), max(4, h // 12)
    x0, y0 = w - cw - 2, int(h * 0.7)
    d.rectangle([x0, y0, x0 + cw, y0 + ch], fill=c)
    d.rectangle([x0 + cw // 4, y0 - ch, x0 + cw * 3 // 4, y0], fill=c)
    for wx in (x0 + 2, x0 + cw - 3):
        d.ellipse([wx - 1, y0 + ch - 1, wx + 2, y0 + ch + 2], fill=_mix(bg, (0, 0, 0), 0.5))


def _motif_house(d, w, h, t, fg, bg):
    c = _mix(bg, (255, 255, 255), 0.35)
    s = max(8, h // 3)
    x0, y0 = w - s - 3, int(h * 0.75) - s
    d.polygon([(x0 + s // 2, y0), (x0, y0 + s // 2), (x0 + s, y0 + s // 2)], fill=c)
    d.rectangle([x0 + 1, y0 + s // 2, x0 + s - 1, y0 + s], outline=c)


def _motif_festival(d, w, h, t, fg, bg):
    gap = max(8, w // 8)
    d.line([(0, 1), (w, 1)], fill=_mix(bg, (255, 255, 255), 0.2))
    for i, x in enumerate(range(gap // 2, w, gap)):
        glow = 0.55 if (int(t * 3) + i) % 3 else 0.8
        d.ellipse([x - 2, 2, x + 2, 6], fill=_mix(bg, (255, 90, 40), glow))


def _motif_celebration(d, w, h, t, fg, bg):
    rng = random.Random(3)
    colors = [(255, 80, 120), (255, 220, 60), (80, 200, 255), (120, 255, 120)]
    for _ in range(max(8, w * h // 90)):
        x, y0, v = rng.randrange(w), rng.randrange(h), rng.uniform(3, 8)
        d.point((x, int(y0 + t * v) % h), fill=_mix(bg, rng.choice(colors), 0.6))


MOTIFS: dict[str, Callable] = {
    "snow": _motif_snow, "tree": _motif_tree, "price_tag": _motif_price_tag,
    "storefront": _motif_storefront, "cup": _motif_cup, "travel": _motif_travel,
    "phone": _motif_phone, "car": _motif_car, "house": _motif_house,
    "festival": _motif_festival, "celebration": _motif_celebration,
}


class PillowRenderer:
    def __init__(self, font_path: Optional[str] = None, ffmpeg: str = "ffmpeg", fps: int = 15,
                 scroll_px_per_second: float = 20.0, pix_fmt: Optional[str] = None):
        self.font_path = find_font(font_path)
        self.ffmpeg = shutil.which(ffmpeg) or ffmpeg
        self.fps = fps
        self.scroll_speed = scroll_px_per_second
        self.pix_fmt = pix_fmt

    # ---- 配置 --------------------------------------------------------------
    @staticmethod
    def layout(width: int, height: int, has_line2: bool) -> dict[str, tuple[int, int]]:
        band_h = max(7, round(height * 0.18))
        text_h = height - band_h
        if has_line2:
            l1 = round(text_h * 0.55)
            return {"line1": (0, l1), "line2": (l1, text_h - l1), "band": (text_h, band_h)}
        return {"line1": (0, text_h), "band": (text_h, band_h)}

    def fit_font(self, text: str, max_w: int, max_h: int) -> ImageFont.FreeTypeFont:
        """入りきる一番大きい大きさのフォント。"""
        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        for size in range(max(6, max_h + 2), 5, -1):
            font = _font(self.font_path, size)
            l, t, r, b = probe.textbbox((0, 0), text, font=font)
            if r - l <= max_w and b - t <= max_h:
                return font
        return _font(self.font_path, 6)

    # ---- 描画 --------------------------------------------------------------
    def _background(self, template, width, height, t) -> Image.Image:
        bg = _rgb(template.bg) if template else (0, 0, 0)
        img = Image.new("RGB", (width, height), bg)
        if template is not None and template.image and os.path.exists(template.image):
            src = Image.open(template.image).convert("RGB")
            img = ImageOps.fit(src, (width, height), Image.Resampling.LANCZOS)
            img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), 0.45)
        elif template is not None and template.id in MOTIFS:
            draw = ImageDraw.Draw(img)
            MOTIFS[template.id](draw, width, height, t, _rgb(template.fg), bg)
        return img

    def _frame(self, proposal, template, width, height, t: float,
               band_offset: Optional[int]) -> Image.Image:
        fg, bg = _rgb(proposal.fg), _rgb(proposal.bg)
        if template is not None:
            template = _with_colors(template, proposal.bg)
        img = self._background(template, width, height, t)
        draw = ImageDraw.Draw(img)
        draw.fontmode = "1"  # アンチエイリアスなし（ドットにそのまま載せる）
        outline = _mix(bg, (0, 0, 0), 0.6)
        areas = self.layout(width, height, bool(proposal.line2))
        for key in ("line1", "line2"):
            if key not in areas:
                continue
            text = getattr(proposal, key)
            top, area_h = areas[key]
            font = self.fit_font(text, width - 2, area_h)
            l, tt, r, b = draw.textbbox((0, 0), text, font=font)
            x = (width - (r - l)) // 2 - l
            y = top + (area_h - (b - tt)) // 2 - tt
            stroke = 1 if font.size >= 10 else 0
            draw.text((x, y), text, font=font, fill=fg, stroke_width=stroke, stroke_fill=outline)
        # 帯
        top, band_h = areas["band"]
        draw.rectangle([0, top, width - 1, height - 1], fill=_mix(bg, (0, 0, 0), 0.65))
        font = self.fit_font("Ag住", width, band_h - 1)  # 高さ基準で決める
        l, tt, r, b = draw.textbbox((0, 0), proposal.band, font=font)
        text_w = r - l
        y = top + (band_h - (b - tt)) // 2 - tt
        if text_w <= width - 2:
            x = (width - text_w) // 2 - l
        elif band_offset is None:
            x = 1 - l  # 静止画は先頭から見せる
        else:
            x = width - band_offset - l
        draw.text((x, y), proposal.band, font=font, fill=fg)
        return img

    def band_scroll_length(self, proposal, width, height) -> int:
        areas = self.layout(width, height, bool(proposal.line2))
        font = self.fit_font("Ag住", width, areas["band"][1] - 1)
        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        l, _, r, _ = probe.textbbox((0, 0), proposal.band, font=font)
        return (r - l) if (r - l) > width - 2 else 0

    def render_still(self, proposal, template, width: int, height: int) -> bytes:
        img = self._frame(proposal, template, width, height, 0.0, None)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def render_video(self, proposal, template, width: int, height: int, seconds: int) -> bytes:
        scroll = self.band_scroll_length(proposal, width, height)
        frames = int(seconds * self.fps)

        def gen():
            for i in range(frames):
                t = i / self.fps
                offset = int(t * self.scroll_speed) % (scroll + width) if scroll else None
                yield self._frame(proposal, template, width, height, t, offset).tobytes()

        return self._encode_frames(gen(), width, height)

    # ---- 持ち込み素材（FR-207） ---------------------------------------------
    def convert_upload(self, data: bytes, filename: str, width: int, height: int,
                       seconds: int) -> tuple[bytes, bytes]:
        ext = os.path.splitext(filename)[1].lower()
        if ext in (".mp4", ".mov", ".webm"):
            return self._convert_video(data, ext, width, height, seconds)
        src = Image.open(io.BytesIO(data))
        first = next(ImageSequence.Iterator(src)).convert("RGB")
        img = ImageOps.pad(first, (width, height), Image.Resampling.LANCZOS, color=(0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        raw = img.tobytes()
        mp4 = self._encode_frames((raw for _ in range(int(seconds * self.fps))), width, height)
        return buf.getvalue(), mp4

    def _convert_video(self, data, ext, width, height, seconds):
        vf = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=area,"
              f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,fps={self.fps}")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in" + ext)
            out = os.path.join(tmp, "out.mp4")
            png = os.path.join(tmp, "out.png")
            with open(src, "wb") as f:
                f.write(data)
            self._run([self.ffmpeg, "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src,
                       "-t", str(seconds), "-vf", vf, "-an", *self._codec_args(width, height),
                       out])
            self._run([self.ffmpeg, "-y", "-loglevel", "error", "-i", out, "-frames:v", "1",
                       png])
            with open(out, "rb") as f1, open(png, "rb") as f2:
                return f2.read(), f1.read()

    # ---- 符号化 ------------------------------------------------------------
    def _codec_args(self, width, height) -> list[str]:
        pix_fmt = self.pix_fmt or ("yuv420p" if width % 2 == 0 and height % 2 == 0 else "yuv444p")
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", pix_fmt,
                "-movflags", "+faststart"]

    def _encode_frames(self, frames, width, height) -> bytes:
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out.mp4")
            cmd = [self.ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", f"{width}x{height}", "-r", str(self.fps), "-i", "-",
                   *self._codec_args(width, height), out]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                for frame in frames:
                    proc.stdin.write(frame)
                proc.stdin.close()
            except BrokenPipeError:
                pass
            err = proc.stderr.read()
            if proc.wait() != 0:
                raise RuntimeError(f"動画の書き出しに失敗しました: {err.decode(errors='replace')}")
            with open(out, "rb") as f:
                return f.read()

    @staticmethod
    def _run(cmd):
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg が失敗しました: {res.stderr.decode(errors='replace')}")


def _with_colors(template, bg: str):
    """画面で背景色を変えたら、絵柄もその色で描く。"""
    from dataclasses import replace
    return replace(template, bg=bg)

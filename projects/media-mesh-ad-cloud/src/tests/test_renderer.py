"""書き出しの試験。Pillow と ffmpeg が要る（無ければ飛ばす）。"""
import io
import shutil
import subprocess
import tempfile
import unittest

try:
    from PIL import Image
    from mmcloud.adapters.renderer import PillowRenderer, find_font
    find_font()
    HAVE_DEPS = shutil.which("ffmpeg") is not None
except (ImportError, RuntimeError):  # Pillow か日本語フォントが無い環境
    HAVE_DEPS = False

from mmcloud.domain.models import Proposal
from mmcloud.domain.templates import TemplateCatalog


def probe(mp4: bytes) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        f.write(mp4)
        f.flush()
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,codec_name,pix_fmt:format=duration",
                              "-of", "default=nw=1", f.name], capture_output=True, text=True)
    return dict(line.split("=", 1) for line in out.stdout.split())


@unittest.skipUnless(HAVE_DEPS, "Pillow、ffmpeg、日本語フォントが要る")
class RendererTest(unittest.TestCase):
    def setUp(self):
        self.r = PillowRenderer()
        self.catalog = TemplateCatalog.load()
        self.p = Proposal(line1="大売出し", line2="冬の特価", band="札幌市中央区南1条西1丁目",
                          template="snow", fg="#ffffff", bg="#0b1d3a")

    def test_still_matches_panel_dots_for_every_template(self):
        for t in self.catalog.all():
            for w, h in ((135, 70), (75, 75), (192, 96)):
                img = Image.open(io.BytesIO(self.r.render_still(self.p, t, w, h)))
                self.assertEqual(img.size, (w, h), t.id)

    def test_text_is_not_antialiased(self):
        """文字は1ドット単位（中間色が出ない）。背景が無地の型で確かめる。"""
        from dataclasses import replace
        plain = replace(self.catalog.get("snow"), id="plain")
        p = replace(self.p, fg="#ffffff", bg="#000000", band="x")
        img = Image.open(io.BytesIO(self.r.render_still(p, plain, 135, 70))).convert("RGB")
        text_area = img.crop((0, 0, 135, 50))
        colors = {c for _, c in text_area.getcolors(10000)}
        # 文字色・背景色・縁取り色（背景を暗くした色）だけ
        self.assertLessEqual(len(colors), 3, colors)

    def test_video_odd_size(self):
        info = probe(self.r.render_video(self.p, self.catalog.get("snow"), 135, 70, 3))
        self.assertEqual((info["width"], info["height"]), ("135", "70"))
        self.assertEqual(info["codec_name"], "h264")
        self.assertEqual(info["pix_fmt"], "yuv444p")
        self.assertAlmostEqual(float(info["duration"]), 3.0, delta=0.2)

    def test_video_even_size_uses_yuv420p(self):
        info = probe(self.r.render_video(self.p, self.catalog.get("tree"), 96, 48, 2))
        self.assertEqual(info["pix_fmt"], "yuv420p")

    def test_long_band_scrolls_in_video(self):
        self.assertGreater(self.r.band_scroll_length(self.p, 75, 75), 0)
        short = Proposal(line1="祝", line2="", band="札幌", template="snow", fg="#ffffff",
                         bg="#000000")
        self.assertEqual(self.r.band_scroll_length(short, 135, 70), 0)

    def test_upload_image_letterboxed(self):
        buf = io.BytesIO()
        Image.new("RGB", (400, 100), (255, 0, 0)).save(buf, "PNG")
        png, mp4 = self.r.convert_upload(buf.getvalue(), "ad.png", 75, 75, 3)
        img = Image.open(io.BytesIO(png)).convert("RGB")
        self.assertEqual(img.size, (75, 75))
        self.assertEqual(img.getpixel((37, 0)), (0, 0, 0))     # 上の余白は黒
        self.assertEqual(img.getpixel((37, 37))[0] > 200, True)  # 真ん中は元の赤
        self.assertEqual(probe(mp4)["width"], "75")

    def test_upload_video_converted(self):
        src = self.r.render_video(self.p, self.catalog.get("snow"), 320, 180, 2)
        png, mp4 = self.r.convert_upload(src, "ad.mp4", 135, 70, 4)
        info = probe(mp4)
        self.assertEqual((info["width"], info["height"]), ("135", "70"))
        self.assertAlmostEqual(float(info["duration"]), 4.0, delta=0.2)  # 短い素材は繰り返す
        self.assertEqual(Image.open(io.BytesIO(png)).size, (135, 70))


if __name__ == "__main__":
    unittest.main()

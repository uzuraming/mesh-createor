"""AI の表示づくり（F2）と表示物の登録（FR-1201）。

- FR-201 入力（種類、伝えたいこと、店名、住所かURL、期間）
- FR-202 方向の違う案を3つ。文字数の決まりを守らない AI の出力は採用しない
- FR-203 絵柄は型から選ぶ
- FR-204 AI が失敗・時間切れなら、型だけで作る案を出す
- FR-205 選んだ案をパネルのドット数に合わせて mp4 と png に書き出す
- FR-206 文字・色・絵柄を画面で直す
- FR-207 企業広告の持ち込み画像・動画を変換する
- FR-208 作り直し回数に上限
"""
from __future__ import annotations

import concurrent.futures
import logging
import os
from typing import Iterable, Optional

from . import text_rules
from .errors import LimitReached, NotFound, ValidationError
from .models import (KINDS, ROLE_ZIGEN, DesignDraft, DesignRequest, Display, Panel,
                     PERSONAL_KINDS, Proposal, Rendition, User, category_for_kind,
                     new_id)
from .ports import AiClient, BlobStore, Clock, Renderer, Repository
from .templates import TemplateCatalog, TemplateDef
from .users import Auditor, require_role

log = logging.getLogger(__name__)

# 型だけで作る案の文言（FR-204）。{shop} は店名、{msg} は伝えたいことに置き換える。
FALLBACK_PHRASES: dict[str, list[tuple[str, str, str]]] = {
    "セール":   [("大売出し", "{shop}", "店名を前に出す"), ("セール中", "{msg}", "伝えたいことを短く"),
               ("お買い得", "今だけ価格", "お得感を出す")],
    "新商品":   [("新発売", "{shop}", "店名を前に出す"), ("新登場", "{msg}", "伝えたいことを短く"),
               ("新商品", "ぜひお試しを", "試してもらう")],
    "開店":     [("祝開店", "{shop}", "店名を前に出す"), ("オープン", "{msg}", "伝えたいことを短く"),
               ("新規開店", "ご来店を", "来店を誘う")],
    "行事":     [("開催中", "{shop}", "主催を前に出す"), ("イベント", "{msg}", "伝えたいことを短く"),
               ("みんなで", "楽しもう", "参加を誘う")],
    "季節":     [("季節の便り", "{shop}", "店名を前に出す"), ("この季節", "{msg}", "伝えたいことを短く"),
               ("ほっと一息", "ご来店を", "季節感を出す")],
    "お祝い":   [("おめでとう", "{msg}", "伝えたいことを短く"), ("祝", "おめでとう", "まっすぐ祝う"),
               ("ハッピー", "{shop}", "名前を前に出す")],
    "その他":   [("お知らせ", "{msg}", "伝えたいことを短く"), ("みなさまへ", "{msg}", "呼びかける"),
               ("ご案内", "{msg}", "案内として")],
    "企業広告": [("{shop}", "{msg}", "社名を前に出す"), ("ご案内", "{shop}", "案内として"),
               ("注目", "{msg}", "伝えたいことを短く")],
}

UPLOAD_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mov", ".webm"}
# 持ち込み素材の上限。原本では未定（Q-20）。仮置き
UPLOAD_MAX_BYTES = 50 * 1024 * 1024
SECONDS_RANGE = (3, 60)


def _fill(template: str, request: DesignRequest, limit: int) -> str:
    text = template.format(shop=text_rules.normalize(request.shop_name),
                           msg=text_rules.normalize(request.message))
    return text_rules.truncate(text, limit)


class DesignService:
    def __init__(self, *, drafts: Repository[DesignDraft], displays: Repository[Display],
                 panels: Repository[Panel], catalog: TemplateCatalog, ai: AiClient,
                 renderer: Renderer, blobs: BlobStore, auditor: Auditor, clock: Clock,
                 ai_timeout_seconds: float = 30.0, max_regenerations: int = 5,
                 proposal_count: int = 3):
        self.drafts = drafts
        self.displays = displays
        self.panels = panels
        self.catalog = catalog
        self.ai = ai
        self.renderer = renderer
        self.blobs = blobs
        self.auditor = auditor
        self.clock = clock
        self.ai_timeout = ai_timeout_seconds  # NFR-03
        self.max_regenerations = max_regenerations  # FR-208。上限は未定（Q-19）
        self.proposal_count = proposal_count
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    # ---- 入力 --------------------------------------------------------------
    def validate_request(self, data: dict, kinds: Iterable[str] = KINDS) -> DesignRequest:
        req = DesignRequest(
            kind=str(data.get("kind", "")).strip(),
            message=text_rules.normalize(str(data.get("message", ""))),
            shop_name=text_rules.normalize(str(data.get("shop_name", ""))),
            address_or_url=text_rules.normalize(str(data.get("address_or_url", ""))),
            period=text_rules.normalize(str(data.get("period", ""))),
        )
        errors = {}
        if req.kind not in tuple(kinds):
            errors["kind"] = "種類を選んでください"
        if not req.message:
            errors["message"] = "伝えたいことを入れてください"
        elif len(req.message) > 200:
            errors["message"] = "200文字以内にしてください"
        if not req.shop_name and req.kind not in PERSONAL_KINDS:
            errors["shop_name"] = "店名を入れてください"
        if not req.address_or_url:
            errors["address_or_url"] = "住所かURLを入れてください"
        elif len(req.address_or_url) > text_rules.BAND_MAX:
            errors["address_or_url"] = f"{text_rules.BAND_MAX}文字以内にしてください"
        if errors:
            raise ValidationError(errors)
        return req

    # ---- 案づくり ----------------------------------------------------------
    def start(self, actor: User, data: dict) -> DesignDraft:
        require_role(actor, ROLE_ZIGEN)
        request = self.validate_request(data)
        proposals, failed = self._generate(request)
        draft = DesignDraft(id=new_id(), created_by=actor.id, request=request,
                            proposals=proposals, ai_failed=failed, created_at=self.clock.now())
        self.drafts.save(draft)
        return draft

    def regenerate(self, actor: User, draft_id: str) -> DesignDraft:
        require_role(actor, ROLE_ZIGEN)
        draft = self.get_draft(draft_id)
        if draft.regenerations >= self.max_regenerations:
            raise LimitReached(f"作り直しは{self.max_regenerations}回までです")
        draft.proposals, draft.ai_failed = self._generate(draft.request)
        draft.regenerations += 1
        self.drafts.save(draft)
        return draft

    def remaining_regenerations(self, draft: DesignDraft) -> int:
        return max(0, self.max_regenerations - draft.regenerations)

    def get_draft(self, draft_id: str) -> DesignDraft:
        draft = self.drafts.get(draft_id)
        if draft is None:
            raise NotFound("案が見つかりません")
        return draft

    def propose(self, request: DesignRequest) -> tuple[list[Proposal], bool]:
        """案を作る（ログインなしの QR 申込からも使う）。(案, AI がうまくいかなかったか)"""
        return self._generate(request)

    def _generate(self, request: DesignRequest) -> tuple[list[Proposal], bool]:
        """AI の案のうち決まりを守ったものを使い、足りない分を型だけの案で埋める。"""
        candidates = self.catalog.for_kind(request.kind)
        accepted: list[Proposal] = []
        failed = False
        try:
            future = self._pool.submit(self.ai.propose, request, self.proposal_count,
                                       [t.id for t in candidates])
            raw = future.result(timeout=self.ai_timeout)
        except concurrent.futures.TimeoutError:
            log.warning("AI の応答が %s 秒を超えたため、型だけの案を出します", self.ai_timeout)
            raw, failed = [], True
        except Exception:  # AI 側の失敗は型だけの案で吸収する（FR-204）
            log.exception("AI の案づくりに失敗したため、型だけの案を出します")
            raw, failed = [], True
        seen = set()
        for p in raw:
            clean = self._sanitize_ai(p, request, candidates)
            if clean is None or (clean.line1, clean.line2) in seen:
                continue
            seen.add((clean.line1, clean.line2))
            accepted.append(clean)
            if len(accepted) == self.proposal_count:
                break
        if len(accepted) < self.proposal_count:
            if raw:
                failed = True  # AI が決まりを守らなかった案があった
            for p in self.fallback_proposals(request):
                if len(accepted) == self.proposal_count:
                    break
                if (p.line1, p.line2) not in seen:
                    seen.add((p.line1, p.line2))
                    accepted.append(p)
        return accepted, failed

    def _sanitize_ai(self, p: Proposal, request: DesignRequest,
                     candidates: list[TemplateDef]) -> Optional[Proposal]:
        line1, line2 = text_rules.normalize(p.line1), text_rules.normalize(p.line2)
        band = text_rules.normalize(p.band) or request.address_or_url
        if text_rules.check_lines(line1, line2, band):
            return None  # 決まりを守らない出力は採用しない（FR-202）
        template = self.catalog.get(p.template) or candidates[0]
        fg = p.fg if text_rules.check_color(p.fg) else template.fg
        bg = p.bg if text_rules.check_color(p.bg) else template.bg
        return Proposal(line1=line1, line2=line2, band=band, template=template.id, fg=fg, bg=bg,
                        direction=text_rules.truncate(p.direction, 40), source="ai")

    def fallback_proposals(self, request: DesignRequest) -> list[Proposal]:
        """型だけで作る案（FR-204）。AI を使わないので必ず作れる。"""
        candidates = self.catalog.for_kind(request.kind)
        out = []
        for i, (l1, l2, direction) in enumerate(FALLBACK_PHRASES[request.kind]):
            line1 = _fill(l1, request, text_rules.LINE1_MAX) or "お知らせ"
            line2 = _fill(l2, request, text_rules.LINE2_MAX)
            t = candidates[i % len(candidates)]
            out.append(Proposal(line1=line1, line2=line2, band=request.address_or_url,
                                template=t.id, fg=t.fg, bg=t.bg, direction=direction,
                                source="fallback"))
        return out

    # ---- 画面での手直し（FR-206） -------------------------------------------
    def edit(self, draft: DesignDraft, index: int, data: dict) -> Proposal:
        if not 0 <= index < len(draft.proposals):
            raise ValidationError({"index": "案を選んでください"})
        base = draft.proposals[index]
        p = Proposal(
            line1=text_rules.normalize(data.get("line1", base.line1)),
            line2=text_rules.normalize(data.get("line2", base.line2)),
            band=text_rules.normalize(data.get("band", base.band)),
            template=data.get("template", base.template),
            fg=data.get("fg", base.fg), bg=data.get("bg", base.bg),
            direction=base.direction, source=base.source,
        )
        errors = text_rules.check_lines(p.line1, p.line2, p.band)
        if self.catalog.get(p.template) is None:
            errors["template"] = "絵柄を選んでください"
        for key in ("fg", "bg"):
            if not text_rules.check_color(getattr(p, key)):
                errors[key] = "色は #rrggbb で入れてください"
        if errors:
            raise ValidationError(errors)
        return p

    def preview(self, proposal: Proposal, width: int, height: int) -> bytes:
        return self.renderer.render_still(proposal, self.catalog.get(proposal.template),
                                          width, height)

    # ---- 書き出し（FR-205, FR-207） -----------------------------------------
    def _target_sizes(self, panel_ids: Iterable[str]) -> list[tuple[int, int]]:
        sizes = []
        for pid in panel_ids:
            panel = self.panels.get(pid)
            if panel is None:
                raise ValidationError({"panel_ids": "パネルが見つかりません"})
            if (panel.width, panel.height) not in sizes:
                sizes.append((panel.width, panel.height))
        if not sizes:
            raise ValidationError({"panel_ids": "書き出すパネルを1つ以上選んでください"})
        return sizes

    @staticmethod
    def _check_seconds(seconds: int) -> int:
        lo, hi = SECONDS_RANGE
        try:
            seconds = int(seconds)
        except (TypeError, ValueError):
            seconds = 0
        if not lo <= seconds <= hi:
            raise ValidationError({"seconds": f"{lo}〜{hi}秒で入れてください"})
        return seconds

    def _store(self, display_id: str, width: int, height: int, png: bytes,
               mp4: bytes) -> Rendition:
        base = f"displays/{display_id}/{width}x{height}"
        self.blobs.put(base + ".png", png, "image/png")
        self.blobs.put(base + ".mp4", mp4, "video/mp4")
        return Rendition(width=width, height=height, video_path=base + ".mp4",
                         image_path=base + ".png")

    def export(self, actor: User, draft_id: str, index: int, edits: dict,
               panel_ids: list[str], seconds: int = 10) -> Display:
        require_role(actor, ROLE_ZIGEN)
        draft = self.get_draft(draft_id)
        proposal = self.edit(draft, index, edits)
        seconds = self._check_seconds(seconds)
        sizes = self._target_sizes(panel_ids)
        return self.render_display(actor.id, draft.request, proposal, sizes, seconds)

    def render_display(self, actor_id: str, request: DesignRequest, proposal: Proposal,
                       sizes: list[tuple[int, int]], seconds: int, **audit_detail) -> Display:
        """案を表示物にして書き出す。権限の確認は呼ぶ側で済ませておく。"""
        template = self.catalog.get(proposal.template)
        display = Display(
            id=new_id(), created_by=actor_id, kind=request.kind,
            category=category_for_kind(request.kind),
            title=f"{proposal.line1} {proposal.line2}".strip(), source=proposal.source,
            request=request, proposal=proposal, seconds=seconds,
            created_at=self.clock.now(),
        )
        for w, h in sizes:
            png = self.renderer.render_still(proposal, template, w, h)
            mp4 = self.renderer.render_video(proposal, template, w, h, seconds)
            display.renditions.append(self._store(display.id, w, h, png, mp4))
        self.displays.save(display)
        self.auditor.record(actor_id, "display.create", "display", display.id,
                            kind=display.kind, category=display.category,
                            sizes=[f"{w}x{h}" for w, h in sizes], **audit_detail)
        return display

    def upload(self, actor: User, *, data: bytes, filename: str, title: str,
               panel_ids: list[str], seconds: int = 10, industry: str = "") -> Display:
        """企業広告の持ち込み素材（FR-207）。区分は「広告」。"""
        require_role(actor, ROLE_ZIGEN)
        errors = {}
        ext = os.path.splitext(filename or "")[1].lower()
        if ext not in UPLOAD_EXTENSIONS:
            errors["file"] = "画像（png/jpg/gif/webp）か動画（mp4/mov/webm）を選んでください"
        elif not data:
            errors["file"] = "ファイルが空です"
        elif len(data) > UPLOAD_MAX_BYTES:
            errors["file"] = f"{UPLOAD_MAX_BYTES // (1024 * 1024)}MB以下にしてください"
        if not (title or "").strip():
            errors["title"] = "名前を入れてください"
        if errors:
            raise ValidationError(errors)
        seconds = self._check_seconds(seconds)
        sizes = self._target_sizes(panel_ids)
        display = Display(
            id=new_id(), created_by=actor.id, kind="企業広告",
            category=category_for_kind("企業広告"), title=title.strip(), source="upload",
            upload_name=os.path.basename(filename), industry=industry.strip(),
            seconds=seconds, created_at=self.clock.now(),
        )
        self.blobs.put(f"displays/{display.id}/original{ext}", data, "application/octet-stream")
        for w, h in sizes:
            png, mp4 = self.renderer.convert_upload(data, filename, w, h, seconds)
            display.renditions.append(self._store(display.id, w, h, png, mp4))
        self.displays.save(display)
        self.auditor.record(actor.id, "display.upload", "display", display.id,
                            filename=display.upload_name, sizes=[f"{w}x{h}" for w, h in sizes])
        return display

    def get_display(self, display_id: str) -> Display:
        d = self.displays.get(display_id)
        if d is None:
            raise NotFound("表示物が見つかりません")
        return d

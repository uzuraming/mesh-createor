"""パネル管理（F1）。

- FR-101 登録・編集
- FR-102 状態の一覧（最後に取りに来た時刻、今の表示、機械の版）
- FR-103 一定時間取りに来ないパネルを「連絡なし」にする
- FR-104 「連絡なし」になったら ZIGEN にメールで1回だけ知らせる
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from .errors import NotFound, ValidationError
from .models import ROLE_ZIGEN, Panel, Site, User, new_id
from .ports import Clock, Mailer, Repository
from .users import Auditor, can_view_panel, require_role

STATUS_OK = "正常"
STATUS_SILENT = "連絡なし"
STATUS_NEVER = "未接続"   # 一度も問い合わせが来ていない（段階1は全パネルこれ）

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

PANEL_FIELDS = ("name", "site_id", "address", "latitude", "longitude", "width", "height",
                "orientation", "lit_from", "lit_until")


@dataclass
class PanelStatus:
    panel: Panel
    site_name: str
    status: str
    minutes_since_seen: Optional[int]


class PanelService:
    def __init__(self, panels: Repository[Panel], sites: Repository[Site],
                 users: Repository[User], auditor: Auditor, mailer: Mailer, clock: Clock,
                 silent_after_minutes: int = 15):
        self.panels = panels
        self.sites = sites
        self.users = users
        self.auditor = auditor
        self.mailer = mailer
        self.clock = clock
        # 「連絡なし」の閾値。原本では未定（Q-15）。問い合わせ5分×3回分を仮置き（A-04）
        self.silent_after = timedelta(minutes=silent_after_minutes)

    # ---- 設置先 ------------------------------------------------------------
    def create_site(self, actor: User, *, name: str, contact_person: str = "",
                    contact: str = "", competitors: str = "") -> Site:
        require_role(actor, ROLE_ZIGEN)
        if not (name or "").strip():
            raise ValidationError({"name": "名前を入れてください"})
        site = Site(id=new_id(), name=name.strip(), contact_person=contact_person.strip(),
                    contact=contact.strip(), competitors=_clean_competitors(competitors),
                    created_at=self.clock.now())
        self.sites.save(site)
        self.auditor.record(actor.id, "site.create", "site", site.id, name=site.name)
        return site

    def set_competitors(self, actor: User, site_id: str, competitors: str) -> Site:
        """設置先が競合として扱う店・業種を変える。QR 申込の AI の確認に使う（FR-702）。"""
        require_role(actor, ROLE_ZIGEN)
        site = self.sites.get(site_id)
        if site is None:
            raise NotFound("設置先が見つかりません")
        site.competitors = _clean_competitors(competitors)
        self.sites.save(site)
        self.auditor.record(actor.id, "site.competitors", "site", site.id, competitors=site.competitors)
        return site

    # ---- パネル ------------------------------------------------------------
    def _validate(self, data: dict) -> dict:
        errors: dict[str, str] = {}
        clean: dict = {}
        for key in ("name", "address", "orientation"):
            value = str(data.get(key, "")).strip()
            if not value:
                errors[key] = "入力してください"
            clean[key] = value
        site_id = str(data.get("site_id", "")).strip()
        if not site_id or self.sites.get(site_id) is None:
            errors["site_id"] = "設置先を選んでください"
        clean["site_id"] = site_id
        for key, lo, hi in (("latitude", -90, 90), ("longitude", -180, 180)):
            try:
                value = float(data.get(key, ""))
                if not lo <= value <= hi:
                    raise ValueError
                clean[key] = value
            except (TypeError, ValueError):
                errors[key] = f"{lo}〜{hi} の数で入れてください"
        for key in ("width", "height"):
            try:
                value = int(str(data.get(key, "")).strip())
                if not 8 <= value <= 4096:
                    raise ValueError
                clean[key] = value
            except (TypeError, ValueError):
                errors[key] = "8〜4096 の整数で入れてください"
        for key in ("lit_from", "lit_until"):
            value = str(data.get(key, "")).strip()
            if not _HHMM.match(value):
                errors[key] = "HH:MM（例 07:00）で入れてください"
            clean[key] = value
        if errors:
            raise ValidationError(errors)
        return clean

    def register(self, actor: User, data: dict) -> Panel:
        require_role(actor, ROLE_ZIGEN)
        clean = self._validate(data)
        now = self.clock.now()
        panel = Panel(id=new_id(), created_at=now, updated_at=now, **clean)
        self.panels.save(panel)
        self.auditor.record(actor.id, "panel.create", "panel", panel.id, name=panel.name)
        return panel

    def update(self, actor: User, panel_id: str, data: dict) -> Panel:
        require_role(actor, ROLE_ZIGEN)
        panel = self.get(panel_id)
        clean = self._validate(data)
        changed = {k: v for k, v in clean.items() if getattr(panel, k) != v}
        for k, v in clean.items():
            setattr(panel, k, v)
        panel.updated_at = self.clock.now()
        self.panels.save(panel)
        self.auditor.record(actor.id, "panel.update", "panel", panel.id,
                            changed=sorted(changed))
        return panel

    def get(self, panel_id: str) -> Panel:
        panel = self.panels.get(panel_id)
        if panel is None:
            raise NotFound("パネルが見つかりません")
        return panel

    # ---- 状態 --------------------------------------------------------------
    def status_of(self, panel: Panel) -> tuple[str, Optional[int]]:
        if panel.last_seen_at is None:
            return STATUS_NEVER, None
        elapsed = self.clock.now() - panel.last_seen_at
        minutes = int(elapsed.total_seconds() // 60)
        return (STATUS_SILENT if elapsed > self.silent_after else STATUS_OK), minutes

    def list_status(self, viewer: User) -> list[PanelStatus]:
        """FR-102。連絡なしを先頭に並べる（FR-103 の「目立たせる」）。"""
        sites = {s.id: s.name for s in self.sites.list()}
        rows = []
        for panel in self.panels.list():
            if not can_view_panel(viewer, panel):
                continue
            status, minutes = self.status_of(panel)
            rows.append(PanelStatus(panel, sites.get(panel.site_id, "（不明）"), status, minutes))
        order = {STATUS_SILENT: 0, STATUS_OK: 1, STATUS_NEVER: 2}
        rows.sort(key=lambda r: (order[r.status], r.panel.name))
        return rows

    def record_heartbeat(self, panel_id: str, *, device_version: Optional[str],
                         current_display_id: Optional[str]) -> Panel:
        """機械からの問い合わせで状態を更新する（段階2の機械向け窓口から呼ぶ）。"""
        panel = self.get(panel_id)
        panel.last_seen_at = self.clock.now()
        panel.device_version = device_version
        panel.current_display_id = current_display_id
        panel.silent_alerted = False
        self.panels.save(panel)
        return panel

    def check_silent(self) -> list[Panel]:
        """定期処理（Cloud Scheduler）から呼ぶ。新たに連絡なしになったパネルを知らせる。"""
        newly_silent = [p for p in self.panels.list()
                        if self.status_of(p)[0] == STATUS_SILENT and not p.silent_alerted]
        if not newly_silent:
            return []
        admins = [u.email for u in self.users.list() if u.role == ROLE_ZIGEN and u.active]
        if admins:
            lines = [f"- {p.name}（{p.address}） 最終通信 {p.last_seen_at:%Y-%m-%d %H:%M} UTC"
                     for p in newly_silent]
            # 送れなかったら例外のまま返し、「知らせ済み」にしない（次の確認でもう一度送る）
            self.mailer.send(
                admins,
                f"[Media Mesh] 連絡なしのパネルが{len(newly_silent)}面あります",
                "次のパネルから問い合わせが来ていません。\n\n" + "\n".join(lines),
            )
        for p in newly_silent:
            p.silent_alerted = True
            self.panels.save(p)
            self.auditor.record("system", "panel.silent", "panel", p.id)
        return newly_silent


def _clean_competitors(text: str) -> str:
    """1行に1つ。空行と前後の空白を除き、500文字までにする。"""
    lines = [l.strip() for l in (text or "").replace("、", "\n").splitlines()]
    return "\n".join(l for l in lines if l)[:500]

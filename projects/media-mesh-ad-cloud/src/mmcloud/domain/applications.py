"""QR 申込（F4）と支払い（F5）、承認（F6 の一部）。

- FR-401 パネルごとに QR を発行し、読むとそのパネル専用の申込ページが開く。読取数を数える
- FR-402 種類 → 文 → AI の案 → 日付 → メールアドレスと同意 → 支払い。ログインなし
- FR-403 空いていない日は選べない
- FR-404 状態（受付・承認・表示開始・差し戻し）をメールで知らせる。状態ごとに1通
- FR-405 連続投稿を制限する
- FR-406 内容の基準・特定商取引法の表記・返金の決まりに同意しないと支払いへ進めない
- FR-501/502 Stripe Checkout でカードを仮押さえし、承認で確定、差し戻しなら請求しない
- FR-601 受け付けた申込を AI が確かめ、気になる点を承認画面に出す（Q-10 回答: AI が確かめてから ZIGEN が判定）
- FR-602/607 人が承認してから流す。承認・差し戻しは操作記録に残す
- FR-1204 表示が終わって一定期間たったらメールアドレスを消す

F3（枠と番組表）がまだ無いため、QR 枠は「パネルごとに1日 daily_capacity 件」として数える（仮置き）。
"""
from __future__ import annotations

import collections
import logging
import re
import secrets
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from .design import DesignService
from .errors import LimitReached, NotFound, ValidationError
from .models import (CHECK_CATEGORIES, CHECK_DONE, CHECK_FAILED, APP_APPROVED, APP_CANCELLED, APP_DRAFT, APP_ENDED, APP_FINAL, APP_PAYING,
                     APP_REJECTED, APP_SHOWING, APP_WAITING, NOTICE_KINDS, PERSONAL_KINDS, PLAN_PERSONAL,
                     PLAN_NOTICE, PLANS, ROLE_ZIGEN, Application, Panel, QrScan, Site, User, new_id)
from .ports import Clock, ContentChecker, Mailer, PaymentGateway, Repository
from .users import SYSTEM_ACTOR, Auditor, require_role

log = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9), "JST")
NOTIFY_STATUSES = (APP_WAITING, APP_APPROVED, APP_SHOWING, APP_REJECTED, APP_CANCELLED)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# 同意してもらう項目（FR-406）。文面は ZIGEN が決める（Q-06, Q-10, Q-23）
AGREEMENTS = {
    "agree_rules": "内容の基準",
    "agree_law": "特定商取引法に基づく表記",
    "agree_refund": "返金の決まり",
}

# 差し戻しの理由（FR-605）。選択肢は未定（Q-10）のため仮置き
REJECT_REASONS = (
    "内容の基準に合わない",
    "他人の名前や個人情報が含まれる",
    "パネルで読みにくい",
    "その他（ZIGEN からご連絡します）",
)


@dataclass
class QrSettings:
    """決まっていない値の仮置き。環境変数で変えられる（config.py）。"""

    price_notice: int = 3000          # お店の告知 1週間（Q-12）
    price_personal: int = 1000     # お祝い 1日（Q-12）
    lead_days: int = 3                # 何日後から選べるか（Q-11）
    horizon_days: int = 60            # 何日先まで選べるか
    daily_capacity: int = 1           # パネルごとに1日何件まで（F3 ができるまでの代わり）
    hold_minutes: int = 35            # 支払いの間、日付を押さえる時間＝支払い画面の有効期限（Q-28 回答。Stripe は30分より短くできない）
    max_regenerations: int = 3        # 申込1件あたりの AI 作り直し（Q-19）
    rate_limit: int = 5               # 同じ端末から1時間に始められる申込の数（Q-19、FR-405）
    retention_days: int = 30          # 表示が終わってからメールアドレスを消すまで（Q-13）
    seconds: int = 10                 # 表示1本の秒数
    personal_band: str = "Media Mesh"  # お祝いで下の帯を空けたときの文（個人の住所を出さないため）

    def price(self, plan: str) -> int:
        return self.price_notice if plan == PLAN_NOTICE else self.price_personal


class RateLimiter:
    """同じ鍵（端末）からの回数を、直近 window の間で数える。プロセスの中だけで数える。"""

    def __init__(self, clock: Clock, limit: int, window: timedelta = timedelta(hours=1)):
        self.clock, self.limit, self.window = clock, limit, window
        self._hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> None:
        now = self.clock.now()
        with self._lock:
            q = self._hits[key or "unknown"]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise LimitReached("申込が続いたため、しばらく受け付けを止めています。"
                                   "1時間ほどたってからもう一度お試しください。")
            q.append(now)


@dataclass
class DayOption:
    date: str
    available: bool


class ApplicationService:
    def __init__(self, *, applications: Repository[Application], panels: Repository[Panel],
                 scans: Repository[QrScan], design: DesignService,
                 payments: Optional[PaymentGateway], mailer: Mailer, auditor: Auditor,
                 clock: Clock, settings: Optional[QrSettings] = None,
                 checker: Optional[ContentChecker] = None,
                 sites: Optional[Repository[Site]] = None):
        self.applications = applications
        self.checker = checker
        self.sites = sites
        self.panels = panels
        self.scans = scans
        self.design = design
        self.payments = payments
        self.mailer = mailer
        self.auditor = auditor
        self.clock = clock
        self.settings = settings or QrSettings()
        self.limiter = RateLimiter(clock, self.settings.rate_limit)

    # ---- 日付 --------------------------------------------------------------
    def today(self) -> date:
        return self.clock.now().astimezone(JST).date()

    @staticmethod
    def _days(app: Application) -> list[str]:
        if not app.start_date:
            return []
        start = date.fromisoformat(app.start_date)
        return [(start + timedelta(days=i)).isoformat() for i in range(app.days)]

    @staticmethod
    def end_date(app: Application) -> Optional[str]:
        days = ApplicationService._days(app)
        return days[-1] if days else None

    # ---- QR（FR-401） --------------------------------------------------------
    def issue_qr(self, actor: User, panel_id: str) -> Panel:
        """QR を発行する。作り直すと、前の QR から申込ページは開けなくなる。"""
        require_role(actor, ROLE_ZIGEN)
        panel = self._panel(panel_id)
        reissue = panel.qr_token is not None
        panel.qr_token = secrets.token_urlsafe(12)
        self.panels.save(panel)
        self.auditor.record(actor.id, "panel.qr.reissue" if reissue else "panel.qr.issue",
                            "panel", panel.id)
        return panel

    def panel_for_token(self, token: str) -> Panel:
        panel = next((p for p in self.panels.list() if token and p.qr_token == token), None)
        if panel is None:
            raise NotFound("この QR は使えなくなっています。パネルの QR をもう一度読んでください。")
        return panel

    def record_scan(self, token: str) -> Panel:
        panel = self.panel_for_token(token)
        day = self.today().isoformat()
        key = f"{panel.id}:{day}"
        scan = self.scans.get(key) or QrScan(id=key, panel_id=panel.id, date=day)
        scan.count += 1
        self.scans.save(scan)
        return panel

    def scan_count(self, panel_id: str, since: Optional[date] = None) -> int:
        return sum(s.count for s in self.scans.list()
                   if s.panel_id == panel_id and (since is None or s.date >= since.isoformat()))

    # ---- 申込の流れ（FR-402） -------------------------------------------------
    def start(self, token: str, data: dict, client_key: str) -> Application:
        panel = self.panel_for_token(token)
        plan = str(data.get("plan", ""))
        if plan not in PLANS:
            raise ValidationError({"plan": "お店の告知か、お祝いかを選んでください"})
        data = dict(data)
        if plan == PLAN_PERSONAL:
            data["kind"] = data.get("kind") or "お祝い"
            # 個人のものでは住所を公の場に出させない。帯は任意にし、空なら決まった文を出す
            if not str(data.get("address_or_url", "")).strip():
                data["address_or_url"] = self.settings.personal_band
        kinds = NOTICE_KINDS if plan == PLAN_NOTICE else PERSONAL_KINDS
        request = self.design.validate_request(data, kinds=kinds)
        self.limiter.hit(client_key)  # 入力が正しいときだけ数える（FR-405）
        proposals, failed = self.design.propose(request)
        now = self.clock.now()
        app = Application(id=new_id(), panel_id=panel.id, plan=plan, request=request,
                          proposals=proposals, ai_failed=failed, days=PLANS[plan][1],
                          amount=self.settings.price(plan), client_key=client_key,
                          created_at=now, updated_at=now)
        self.applications.save(app)
        return app

    def get(self, app_id: str) -> Application:
        app = self.applications.get(app_id)
        if app is None:
            raise NotFound("申込が見つかりません")
        return app

    def _editable(self, app_id: str) -> Application:
        app = self.get(app_id)
        if app.status not in (APP_DRAFT, APP_PAYING):
            raise ValidationError({"status": "この申込は受け付け済みのため、変えられません"})
        return app

    def remaining_regenerations(self, app: Application) -> int:
        return max(0, self.settings.max_regenerations - app.regenerations)

    def regenerate(self, app_id: str) -> Application:
        app = self._editable(app_id)
        if app.regenerations >= self.settings.max_regenerations:
            raise LimitReached(f"作り直しは{self.settings.max_regenerations}回までです。"
                               "出ている案から選んでください。")
        app.proposals, app.ai_failed = self.design.propose(app.request)
        app.regenerations += 1
        app.chosen = None
        self._save(app)
        return app

    def choose(self, app_id: str, index) -> Application:
        app = self._editable(app_id)
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = -1
        if not 0 <= index < len(app.proposals):
            raise ValidationError({"chosen": "案を1つ選んでください"})
        app.chosen = index
        self._save(app)
        return app

    # ---- 空いている日（FR-403） -----------------------------------------------
    def _occupied(self, panel_id: str, exclude_id: Optional[str] = None) -> collections.Counter:
        now = self.clock.now()
        used: collections.Counter = collections.Counter()
        for a in self.applications.list():
            if a.panel_id != panel_id or a.id == exclude_id:
                continue
            holding = a.status == APP_PAYING and a.hold_until is not None and a.hold_until > now
            if holding or a.status in (APP_WAITING, APP_APPROVED, APP_SHOWING):
                used.update(self._days(a))
        return used

    def _fits(self, app: Application, start: date, used: collections.Counter) -> bool:
        return all(used[(start + timedelta(days=i)).isoformat()] < self.settings.daily_capacity
                   for i in range(app.days))

    def day_options(self, app: Application) -> list[DayOption]:
        used = self._occupied(app.panel_id, exclude_id=app.id)
        first = self.today() + timedelta(days=self.settings.lead_days)
        return [DayOption((first + timedelta(days=i)).isoformat(),
                          self._fits(app, first + timedelta(days=i), used))
                for i in range(self.settings.horizon_days)]

    def choose_date(self, app_id: str, value: str) -> Application:
        app = self._editable(app_id)
        options = {o.date: o.available for o in self.day_options(app)}
        if value not in options:
            raise ValidationError({"start_date": "表示する日を選んでください"})
        if not options[value]:
            raise ValidationError({"start_date": "その日は埋まっています。ほかの日を選んでください"})
        app.start_date = value
        self._save(app)
        return app

    # ---- 支払いへ（FR-406, FR-501） -------------------------------------------
    def checkout(self, app_id: str, *, email: str, agreements: dict, success_url: str,
                 cancel_url: str) -> str:
        """日付を押さえて支払い画面の URL を返す。"""
        if self.payments is None:
            raise ValidationError({"payment": "ただいま申込を受け付けていません"})
        app = self._editable(app_id)
        email = (email or "").strip()
        errors = {}
        if app.proposal is None:
            errors["chosen"] = "案を選んでください"
        if not app.start_date:
            errors["start_date"] = "表示する日を選んでください"
        if not _EMAIL.match(email) or len(email) > 254:
            errors["email"] = "メールアドレスを正しく入れてください"
        for key, label in AGREEMENTS.items():
            if not agreements.get(key):
                errors[key] = f"「{label}」を読んで、同意してください"
        if not errors and not self._fits(app, date.fromisoformat(app.start_date),
                                         self._occupied(app.panel_id, exclude_id=app.id)):
            errors["start_date"] = "その日は埋まりました。ほかの日を選んでください"
        if errors:
            raise ValidationError(errors)
        now = self.clock.now()
        app.email = email
        app.amount = self.settings.price(app.plan)
        app.status = APP_PAYING
        app.hold_until = now + timedelta(minutes=self.settings.hold_minutes)
        co = self.payments.create_checkout(
            reference=app.id, amount=app.amount, email=email,
            description=f"Media Mesh {app.plan_label}（{self._period_label(app)}）",
            success_url=success_url, cancel_url=cancel_url, expires_at=app.hold_until)
        app.checkout_id = co.id
        self._save(app)
        return co.url

    def confirm_payment(self, app_id: str) -> Application:
        """支払い画面から戻ったとき・Stripe の通知のときに呼ぶ。何度呼んでも同じ結果になる。"""
        app = self.get(app_id)
        if app.status != APP_PAYING or not app.checkout_id or self.payments is None:
            return app
        status = self.payments.checkout_status(app.checkout_id)
        if not status.authorized:
            return app
        app.payment_id = status.payment_id
        app.authorized_at = self.clock.now()
        if not self._fits(app, date.fromisoformat(app.start_date),
                          self._occupied(app.panel_id, exclude_id=app.id)):
            # 押さえが切れている間にほかの人が埋めた（Q-28 の仮の扱い：請求せず選び直してもらう）
            self.payments.cancel(app.payment_id)
            app.status = APP_CANCELLED
            self._save(app)
            self._notify(app, APP_CANCELLED)
            return app
        app.status = APP_WAITING
        self._save(app)
        self.auditor.record(SYSTEM_ACTOR, "application.receive", "application", app.id,
                            panel_id=app.panel_id, plan=app.plan, start_date=app.start_date)
        self._notify(app, APP_WAITING)
        self._check(app)
        return app

    # ---- AI の確認（FR-601） ----------------------------------------------------
    def _competitors(self, app: Application) -> str:
        panel = self.panels.get(app.panel_id)
        site = self.sites.get(panel.site_id) if (self.sites is not None and panel and panel.site_id) else None
        return site.competitors if site else ""

    def _check(self, app: Application) -> None:
        """AI に確かめさせ、結果を申込に残す。失敗しても受付は止めない（人が目で確かめる）。"""
        if self.checker is None or app.status != APP_WAITING:
            return
        try:
            found = self.checker.check(plan=app.plan, request=app.request, proposal=app.proposal,
                                       competitors=self._competitors(app))
            app.check_findings = [f for f in found if f.category in CHECK_CATEGORIES]
            app.check_state = CHECK_DONE
        except Exception:  # noqa: BLE001  AI の失敗で申込を止めない
            log.exception("申込 %s を AI で確かめられませんでした", app.id)
            app.check_state = CHECK_FAILED
        self._save(app)
        self.auditor.record(SYSTEM_ACTOR, "application.check", "application", app.id,
                            state=app.check_state,
                            findings=[f.category for f in app.check_findings])

    # ---- 承認・差し戻し（FR-502, FR-602, FR-605, FR-607） ------------------------
    def approve(self, actor: User, app_id: str) -> Application:
        require_role(actor, ROLE_ZIGEN)
        app = self._waiting(app_id)
        panel = self._panel(app.panel_id)
        display = self.design.render_display(actor.id, app.request, app.proposal,
                                             [(panel.width, panel.height)], self.settings.seconds,
                                             application_id=app.id)
        self.payments.capture(app.payment_id)
        app.display_id = display.id
        app.status = APP_APPROVED
        app.decided_by, app.decided_at = actor.id, self.clock.now()
        self._save(app)
        self.auditor.record(actor.id, "application.approve", "application", app.id,
                            display_id=display.id, amount=app.amount)
        self._notify(app, APP_APPROVED)
        if app.start_date <= self.today().isoformat():
            self.run_daily()  # 当日に承認したものはすぐ表示開始にする（FR-305 の当面の解釈）
        return self.get(app.id)

    def reject(self, actor: User, app_id: str, reason: str) -> Application:
        require_role(actor, ROLE_ZIGEN)
        if reason not in REJECT_REASONS:
            raise ValidationError({"reason": "差し戻す理由を選んでください"})
        app = self._waiting(app_id)
        self.payments.cancel(app.payment_id)
        app.status = APP_REJECTED
        app.reject_reason = reason
        app.decided_by, app.decided_at = actor.id, self.clock.now()
        self._save(app)
        self.auditor.record(actor.id, "application.reject", "application", app.id, reason=reason)
        self._notify(app, APP_REJECTED)
        return app

    def _waiting(self, app_id: str) -> Application:
        app = self.get(app_id)
        if app.status != APP_WAITING:
            raise ValidationError({"status": f"「{app.status}」の申込は承認・差し戻しできません"})
        if self.payments is None:
            raise ValidationError({"payment": "支払いの設定がありません"})
        return app

    def list_for_admin(self, actor: User) -> list[Application]:
        require_role(actor, ROLE_ZIGEN)
        order = {APP_WAITING: 0, APP_APPROVED: 1, APP_SHOWING: 2}
        apps = [a for a in self.applications.list() if a.status not in (APP_DRAFT, APP_PAYING)]
        return sorted(apps, key=lambda a: (order.get(a.status, 9), a.start_date or "", a.id))

    def waiting_count(self) -> int:
        return sum(1 for a in self.applications.list() if a.status == APP_WAITING)

    def authorization_age_days(self, app: Application) -> Optional[int]:
        """カードの仮押さえから何日たったか。仮押さえには期限がある（Q-14、Stripe は通常7日）。"""
        if app.authorized_at is None or app.status != APP_WAITING:
            return None
        return (self.clock.now() - app.authorized_at).days

    # ---- 毎日の処理（FR-404 表示開始、FR-1204） ---------------------------------
    def run_daily(self) -> dict:
        today = self.today()
        started, ended, erased = [], [], []
        for app in self.applications.list():
            if app.status in NOTIFY_STATUSES and app.status not in app.notified:
                self._notify(app, app.status)  # 送れなかった知らせを送り直す
            if app.status == APP_WAITING and app.check_state != CHECK_DONE:
                self._check(app)  # AI が失敗したものを確かめ直す
            end = self.end_date(app)
            if app.status == APP_APPROVED and app.start_date <= today.isoformat():
                app.status = APP_SHOWING
                self._save(app)
                started.append(app.id)
                self._notify(app, APP_SHOWING)
            if app.status == APP_SHOWING and end and end < today.isoformat():
                app.status = APP_ENDED
                self._save(app)
                ended.append(app.id)
            if app.email and not app.email_erased and self._erase_due(app, today):
                app.email, app.email_erased = "", True
                self._save(app)
                erased.append(app.id)
                self.auditor.record(SYSTEM_ACTOR, "application.erase_email", "application", app.id)
        return {"started": started, "ended": ended, "erased": erased}

    def _erase_due(self, app: Application, today: date) -> bool:
        keep = timedelta(days=self.settings.retention_days)
        if app.status == APP_ENDED:
            return date.fromisoformat(self.end_date(app)) + keep < today
        if app.status in APP_FINAL or (app.status in (APP_DRAFT, APP_PAYING)):
            return app.updated_at.astimezone(JST).date() + keep < today
        return False

    # ---- メール（FR-404） ----------------------------------------------------
    def _period_label(self, app: Application) -> str:
        days = self._days(app)
        if not days:
            return "日付未定"
        return days[0] if len(days) == 1 else f"{days[0]}〜{days[-1]}"

    def _notify(self, app: Application, status: str) -> None:
        if status in app.notified or not app.email:
            return
        panel = self.panels.get(app.panel_id)
        where = panel.name if panel else "パネル"
        p = app.proposal
        summary = (f"申込番号: {app.id[:8]}\n種類: {app.plan_label}（{app.request.kind}）\n"
                   f"パネル: {where}\n表示する日: {self._period_label(app)}\n"
                   f"表示する文: {p.line1 if p else ''} {p.line2 if p else ''}\n金額: {app.amount:,}円\n")
        subject, body = {
            APP_WAITING: ("申込を受け付けました",
                          "申込を受け付けました。内容を確かめてから承認します。\n"
                          "承認したときに支払いが確定します。承認できなかったときは請求しません。\n\n"),
            APP_APPROVED: ("申込を承認しました",
                           "申込を承認し、支払いを確定しました。表示する日になったら、もう一度お知らせします。\n\n"),
            APP_SHOWING: ("表示を始めました", "パネルでの表示を始めました。\n\n"),
            APP_REJECTED: ("申込をお受けできませんでした",
                           f"申込をお受けできませんでした。理由: {app.reject_reason}\n"
                           "支払いは確定していないため、請求はありません。"
                           "内容を変えて、もう一度パネルの QR から申し込めます。\n\n"),
            APP_CANCELLED: ("選んだ日が埋まりました",
                            "支払いの手続きの間に、選んだ日がほかの申込で埋まりました。"
                            "支払いは確定していないため、請求はありません。"
                            "お手数ですが、パネルの QR からほかの日でもう一度申し込んでください。\n\n"),
        }[status]
        try:
            self.mailer.send([app.email], f"[Media Mesh] {subject}", body + summary)
        except Exception:  # noqa: BLE001  申込の状態は進めたまま、毎日の処理で送り直す
            log.exception("申込 %s の「%s」のメールを送れませんでした", app.id, status)
            return
        app.notified.append(status)
        self._save(app)

    # ---- 共通 --------------------------------------------------------------
    def _panel(self, panel_id: str) -> Panel:
        panel = self.panels.get(panel_id)
        if panel is None:
            raise NotFound("パネルが見つかりません")
        return panel

    def _save(self, app: Application) -> None:
        app.updated_at = self.clock.now()
        self.applications.save(app)

"""ドメインのデータ。標準ライブラリだけで書く（CI の Gherkin 実行で依存を入れないため）。

保存先（Firestore・メモリ）との受け渡しは to_dict / from_dict で行う。日時は UTC の datetime で持ち、
辞書では ISO 8601 文字列にする。
"""
from __future__ import annotations

import dataclasses
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, ClassVar, Optional


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _dump(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if dataclasses.is_dataclass(value):
        return {k: _dump(v) for k, v in dataclasses.asdict(value).items()}
    if isinstance(value, list):
        return [_dump(v) for v in value]
    if isinstance(value, dict):
        return {k: _dump(v) for k, v in value.items()}
    return value


def _parse_dt(value: Any) -> Optional[datetime]:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


class Record:
    """保存できるデータの共通部分。サブクラスは dataclass で id を持つ。"""

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ()

    def to_dict(self) -> dict:
        return _dump(self)

    @classmethod
    def from_dict(cls, data: dict):
        names = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in names}
        for name in cls.DATETIME_FIELDS:
            if name in kwargs:
                kwargs[name] = _parse_dt(kwargs[name])
        return cls(**kwargs)


# ---- 利用者（F10） -----------------------------------------------------------

ROLE_ZIGEN = "zigen"          # 運営（管理者）
ROLE_SITE = "site"            # 設置先（段階2）
ROLE_ADVERTISER = "advertiser"  # 広告主（段階4）
ROLES = (ROLE_ZIGEN, ROLE_SITE, ROLE_ADVERTISER)


@dataclass
class User(Record):
    id: str                      # 認証基盤の uid（開発時はメールアドレス由来）
    email: str
    display_name: str
    role: str
    site_id: Optional[str] = None
    advertiser_id: Optional[str] = None
    active: bool = True
    created_at: datetime = field(default_factory=utcnow)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("created_at",)


# ---- 設置先・パネル（F1） -----------------------------------------------------

@dataclass
class Site(Record):
    """設置先（商店街など）。"""

    id: str
    name: str
    contact_person: str = ""
    contact: str = ""
    competitors: str = ""   # 競合として扱う店・業種（加盟店と競合するもの）。AI の確認に使う（FR-702、Q-10 回答）
    created_at: datetime = field(default_factory=utcnow)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("created_at",)


@dataclass
class Panel(Record):
    id: str
    name: str
    site_id: str
    address: str
    latitude: float
    longitude: float
    width: int                   # ドット数（横）
    height: int                  # ドット数（縦）
    orientation: str             # 向き（例：北向き）
    lit_from: str                # 点灯開始 HH:MM
    lit_until: str               # 点灯終了 HH:MM
    # 機械から更新される状態（段階2で機械の問い合わせが入る。段階1では空のまま）
    last_seen_at: Optional[datetime] = None
    current_display_id: Optional[str] = None
    device_version: Optional[str] = None
    silent_alerted: bool = False  # 「連絡なし」をメール済みか（連続送信しないため）
    # QR 申込（F4）。読むと /q/<qr_token> が開く。作り直すと前の QR は使えなくなる
    qr_token: Optional[str] = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("last_seen_at", "created_at", "updated_at")

    @property
    def size_label(self) -> str:
        return f"{self.width}×{self.height}"


# ---- 表示物（F2, FR-1201） ----------------------------------------------------

# 申込の種類（FR-201）
KINDS = ("セール", "新商品", "開店", "行事", "季節", "お祝い", "企業広告")
# 個人・非営利の種類（Q-17 の回答: お祝いに限らず、個人のその他・非営利のもの）。QR の「個人・非営利」から選ぶ
PERSONAL_KINDS = ("お祝い", "その他")

# 表示物の区分（屋外広告物の説明に使う。FR-1201）
CATEGORY_NOTICE = "告知"
CATEGORY_AD = "広告"
CATEGORY_PERSONAL = "個人・非営利"
CATEGORY_EFFECT = "演出"
CATEGORIES = (CATEGORY_NOTICE, CATEGORY_AD, CATEGORY_PERSONAL, CATEGORY_EFFECT)


def category_for_kind(kind: str) -> str:
    """種類から区分を決める。お祝いなど個人のものは「個人・非営利」（Q-17 回答）。"""
    if kind == "企業広告":
        return CATEGORY_AD
    if kind in PERSONAL_KINDS:
        return CATEGORY_PERSONAL
    return CATEGORY_NOTICE


@dataclass
class DesignRequest(Record):
    """AI へ渡す入力（FR-201）。"""

    kind: str
    message: str                 # 伝えたいこと
    shop_name: str
    address_or_url: str
    period: str = ""             # 期間（自由記述。例：12/10〜12/24）


@dataclass
class Proposal(Record):
    """表示の案。line1 は6文字以内、line2 は7文字以内（FR-202）。"""

    line1: str
    line2: str
    band: str                    # 下の帯（住所か URL）
    template: str                # 絵柄の型 id
    fg: str                      # 文字色 #rrggbb
    bg: str                      # 背景色 #rrggbb
    direction: str = ""          # 案の方向（例：「値引きを前に出す」）
    source: str = "ai"           # ai / fallback（型だけで作った案）


@dataclass
class DesignDraft(Record):
    """AI 案づくりの途中状態。1件ごとに作り直し回数を数える（FR-208）。"""

    id: str
    created_by: str
    request: DesignRequest
    proposals: list[Proposal]
    regenerations: int = 0
    ai_failed: bool = False      # 直近の生成で AI が失敗し、型だけの案を混ぜたか
    created_at: datetime = field(default_factory=utcnow)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("created_at",)

    @classmethod
    def from_dict(cls, data: dict):
        data = dict(data)
        data["request"] = DesignRequest.from_dict(data["request"])
        data["proposals"] = [Proposal.from_dict(p) for p in data.get("proposals", [])]
        return super().from_dict(data)


@dataclass
class Rendition(Record):
    """ドット数ごとの書き出し結果。"""

    width: int
    height: int
    video_path: str
    image_path: str


@dataclass
class Display(Record):
    """表示物。パネルに流す内容（FR-205, FR-207, FR-1201）。"""

    id: str
    created_by: str
    kind: str
    category: str
    title: str
    source: str                  # ai / fallback / upload
    request: Optional[DesignRequest] = None
    proposal: Optional[Proposal] = None
    upload_name: Optional[str] = None
    industry: str = ""           # 業種（除外ルール用。段階4）
    seconds: int = 10
    renditions: list[Rendition] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("created_at",)

    @classmethod
    def from_dict(cls, data: dict):
        data = dict(data)
        if data.get("request") is not None:
            data["request"] = DesignRequest.from_dict(data["request"])
        if data.get("proposal") is not None:
            data["proposal"] = Proposal.from_dict(data["proposal"])
        data["renditions"] = [Rendition.from_dict(r) for r in data.get("renditions", [])]
        return super().from_dict(data)


# ---- QR 申込（F4, F5） ----------------------------------------------------------

# 申込のプラン（FR-302）。お店の告知は1週間、個人・非営利（お祝いなど）は1日
PLAN_NOTICE = "notice"
PLAN_PERSONAL = "personal"
PLANS = {PLAN_NOTICE: ("お店の告知", 7), PLAN_PERSONAL: ("個人・非営利", 1)}
# QR で申し込める種類。企業広告は広告主の窓口（段階4）から
NOTICE_KINDS = ("セール", "新商品", "開店", "行事", "季節")

# 申込の状態。利用者にメールで知らせるのは 承認待ち（受付）・承認・表示中（表示開始）・差し戻し・取り消し（FR-404）
APP_DRAFT = "作成中"
APP_PAYING = "支払い待ち"      # Stripe Checkout へ進んだ。日付を一時的に押さえる
APP_WAITING = "承認待ち"       # 支払い（カードの仮押さえ）が済んだ＝受付
APP_APPROVED = "承認"          # 支払いを確定した
APP_SHOWING = "表示中"         # 表示する日になった＝表示開始
APP_ENDED = "終了"
APP_REJECTED = "差し戻し"      # 請求しない（FR-502）
APP_CANCELLED = "取り消し"     # 支払いの間に日付が埋まった（Q-28 の仮の扱い）
APP_FINAL = (APP_ENDED, APP_REJECTED, APP_CANCELLED)

# AI の確認（FR-601、Q-10 回答: QR の申込は AI が確かめてから ZIGEN が判定する）。指摘は参考で、決めるのは人
CHECK_CATEGORIES = ("悪口", "他人の名前", "個人情報", "性的な内容", "政治・宗教", "競合")
CHECK_PENDING = ""          # まだ確かめていない
CHECK_DONE = "済み"
CHECK_FAILED = "できず"     # AI が失敗した。毎日の処理で確かめ直す。人は目で確かめて判定できる


@dataclass
class CheckFinding(Record):
    category: str   # CHECK_CATEGORIES のどれか
    detail: str     # どこが気になるか（短い文）


@dataclass
class Application(Record):
    """QR からの申込。ログインなしで作られ、メールアドレスだけを個人情報として持つ（NFR-06）。"""

    id: str
    panel_id: str
    plan: str
    request: DesignRequest
    proposals: list[Proposal]
    chosen: Optional[int] = None
    regenerations: int = 0
    ai_failed: bool = False
    start_date: Optional[str] = None     # 表示する最初の日（日本時間、YYYY-MM-DD）
    days: int = 1
    email: str = ""
    amount: int = 0                      # 円
    status: str = APP_DRAFT
    hold_until: Optional[datetime] = None
    checkout_id: str = ""
    payment_id: str = ""
    client_key: str = ""                 # 連続投稿の制限用。IP アドレスそのものは持たない
    display_id: Optional[str] = None
    reject_reason: str = ""
    decided_by: str = ""
    decided_at: Optional[datetime] = None
    authorized_at: Optional[datetime] = None
    notified: list[str] = field(default_factory=list)  # メールを送った状態（同じ知らせを2通送らない）
    check_state: str = CHECK_PENDING
    check_findings: list[CheckFinding] = field(default_factory=list)
    email_erased: bool = False
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("hold_until", "decided_at", "authorized_at",
                                                  "created_at", "updated_at")

    @classmethod
    def from_dict(cls, data: dict):
        data = dict(data)
        data["request"] = DesignRequest.from_dict(data["request"])
        data["proposals"] = [Proposal.from_dict(p) for p in data.get("proposals", [])]
        data["check_findings"] = [CheckFinding.from_dict(f) for f in data.get("check_findings", [])]
        return super().from_dict(data)

    @property
    def plan_label(self) -> str:
        return PLANS[self.plan][0]

    @property
    def proposal(self) -> Optional[Proposal]:
        if self.chosen is None or not 0 <= self.chosen < len(self.proposals):
            return None
        return self.proposals[self.chosen]


@dataclass
class QrScan(Record):
    """パネルごと・日ごとの QR 読取数（FR-401, FR-803）。id は「パネル id:日付」。"""

    id: str
    panel_id: str
    date: str
    count: int = 0


# ---- 操作記録（FR-1003） ------------------------------------------------------

@dataclass
class AuditEntry(Record):
    id: str
    at: datetime
    actor_id: str
    action: str                  # 例：panel.create / display.create / user.create
    target_type: str
    target_id: str
    detail: dict = field(default_factory=dict)

    DATETIME_FIELDS: ClassVar[tuple[str, ...]] = ("at",)

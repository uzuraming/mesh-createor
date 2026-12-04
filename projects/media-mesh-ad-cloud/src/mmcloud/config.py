"""設定と部品の組み立て。値はすべて環境変数から読む（秘匿値をコードに置かない）。

| 環境変数 | 既定 | 意味 |
|---|---|---|
| MMCLOUD_ENV | development | production にすると、開発用の設定を選べなくする |
| MMCLOUD_SECRET_KEY | （開発時は自動） | 画面のセッション署名用。本番は Secret Manager から渡す |
| MMCLOUD_STORE | memory | memory / gcp（Firestore + Cloud Storage） |
| MMCLOUD_DATA_DIR | ./.data | memory のときの動画・画像の置き場 |
| MMCLOUD_BUCKET | | gcp のときの Cloud Storage のバケット |
| GOOGLE_CLOUD_PROJECT | | GCP のプロジェクト |
| MMCLOUD_AI | fake | fake / gemini |
| GEMINI_LOCATION | asia-northeast1 | Vertex AI のリージョン |
| GEMINI_MODEL | gemini-2.5-flash | 使うモデル |
| MMCLOUD_AUTH | dev | dev / firebase |
| FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN | | 画面のログイン用（公開してよい値） |
| MMCLOUD_MAIL | console | console / sendgrid |
| SENDGRID_API_KEY | | sendgrid のとき。本番は Secret Manager から渡す |
| SENDGRID_API_URL | SendGrid の本番 | 手元の偽 SendGrid に向けるとき（compose） |
| FIRESTORE_EMULATOR_HOST, STORAGE_EMULATOR_HOST, FIREBASE_AUTH_EMULATOR_HOST | | 手元のエミュレータに向けるとき（compose） |
| FIREBASE_AUTH_EMULATOR_URL | | ブラウザから見た Auth エミュレータの URL（compose） |
| MMCLOUD_DEV_ADMIN, MMCLOUD_DEV_ADMIN_PASSWORD | | 開発用の最初の管理者（本番では無視） |
| MAIL_FROM, MAIL_FROM_NAME | / Media Mesh | 送信元（SendGrid で認証済みのアドレス） |
| MMCLOUD_TASK_TOKEN | | 定期処理（Cloud Scheduler）から呼ぶときの合言葉 |
| MMCLOUD_SILENT_MINUTES | 15 | 「連絡なし」の閾値（Q-15 で決まるまでの仮置き） |
| MMCLOUD_MAX_REGENERATIONS | 5 | AI の作り直し回数の上限（Q-19 で決まるまでの仮置き） |
| MMCLOUD_AI_TIMEOUT | 30 | AI 案の待ち時間（秒、NFR-03） |
| MMCLOUD_TEMPLATES_DIR | | 追加の絵柄の型を置くディレクトリ |
| MMCLOUD_FONT | | 日本語フォントのパス |
| MMCLOUD_VIDEO_PIX_FMT | | 動画の画素形式を固定する（既存製品に合わせるとき） |
| MMCLOUD_PAYMENT | 開発 fake / 本番 none | fake（テスト用の支払い画面）/ stripe / none（QR 申込を開かない） |
| STRIPE_SECRET_KEY | | stripe のとき。本番は Secret Manager から渡す |
| STRIPE_WEBHOOK_SECRET | | Stripe の通知の署名を確かめる鍵（whsec_...）。無くても戻り画面で支払いを確かめる |
| MMCLOUD_PUBLIC_URL | 開いている画面の URL | QR に入れる URL の頭（例：https://mesh.example.jp） |
| MMCLOUD_LEGAL_FILE | | 特定商取引法の表記・内容の基準・返金の決まり（JSON）。本番では無いと QR 申込を開かない |
| MMCLOUD_QR_PRICE_NOTICE, MMCLOUD_QR_PRICE_PERSONAL | 3000 / 1000 | 料金（円、Q-12 で決まるまでの仮置き） |
| MMCLOUD_QR_LEAD_DAYS | 3 | 何日後から選べるか（Q-11） |
| MMCLOUD_QR_DAILY_CAPACITY | 1 | パネルごとに1日何件まで（F3 ができるまでの代わり） |
| MMCLOUD_QR_MAX_REGENERATIONS | 3 | 申込1件の AI 作り直し上限（Q-19） |
| MMCLOUD_QR_RATE_LIMIT | 5 | 同じ端末から1時間に始められる申込の数（Q-19） |
| MMCLOUD_QR_RETENTION_DAYS | 30 | 表示が終わってメールアドレスを消すまでの日数（Q-13） |
| MMCLOUD_TRUST_PROXY | 本番 1 | 1 なら X-Forwarded-For の最後の値を端末の IP とみなす（Cloud Run の前段） |
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from typing import Optional

from .domain.applications import ApplicationService, QrSettings
from .domain.design import DesignService
from .domain.models import Application, Display, DesignDraft, Panel, QrScan, Site, User
from .domain.panels import PanelService
from .domain.ports import SystemClock
from .domain.templates import TemplateCatalog
from .domain.users import Auditor, UserService


class ConfigError(RuntimeError):
    pass


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Services:
    users: UserService
    panels: PanelService
    design: DesignService
    catalog: TemplateCatalog
    user_repo: object
    site_repo: object
    display_repo: object
    audit_log: object
    blobs: object
    auth: object
    production: bool
    secret_key: str
    task_token: str
    firebase_web: dict
    apps: Optional[ApplicationService] = None
    payments: object = None
    legal: dict = field(default_factory=dict)
    public_url: str = ""
    trust_proxy: bool = False

    @property
    def qr_open(self) -> bool:
        """QR 申込を受け付けるか。支払いと、特定商取引法などの表記がそろっているときだけ。"""
        return self.payments is not None and not self.legal.get("missing")


def build_services() -> Services:
    production = env("MMCLOUD_ENV", "development") == "production"
    store, ai_kind = env("MMCLOUD_STORE", "memory"), env("MMCLOUD_AI", "fake")
    payment_kind = env("MMCLOUD_PAYMENT", "none" if production else "fake")
    auth_kind, mail_kind = env("MMCLOUD_AUTH", "dev"), env("MMCLOUD_MAIL", "console")
    secret_key = env("MMCLOUD_SECRET_KEY")

    if production:
        problems = []
        if store != "gcp":
            problems.append("MMCLOUD_STORE=gcp")
        if ai_kind != "gemini":
            problems.append("MMCLOUD_AI=gemini")
        if auth_kind != "firebase":
            problems.append("MMCLOUD_AUTH=firebase")
        if mail_kind != "sendgrid":
            problems.append("MMCLOUD_MAIL=sendgrid")
        if len(secret_key) < 32:
            problems.append("MMCLOUD_SECRET_KEY（32文字以上）")
        if not env("MMCLOUD_TASK_TOKEN"):
            problems.append("MMCLOUD_TASK_TOKEN")
        if payment_kind not in ("stripe", "none"):
            problems.append("MMCLOUD_PAYMENT=stripe か none")
        for name in ("FIRESTORE_EMULATOR_HOST", "STORAGE_EMULATOR_HOST",
                     "FIREBASE_AUTH_EMULATOR_HOST", "SENDGRID_API_URL", "STRIPE_API_BASE"):
            if env(name):
                problems.append(f"{name} を外す（エミュレータ用）")
        if problems:
            raise ConfigError("本番では次の設定が要ります: " + ", ".join(problems))
    secret_key = secret_key or secrets.token_hex(32)

    clock = SystemClock()
    if store == "gcp":
        from google.cloud import firestore

        from .adapters.gcp import FirestoreAuditLog, FirestoreRepository, GcsBlobStore
        client = firestore.Client(project=env("GOOGLE_CLOUD_PROJECT") or None)
        user_repo = FirestoreRepository(client, "users", User)
        site_repo = FirestoreRepository(client, "sites", Site)
        panel_repo = FirestoreRepository(client, "panels", Panel)
        display_repo = FirestoreRepository(client, "displays", Display)
        draft_repo = FirestoreRepository(client, "design_drafts", DesignDraft)
        app_repo = FirestoreRepository(client, "applications", Application)
        scan_repo = FirestoreRepository(client, "qr_scans", QrScan)
        from .adapters.payments import FakeCheckout
        fake_checkout_repo = FirestoreRepository(client, "fake_checkouts", FakeCheckout)
        audit_log = FirestoreAuditLog(client)
        if not env("MMCLOUD_BUCKET"):
            raise ConfigError("MMCLOUD_BUCKET を設定してください")
        blobs = GcsBlobStore(env("MMCLOUD_BUCKET"), env("GOOGLE_CLOUD_PROJECT") or None)
    else:
        from .adapters.memory import LocalBlobStore, MemoryAuditLog, MemoryRepository
        user_repo, site_repo, panel_repo = MemoryRepository(), MemoryRepository(), MemoryRepository()
        display_repo, draft_repo = MemoryRepository(), MemoryRepository()
        app_repo, scan_repo, fake_checkout_repo = (MemoryRepository(), MemoryRepository(),
                                                   MemoryRepository())
        audit_log = MemoryAuditLog()
        blobs = LocalBlobStore(env("MMCLOUD_DATA_DIR", ".data"))

    if ai_kind == "gemini":
        from .adapters.gemini import GeminiChecker, GeminiClient
        project = env("GOOGLE_CLOUD_PROJECT")
        if not project:
            raise ConfigError("GOOGLE_CLOUD_PROJECT を設定してください")
        ai = GeminiClient(project, env("GEMINI_LOCATION", "asia-northeast1"),
                          env("GEMINI_MODEL", "gemini-2.5-flash"))
        checker = GeminiChecker(ai)
    else:
        from .adapters.memory import FakeAiClient, FakeChecker
        ai = FakeAiClient()
        checker = FakeChecker()

    if auth_kind == "firebase":
        from .adapters.auth import FirebaseAuth
        auth = FirebaseAuth(env("GOOGLE_CLOUD_PROJECT"))
    else:
        from .adapters.auth import DevAuth
        auth = DevAuth()

    if mail_kind == "sendgrid":
        from .adapters.mailer import SENDGRID_URL, SendGridMailer
        try:
            mailer = SendGridMailer(env("SENDGRID_API_KEY"), env("MAIL_FROM"),
                                    env("MAIL_FROM_NAME", "Media Mesh"),
                                    url=env("SENDGRID_API_URL") or SENDGRID_URL)
        except ValueError as e:
            raise ConfigError(str(e)) from e
    else:
        from .adapters.mailer import ConsoleMailer
        mailer = ConsoleMailer()

    payments = None
    if payment_kind == "stripe":
        from .adapters.payments import STRIPE_API, StripePayments
        try:
            payments = StripePayments(env("STRIPE_SECRET_KEY"), env("STRIPE_WEBHOOK_SECRET"),
                                      api_base=env("STRIPE_API_BASE") or STRIPE_API)
        except ValueError as e:
            raise ConfigError(str(e)) from e
    elif payment_kind == "fake":
        from .adapters.payments import FakePayments
        payments = FakePayments(fake_checkout_repo)
    elif payment_kind != "none":
        raise ConfigError("MMCLOUD_PAYMENT は fake / stripe / none のどれかです")

    from .adapters.renderer import PillowRenderer
    renderer = PillowRenderer(font_path=env("MMCLOUD_FONT") or None,
                              pix_fmt=env("MMCLOUD_VIDEO_PIX_FMT") or None)
    catalog = TemplateCatalog.load(env("MMCLOUD_TEMPLATES_DIR") or None)
    auditor = Auditor(audit_log, clock)
    design = DesignService(drafts=draft_repo, displays=display_repo, panels=panel_repo,
                           catalog=catalog, ai=ai, renderer=renderer, blobs=blobs,
                           auditor=auditor, clock=clock,
                           ai_timeout_seconds=float(env("MMCLOUD_AI_TIMEOUT", "30")),
                           max_regenerations=int(env("MMCLOUD_MAX_REGENERATIONS", "5")))
    qr = QrSettings()
    for attr, name in (("price_notice", "MMCLOUD_QR_PRICE_NOTICE"),
                       ("price_personal", "MMCLOUD_QR_PRICE_PERSONAL"),
                       ("lead_days", "MMCLOUD_QR_LEAD_DAYS"),
                       ("daily_capacity", "MMCLOUD_QR_DAILY_CAPACITY"),
                       ("max_regenerations", "MMCLOUD_QR_MAX_REGENERATIONS"),
                       ("rate_limit", "MMCLOUD_QR_RATE_LIMIT"),
                       ("retention_days", "MMCLOUD_QR_RETENTION_DAYS")):
        if env(name):
            setattr(qr, attr, int(env(name)))

    return Services(
        users=UserService(user_repo, auditor, clock=clock),
        panels=PanelService(panel_repo, site_repo, user_repo, auditor, mailer, clock,
                            silent_after_minutes=int(env("MMCLOUD_SILENT_MINUTES", "15"))),
        design=design,
        catalog=catalog, user_repo=user_repo, site_repo=site_repo, display_repo=display_repo,
        audit_log=audit_log, blobs=blobs, auth=auth, production=production,
        secret_key=secret_key, task_token=env("MMCLOUD_TASK_TOKEN"),
        firebase_web={"apiKey": env("FIREBASE_API_KEY"),
                      "authDomain": env("FIREBASE_AUTH_DOMAIN"),
                      "projectId": env("GOOGLE_CLOUD_PROJECT"),
                      "emulatorUrl": "" if production else env("FIREBASE_AUTH_EMULATOR_URL")},
        apps=ApplicationService(applications=app_repo, panels=panel_repo, scans=scan_repo,
                                design=design, payments=payments, mailer=mailer, auditor=auditor,
                                clock=clock, settings=qr, checker=checker, sites=site_repo),
        payments=payments,
        legal=load_legal(env("MMCLOUD_LEGAL_FILE"), production),
        public_url=env("MMCLOUD_PUBLIC_URL").rstrip("/"),
        trust_proxy=env("MMCLOUD_TRUST_PROXY", "1" if production else "0") == "1",
    )


# 特定商取引法の表記などの項目（FR-406）。中身は ZIGEN が決める（Q-06, Q-10, Q-23）
LEGAL_KEYS = ("seller", "representative", "address", "phone", "email", "price_note",
              "payment_timing", "delivery", "refund", "content_rules")
LEGAL_PLACEHOLDER = "【未定】ZIGEN が決める（Q-06・Q-10・Q-23）"


def load_legal(path: str, production: bool) -> dict:
    """表記を JSON から読む。無いとき、開発では仮の文言で開き、本番では QR 申込を開かない。"""
    if path:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        lacking = [k for k in LEGAL_KEYS if not data.get(k)]
        if lacking:
            raise ConfigError(f"{path} に次の項目がありません: {', '.join(lacking)}")
        return data
    data = {k: LEGAL_PLACEHOLDER for k in LEGAL_KEYS}
    data["content_rules"] = [LEGAL_PLACEHOLDER]
    data["placeholder"] = True
    if production:
        data["missing"] = True
    return data

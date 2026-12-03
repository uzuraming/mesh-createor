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
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass

from .domain.design import DesignService
from .domain.models import Display, DesignDraft, Panel, Site, User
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


def build_services() -> Services:
    production = env("MMCLOUD_ENV", "development") == "production"
    store, ai_kind = env("MMCLOUD_STORE", "memory"), env("MMCLOUD_AI", "fake")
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
        for name in ("FIRESTORE_EMULATOR_HOST", "STORAGE_EMULATOR_HOST",
                     "FIREBASE_AUTH_EMULATOR_HOST", "SENDGRID_API_URL"):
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
        audit_log = FirestoreAuditLog(client)
        if not env("MMCLOUD_BUCKET"):
            raise ConfigError("MMCLOUD_BUCKET を設定してください")
        blobs = GcsBlobStore(env("MMCLOUD_BUCKET"), env("GOOGLE_CLOUD_PROJECT") or None)
    else:
        from .adapters.memory import LocalBlobStore, MemoryAuditLog, MemoryRepository
        user_repo, site_repo, panel_repo = MemoryRepository(), MemoryRepository(), MemoryRepository()
        display_repo, draft_repo = MemoryRepository(), MemoryRepository()
        audit_log = MemoryAuditLog()
        blobs = LocalBlobStore(env("MMCLOUD_DATA_DIR", ".data"))

    if ai_kind == "gemini":
        from .adapters.gemini import GeminiClient
        project = env("GOOGLE_CLOUD_PROJECT")
        if not project:
            raise ConfigError("GOOGLE_CLOUD_PROJECT を設定してください")
        ai = GeminiClient(project, env("GEMINI_LOCATION", "asia-northeast1"),
                          env("GEMINI_MODEL", "gemini-2.5-flash"))
    else:
        from .adapters.memory import FakeAiClient
        ai = FakeAiClient()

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

    from .adapters.renderer import PillowRenderer
    renderer = PillowRenderer(font_path=env("MMCLOUD_FONT") or None,
                              pix_fmt=env("MMCLOUD_VIDEO_PIX_FMT") or None)
    catalog = TemplateCatalog.load(env("MMCLOUD_TEMPLATES_DIR") or None)
    auditor = Auditor(audit_log, clock)

    return Services(
        users=UserService(user_repo, auditor, clock=clock),
        panels=PanelService(panel_repo, site_repo, user_repo, auditor, mailer, clock,
                            silent_after_minutes=int(env("MMCLOUD_SILENT_MINUTES", "15"))),
        design=DesignService(drafts=draft_repo, displays=display_repo, panels=panel_repo,
                             catalog=catalog, ai=ai, renderer=renderer, blobs=blobs,
                             auditor=auditor, clock=clock,
                             ai_timeout_seconds=float(env("MMCLOUD_AI_TIMEOUT", "30")),
                             max_regenerations=int(env("MMCLOUD_MAX_REGENERATIONS", "5"))),
        catalog=catalog, user_repo=user_repo, site_repo=site_repo, display_repo=display_repo,
        audit_log=audit_log, blobs=blobs, auth=auth, production=production,
        secret_key=secret_key, task_token=env("MMCLOUD_TASK_TOKEN"),
        firebase_web={"apiKey": env("FIREBASE_API_KEY"),
                      "authDomain": env("FIREBASE_AUTH_DOMAIN"),
                      "projectId": env("GOOGLE_CLOUD_PROJECT"),
                      "emulatorUrl": "" if production else env("FIREBASE_AUTH_EMULATOR_URL")},
    )

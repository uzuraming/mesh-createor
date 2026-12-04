"""この案件の 02-behavior/*.feature を実行するステップ定義。
`bdd/run.py` から読み込まれる。ドメイン（src/mmcloud/domain）を、メモリ上の代わりの部品で動かす。
外のサービス（Firestore、Gemini、ffmpeg など）は使わないので、標準ライブラリだけで走る。

  python3 bdd/run.py --features projects/media-mesh-ad-cloud/02-behavior \
                     --steps projects/media-mesh-ad-cloud/tests/steps
"""
import inspect
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

from gherkin_runner import given, step, then, when

SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src"))
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from mmcloud.adapters.mailer import ConsoleMailer  # noqa: E402
from mmcloud.adapters.memory import (FakeAiClient, FakeChecker, FakeRenderer, FixedClock,  # noqa: E402
                                     MemoryAuditLog, MemoryBlobStore, MemoryRepository)
from mmcloud.domain import text_rules  # noqa: E402
from mmcloud.adapters.payments import FakePayments  # noqa: E402
from mmcloud.domain.applications import JST, ApplicationService  # noqa: E402
from mmcloud.domain.design import DesignService  # noqa: E402
from mmcloud.domain.errors import Forbidden, LimitReached, NotFound, ValidationError  # noqa: E402
from mmcloud.domain.models import ROLE_ZIGEN, Proposal, User  # noqa: E402
from mmcloud.domain.panels import PanelService  # noqa: E402
from mmcloud.domain.templates import TemplateCatalog  # noqa: E402
from mmcloud.domain.users import Auditor, UserService  # noqa: E402

START = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
FIELD_NAMES = {"名前": "name", "住所": "address", "緯度": "latitude", "経度": "longitude",
               "横": "width", "縦": "height", "向き": "orientation", "点灯開始": "lit_from",
               "点灯終了": "lit_until"}


# ---- 世界（シナリオごとに作り直す） ---------------------------------------------

def _world(ctx):
    if getattr(ctx, "w", None) is not None:
        return ctx.w

    class W:
        pass

    w = W()
    w.clock = FixedClock(START)
    w.users_repo, w.sites, w.panels_repo = MemoryRepository(), MemoryRepository(), MemoryRepository()
    w.displays, w.drafts = MemoryRepository(), MemoryRepository()
    w.audit = MemoryAuditLog()
    w.auditor = Auditor(w.audit, w.clock)
    w.mailer = ConsoleMailer()
    w.ai = FakeAiClient()
    w.renderer = FakeRenderer()
    w.blobs = MemoryBlobStore()
    w.catalog = TemplateCatalog.load()
    w.users = UserService(w.users_repo, w.auditor, clock=w.clock)
    w.panels = PanelService(w.panels_repo, w.sites, w.users_repo, w.auditor, w.mailer, w.clock)
    w.ai_timeout, w.max_regen = 30.0, 5
    w.applications, w.scans = MemoryRepository(), MemoryRepository()
    w.payments = FakePayments(MemoryRepository())
    w.checker = FakeChecker()
    _rebuild_design(w)
    w.apps = ApplicationService(applications=w.applications, panels=w.panels_repo, scans=w.scans,
                                design=w.design, payments=w.payments, mailer=w.mailer,
                                auditor=w.auditor, clock=w.clock, checker=w.checker, sites=w.sites)
    ctx.w = w
    ctx.error = None
    return w


def _rebuild_design(w):
    w.design = DesignService(drafts=w.drafts, displays=w.displays, panels=w.panels_repo,
                             catalog=w.catalog, ai=w.ai, renderer=w.renderer, blobs=w.blobs,
                             auditor=w.auditor, clock=w.clock, ai_timeout_seconds=w.ai_timeout,
                             max_regenerations=w.max_regen)
    if getattr(w, "apps", None) is not None:
        w.apps.design = w.design


def _capture(ctx, fn):
    ctx.error = None
    try:
        return fn()
    except (ValidationError, Forbidden, LimitReached, NotFound) as e:
        ctx.error = e
        return None


def _panel(w, name):
    return next(p for p in w.panels_repo.list() if p.name == name)


def _panel_data(w, **override):
    data = {"name": "1号", "site_id": w.site.id, "address": "札幌市中央区", "latitude": "43.06",
            "longitude": "141.35", "width": "135", "height": "70", "orientation": "北向き",
            "lit_from": "07:00", "lit_until": "22:00"}
    data.update(override)
    return data


def _names(text):
    return re.findall(r'"([^"]+)"', text)


# ---- 共通 -----------------------------------------------------------------

@given(r'ZIGEN の管理者 "(?P<email>[^"]+)" がログインしている')
def _(ctx, email):
    w = _world(ctx)
    ctx.actor = w.users.create("system", email=email, display_name="管理者", role=ROLE_ZIGEN)


@given(r'設置先 "(?P<name>[^"]+)" が登録されている')
def _(ctx, name):
    w = _world(ctx)
    w.site = w.panels.create_site(ctx.actor, name=name)


@then(r'操作記録に "(?P<action>[^"]+)" が残る')
def _(ctx, action):
    actions = [e.action for e in ctx.w.audit.list()]
    assert action in actions, f"操作記録: {actions}"


@then(r'(?:登録できず|頼めず|書き出せず|変換できず|追加できず|止められず|申し込めず) "(?P<field>[^"]+)" に理由が示される')
def _(ctx, field):
    assert isinstance(ctx.error, ValidationError), f"検証エラーになっていない: {ctx.error!r}"
    assert field in ctx.error.errors, f"理由のある項目: {ctx.error.errors}"


# ---- パネル管理 -------------------------------------------------------------

@when(r'次の内容でパネルを登録する')
def _(ctx):
    w = ctx.w
    for row in ctx.table:
        data = {FIELD_NAMES[k]: v for k, v in row.items()}
        data["site_id"] = w.site.id
        w.panels.register(ctx.actor, data)


@when(r'パネルを "(?P<field>[^"]+)" を "(?P<value>[^"]*)" にして登録する')
def _(ctx, field, value):
    w = ctx.w
    _capture(ctx, lambda: w.panels.register(ctx.actor, _panel_data(w, **{field: value})))


@then(r'登録の結果は "(?P<result>成功|失敗)" である')
def _(ctx, result):
    assert (ctx.error is None) == (result == "成功"), f"結果: {ctx.error!r}"


@given(r'設置先の利用者でログインしている')
def _(ctx):
    w = ctx.w
    ctx.actor = User(id="site-user", email="site@example.com", display_name="設置先",
                     role="site", site_id=w.site.id)
    w.users_repo.save(ctx.actor)


@then(r'権限がないと断られる')
def _(ctx):
    assert isinstance(ctx.error, Forbidden), f"断られていない: {ctx.error!r}"


@given(r'パネル "(?P<a>[^"]+)" と "(?P<b>[^"]+)" が登録されている')
def _(ctx, a, b):
    w = ctx.w
    for name in (a, b):
        w.panels.register(ctx.actor, _panel_data(w, name=name))


@step(r'(?:(?P<n>\d+) 分たってから)?パネル "(?P<name>[^"]+)" から(?:機械の版 "(?P<version>[^"]+)" で)?問い合わせがあった')
def _(ctx, n, name, version):
    w = ctx.w
    if n:
        w.clock.advance(timedelta(minutes=int(n)))
    w.panels.record_heartbeat(_panel(w, name).id, device_version=version or "1.2.0",
                              current_display_id=None)


@step(r'(?:さらに )?(?P<n>\d+) 分たつ')
def _(ctx, n):
    ctx.w.clock.advance(timedelta(minutes=int(n)))


@given(r'メールの送信が (?P<n>\d+) 回失敗する')
def _(ctx, n):
    mailer = ctx.w.mailer
    original = mailer.send
    remaining = [int(n)]

    def flaky(to, subject, body):
        if remaining[0] > 0:
            remaining[0] -= 1
            raise RuntimeError("送信サービスが落ちている")
        original(to, subject, body)
    mailer.send = flaky


@step(r'(?:さらに )?(?P<n>\d+) 分たってから連絡なしの確認が動く')
def _(ctx, n):
    ctx.w.clock.advance(timedelta(minutes=int(n)))
    try:
        ctx.w.panels.check_silent()
    except RuntimeError:
        pass  # 定期処理は失敗で終わり、次の回にまた動く


def _status_rows(ctx):
    admin = next(u for u in ctx.w.users_repo.list() if u.role == ROLE_ZIGEN)
    return ctx.w.panels.list_status(admin)


@then(r'パネル "(?P<name>[^"]+)" が一覧に "(?P<status>[^"]+)" で表示される')
def _(ctx, name, status):
    row = next(r for r in _status_rows(ctx) if r.panel.name == name)
    assert row.status == status, f"{name} の状態: {row.status}"


@then(r'一覧の先頭はパネル "(?P<name>[^"]+)" である')
def _(ctx, name):
    assert _status_rows(ctx)[0].panel.name == name


@then(r'パネル "(?P<name>[^"]+)" の機械の版は "(?P<version>[^"]+)" と表示される')
def _(ctx, name, version):
    row = next(r for r in _status_rows(ctx) if r.panel.name == name)
    assert row.panel.device_version == version


@then(r'"(?P<email>[^"]+)" に連絡なしのメールが (?P<n>\d+) 通届き "(?P<name>[^"]+)" が書かれている')
def _(ctx, email, n, name):
    mails = [m for m in ctx.w.mailer.sent if email in m[0] and "連絡なし" in m[1]]
    assert len(mails) == int(n), f"届いたメール: {len(mails)} 通"
    assert all(name in body for _, _, body in mails)


@then(r'連絡なしのメールは届かない')
def _(ctx):
    assert ctx.w.mailer.sent == [], ctx.w.mailer.sent


# ---- AI の表示づくり ---------------------------------------------------------

def _size(text):
    w, h = text.split("×")
    return w, h


@given(r'ドット数 "(?P<s1>[^"]+)" のパネル "(?P<n1>[^"]+)" と "(?P<s2>[^"]+)" のパネル "(?P<n2>[^"]+)" が登録されている')
def _(ctx, s1, n1, s2, n2):
    w = ctx.w
    for size, name in ((s1, n1), (s2, n2)):
        width, height = _size(size)
        w.panels.register(ctx.actor, _panel_data(w, name=name, width=width, height=height))


@given(r'ドット数 "(?P<size>[^"]+)" のパネル "(?P<name>[^"]+)" も登録されている')
def _(ctx, size, name):
    width, height = _size(size)
    ctx.w.panels.register(ctx.actor, _panel_data(ctx.w, name=name, width=width, height=height))


@step(r'種類 "(?P<kind>[^"]*)" で "(?P<msg>[^"]*)" を店 "(?P<shop>[^"]*)" 住所 "(?P<addr>[^"]*)" で頼(?:む|んである)')
def _(ctx, kind, msg, shop, addr):
    w = ctx.w
    started = time.monotonic()
    ctx.draft = _capture(ctx, lambda: w.design.start(ctx.actor, {
        "kind": kind, "message": msg, "shop_name": shop, "address_or_url": addr}))
    ctx.elapsed = time.monotonic() - started


@then(r'(?:(?P<sec>\d+) 秒以内に)?案が (?P<n>\d+) つ出る')
def _(ctx, sec, n):
    assert ctx.error is None, ctx.error
    assert len(ctx.draft.proposals) == int(n), ctx.draft.proposals
    if sec:
        assert ctx.elapsed < int(sec), f"{ctx.elapsed:.2f} 秒かかった"


@then(r'どの案も1行目は6文字以内、2行目は7文字以内である')
def _(ctx):
    for p in ctx.draft.proposals:
        assert text_rules.check_lines(p.line1, p.line2, p.band) == {}, p
        assert len(p.line1) <= 6 and len(p.line2) <= 7, p


@then(r'どの案の帯も "(?P<band>[^"]+)" である')
def _(ctx, band):
    assert all(p.band == band for p in ctx.draft.proposals)


@then(r'3つの案の文はすべて違う')
def _(ctx):
    assert len({(p.line1, p.line2) for p in ctx.draft.proposals}) == 3


def _set_ai(ctx, behavior):
    ctx.w.ai.behavior = behavior


@given(r'AI は1行目が "(?P<line1>[^"]+)" の案を1つと、決まりを守る案を2つ返す')
def _(ctx, line1):
    def behavior(req):
        return [Proposal(line1=line1, line2="二行目", band=req.address_or_url, template="snow",
                         fg="#ffffff", bg="#000000"),
                Proposal(line1="本日限り", line2="お得です", band=req.address_or_url,
                         template="snow", fg="#ffffff", bg="#000000"),
                Proposal(line1="冬の特価", line2="最大半額", band=req.address_or_url,
                         template="tree", fg="#ffffff", bg="#000000")]
    _set_ai(ctx, behavior)


@given(r'AI は失敗する')
def _(ctx):
    def behavior(req):
        raise RuntimeError("AI が落ちた")
    _set_ai(ctx, behavior)


@given(r'AI の待ち時間は (?P<timeout>[\d.]+) 秒で、AI は (?P<sec>\d+) 秒かかる')
def _(ctx, timeout, sec):
    w = ctx.w
    w.ai_timeout = float(timeout)
    _rebuild_design(w)

    def behavior(req):
        time.sleep(int(sec))
        return []
    _set_ai(ctx, behavior)


@given(r'AI は絵柄 "(?P<template>[^"]+)" の案を返す')
def _(ctx, template):
    _set_ai(ctx, lambda req: [Proposal(line1="本日限り", line2="お得", band=req.address_or_url,
                                       template=template, fg="#ffffff", bg="#000000")])


@then(r'型だけで作った案が (?P<n>\d+) つ含まれる')
def _(ctx, n):
    got = sum(1 for p in ctx.draft.proposals if p.source == "fallback")
    assert got == int(n), f"型だけの案: {got}"


@then(r'AI がうまくいかなかったことが示される')
def _(ctx):
    assert ctx.draft.ai_failed


@then(r'どの案の絵柄も用意した型のどれかである')
def _(ctx):
    ids = set(ctx.w.catalog.ids())
    assert all(p.template in ids for p in ctx.draft.proposals)


@given(r'追加の型 "(?P<tid>[^"]+)" "(?P<label>[^"]+)" が種類 "(?P<kind>[^"]+)" 向けに置いてある')
def _(ctx, tid, label, kind):
    d = tempfile.mkdtemp()
    with open(os.path.join(d, f"{tid}.json"), "w", encoding="utf-8") as f:
        json.dump({"id": tid, "label": label, "bg": "#2a0a1a", "fg": "#ffd6e7",
                   "kinds": [kind]}, f, ensure_ascii=False)
    ctx.w.catalog = TemplateCatalog.load(d)


@then(r'選べる絵柄に "(?P<label>[^"]+)" が含まれ、全部で (?P<n>\d+) 種類ある')
def _(ctx, label, n):
    labels = [t.label for t in ctx.w.catalog.all()]
    assert label in labels and len(labels) == int(n), labels


@given(r'作り直しの上限は (?P<n>\d+) 回である')
def _(ctx, n):
    ctx.w.max_regen = int(n)
    _rebuild_design(ctx.w)


@when(r'(?P<n>\d+) 回作り直す')
def _(ctx, n):
    for _ in range(int(n)):
        ctx.draft = ctx.w.design.regenerate(ctx.actor, ctx.draft.id)


@then(r'残りの作り直しは (?P<n>\d+) 回である')
def _(ctx, n):
    assert ctx.w.design.remaining_regenerations(ctx.draft) == int(n)


@then(r'もう1回作り直そうとすると断られる')
def _(ctx):
    _capture(ctx, lambda: ctx.w.design.regenerate(ctx.actor, ctx.draft.id))
    assert isinstance(ctx.error, LimitReached), ctx.error


def _export(ctx, index, edits, panel_text, seconds=10):
    w = ctx.w
    panel_ids = [_panel(w, n).id for n in _names(panel_text)] if panel_text else []
    ctx.display = _capture(ctx, lambda: w.design.export(ctx.actor, ctx.draft.id, int(index) - 1,
                                                        edits, panel_ids, seconds))


@when(r'案 (?P<i>\d+) の1行目を "(?P<line1>[^"]+)"、絵柄を "(?P<template>[^"]+)"、文字色を "(?P<fg>[^"]+)" に直して(?P<panels>パネル .+) 向けに (?P<sec>\d+) 秒で書き出す')
def _(ctx, i, line1, template, fg, panels, sec):
    _export(ctx, i, {"line1": line1, "template": template, "fg": fg}, panels, int(sec))


@when(r'案 (?P<i>\d+) をそのまま(?P<panels>パネル .+) 向けに (?P<sec>\d+) 秒で書き出す')
def _(ctx, i, panels, sec):
    _export(ctx, i, {}, panels, int(sec))


@when(r'案 (?P<i>\d+) の1行目を "(?P<line1>[^"]+)"、2行目を "(?P<line2>[^"]+)" にして(?P<panels>パネル .+) 向けに書き出す')
def _(ctx, i, line1, line2, panels):
    _export(ctx, i, {"line1": line1, "line2": line2}, panels)


@when(r'案 (?P<i>\d+) の "(?P<field>[^"]+)" を "(?P<value>[^"]*)" に直して書き出そうとする')
def _(ctx, i, field, value):
    w = ctx.w
    panels = '"1号"'
    if field == "seconds":
        _export(ctx, i, {}, panels, value)
    else:
        _export(ctx, i, {field: value}, panels)
    assert w is ctx.w


@when(r'案 (?P<i>\d+) をどのパネルも選ばずに書き出そうとする')
def _(ctx, i):
    _export(ctx, i, {}, "")


@then(r'表示物が登録され、区分は "(?P<category>[^"]+)" である')
def _(ctx, category):
    assert ctx.error is None, ctx.error
    saved = ctx.w.displays.get(ctx.display.id)
    assert saved is not None and saved.category == category, saved


def _sizes(ctx):
    return sorted(f"{r.width}×{r.height}" for r in ctx.display.renditions)


@then(r'書き出しは "(?P<a>[^"]+)" と "(?P<b>[^"]+)" の動画と静止画が 1 組ずつある')
def _(ctx, a, b):
    assert _sizes(ctx) == sorted([a, b]), _sizes(ctx)
    for r in ctx.display.renditions:
        assert ctx.w.blobs.get(r.video_path) and ctx.w.blobs.get(r.image_path)


@then(r'書き出しは "(?P<a>[^"]+)" の動画と静止画が 1 組だけある')
def _(ctx, a):
    assert _sizes(ctx) == [a], _sizes(ctx)


@then(r'表示物の文の1行目は "(?P<line1>[^"]+)" である')
def _(ctx, line1):
    assert ctx.display.proposal.line1 == line1


@when(r'企業広告の素材 "(?P<filename>[^"]+)" を名前 "(?P<title>[^"]+)" で(?P<panels>パネル .+) 向けに変換する')
def _(ctx, filename, title, panels):
    w = ctx.w
    panel_ids = [_panel(w, n).id for n in _names(panels)]
    ctx.display = _capture(ctx, lambda: w.design.upload(
        ctx.actor, data=b"dummy", filename=filename, title=title, panel_ids=panel_ids))


# ---- 利用者管理 -------------------------------------------------------------

@step(r'"(?P<email>[^"]+)" を名前 "(?P<name>[^"]+)" で (?:ZIGEN|"(?P<role>[^"]+)") として追加(?:する|してある)')
def _(ctx, email, name, role):
    w = ctx.w
    _capture(ctx, lambda: w.users.create(ctx.actor.id, email=email, display_name=name,
                                         role=role or ROLE_ZIGEN, actor=ctx.actor))


@then(r'"(?P<email>[^"]+)" は ZIGEN として登録されている')
def _(ctx, email):
    u = ctx.w.users.find_by_email(email)
    assert u is not None and u.role == ROLE_ZIGEN and u.active


@when(r'"(?P<email>[^"]+)" のアカウントを止める')
def _(ctx, email):
    w = ctx.w
    target = w.users.find_by_email(email)
    _capture(ctx, lambda: w.users.set_active(ctx.actor, target.id, False))


@then(r'"(?P<email>[^"]+)" ではパネルを登録できない')
def _(ctx, email):
    w = ctx.w
    user = w.users.find_by_email(email)
    w.site = w.panels.create_site(ctx.actor, name="テスト商店街")
    _capture(ctx, lambda: w.panels.register(user, _panel_data(w)))
    assert isinstance(ctx.error, Forbidden), ctx.error


@then(r'操作記録の "(?P<action>[^"]+)" には操作した人 "(?P<email>[^"]+)" と時刻が入っている')
def _(ctx, action, email):
    w = ctx.w
    entry = next(e for e in w.audit.list() if e.action == action)
    assert entry.actor_id == w.users.find_by_email(email).id
    assert entry.at == START


@then(r'操作記録には追記と参照の手段しかない')
def _(ctx):
    from mmcloud.adapters.gcp import FirestoreAuditLog
    for cls in (MemoryAuditLog, FirestoreAuditLog):
        public = {n for n, _ in inspect.getmembers(cls, inspect.isfunction) if not n.startswith("_")}
        assert public == {"append", "list"}, f"{cls.__name__}: {public}"


# ---- QR 申込と支払い（F4, F5） ----------------------------------------------------

PLAN_NAMES = {"お店の告知": "notice", "個人・非営利": "personal", "お祝い": "personal"}
AGREE_ALL = {"agree_rules": "1", "agree_law": "1", "agree_refund": "1"}
AGREE_LABELS = {"内容の基準": "agree_rules", "特定商取引法に基づく表記": "agree_law",
                "返金の決まり": "agree_refund"}


def _jst(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=JST).astimezone(timezone.utc)


@given(r'今は日本時間 "(?P<at>[^"]+)" である')
def _(ctx, at):
    w = _world(ctx)
    w.clock._now = _jst(at)


@given(r'QR のあるパネル "(?P<name>[^"]+)"（(?P<w_>\d+)×(?P<h>\d+)）がある')
def _(ctx, name, w_, h):
    w = ctx.w
    w.qr_admin = w.users.create("system", email="qr-setup@example.com", display_name="準備",
                                role=ROLE_ZIGEN)
    w.site = w.panels.create_site(w.qr_admin, name="テスト商店街")
    panel = w.panels.register(w.qr_admin, _panel_data(w, name=name, width=w_, height=h))
    ctx.panel = w.apps.issue_qr(w.qr_admin, panel.id)


@given(r'承認する ZIGEN の管理者 "(?P<email>[^"]+)" がいる')
def _(ctx, email):
    ctx.admin = ctx.w.users.create("system", email=email, display_name="管理者", role=ROLE_ZIGEN)


def _token(ctx):
    return ctx.w.panels_repo.get(ctx.panel.id).qr_token


@when(r'パネル "(?P<name>[^"]+)" の QR を (?P<n>\d+) 回読む')
def _(ctx, name, n):
    for _ in range(int(n)):
        ctx.opened = ctx.w.apps.record_scan(_token(ctx))


@then(r'申込ページはパネル "(?P<name>[^"]+)" のものである')
def _(ctx, name):
    assert ctx.opened.name == name


@then(r'パネル "(?P<name>[^"]+)" の QR 読取数は (?P<n>\d+) である')
def _(ctx, name, n):
    assert ctx.w.apps.scan_count(_panel(ctx.w, name).id) == int(n)


@given(r'パネル "(?P<name>[^"]+)" の今の QR を控えておく')
def _(ctx, name):
    ctx.old_token = _token(ctx)


@when(r'ZIGEN がパネル "(?P<name>[^"]+)" の QR を作り直す')
def _(ctx, name):
    ctx.w.apps.issue_qr(ctx.admin, _panel(ctx.w, name).id)


@then(r'控えておいた QR では申込ページが開かない')
def _(ctx):
    _capture(ctx, lambda: ctx.w.apps.record_scan(ctx.old_token))
    assert isinstance(ctx.error, NotFound), ctx.error


@then(r'新しい QR では申込ページが開く')
def _(ctx):
    assert ctx.w.apps.record_scan(_token(ctx)).id == ctx.panel.id


def _start(ctx, plan, kind, message, client="me"):
    data = {"plan": PLAN_NAMES[plan], "kind": kind, "message": message,
            "shop_name": "" if plan == "お祝い" else "山田商店", "address_or_url": "札幌市中央区"}
    return ctx.w.apps.start(_token(ctx), data, client_key=client)


@step(r'"(?P<plan>[^"]+)" を種類 "(?P<kind>[^"]*)" と文 "(?P<message>[^"]*)" で申し込み始め(?:る|ている)')
def _(ctx, plan, kind, message):
    ctx.app = ctx.draft = _capture(ctx, lambda: _start(ctx, plan, kind, message))


@when(r'"お祝い" を文 "(?P<message>[^"]*)" で、帯を空けて申し込み始める')
def _(ctx, message):
    data = {"plan": PLAN_NAMES["お祝い"], "message": message, "address_or_url": ""}
    ctx.app = ctx.draft = _capture(ctx, lambda: ctx.w.apps.start(_token(ctx), data, client_key="me"))


@then(r'申込は (?P<days>\d+) 日間、(?P<amount>\d+) 円である')
def _(ctx, days, amount):
    assert (ctx.app.days, ctx.app.amount) == (int(days), int(amount)), (ctx.app.days, ctx.app.amount)


@when(r'案を (?P<n>\d+) 回作り直す')
def _(ctx, n):
    _capture(ctx, lambda: [ctx.w.apps.regenerate(ctx.app.id) for _ in range(int(n))])


@when(r'案をもう1回作り直す')
def _(ctx):
    _capture(ctx, lambda: ctx.w.apps.regenerate(ctx.app.id))


@then(r'作り直せる')
def _(ctx):
    assert ctx.error is None, ctx.error


@then(r'作り直せないと断られる')
def _(ctx):
    assert isinstance(ctx.error, LimitReached), ctx.error


def _options(ctx, app=None):
    app = ctx.w.apps.get((app or ctx.app).id)
    return {o.date: o.available for o in ctx.w.apps.day_options(app)}


@then(r'選べる最初の日は "(?P<d>[^"]+)" である')
def _(ctx, d):
    assert list(_options(ctx))[0] == d, list(_options(ctx))[0]


@then(r'選べる最後の日は "(?P<d>[^"]+)" である')
def _(ctx, d):
    assert list(_options(ctx))[-1] == d, list(_options(ctx))[-1]


@when(r'表示する日に "(?P<d>[^"]+)" を選ぶ')
def _(ctx, d):
    _capture(ctx, lambda: ctx.w.apps.choose_date(ctx.app.id, d))


@then(r'(?P<other>ほかの人には )?"(?P<d>[^"]+)" (?:は|が)(?:また)?(?P<ok>選べる|選べない)')
def _(ctx, other, d, ok):
    if other:
        probe = _start(ctx, "お祝い", "お祝い", "おめでとう", client="probe-" + new_id_short())
        got = _options(ctx, probe).get(d, False)
    else:
        got = _options(ctx).get(d, False)
    assert got == (ok == "選べる"), f"{d}: {got}"


def new_id_short():
    import uuid
    return uuid.uuid4().hex[:8]


def _pay_flow(ctx, plan, d, email, client):
    w = ctx.w
    app = _start(ctx, plan, "お祝い" if plan == "お祝い" else "セール", "おめでとう", client=client)
    w.apps.choose(app.id, 0)
    w.apps.choose_date(app.id, d)
    w.apps.checkout(app.id, email=email, agreements=AGREE_ALL, success_url="/ok", cancel_url="/ng")
    return w.apps.get(app.id)


@given(r'ほかの人が "(?P<plan>[^"]+)" を "(?P<d>[^"]+)" で申し込み、受け付けられている')
def _(ctx, plan, d):
    app = _pay_flow(ctx, plan, d, "other@example.com", "other-" + new_id_short())
    ctx.w.payments.authorize(app.checkout_id)
    assert ctx.w.apps.confirm_payment(app.id).status == "承認待ち"


@given(r'"(?P<plan>[^"]+)" を種類 "(?P<kind>[^"]+)" と文 "(?P<message>[^"]+)" で申し込み、案1と "(?P<d>[^"]+)" を選んでいる')
def _(ctx, plan, kind, message, d):
    ctx.app = _start(ctx, plan, kind, message)
    ctx.w.apps.choose(ctx.app.id, 0)
    ctx.w.apps.choose_date(ctx.app.id, d)


@when(r'メールアドレス "(?P<email>[^"]*)" で ?(?:"(?P<skip>[^"]+)" 以外|すべて)に同意して支払いへ進む')
def _(ctx, email, skip):
    agreements = dict(AGREE_ALL)
    if skip:
        agreements.pop(AGREE_LABELS[skip])
    ctx.checkout_url = _capture(ctx, lambda: ctx.w.apps.checkout(
        ctx.app.id, email=email, agreements=agreements, success_url="/ok", cancel_url="/ng"))


@then(r'支払い画面が開く')
def _(ctx):
    assert ctx.error is None, ctx.error
    assert ctx.checkout_url.startswith("/pay/fake/"), ctx.checkout_url


@given(r'"(?P<plan>[^"]+)" を種類 "(?P<kind>[^"]+)" と文 "(?P<message>[^"]+)" で申し込み、"(?P<email>[^"]+)" で支払いへ進んでいる')
def _(ctx, plan, kind, message, email):
    ctx.app = _start(ctx, plan, kind, message)
    ctx.w.apps.choose(ctx.app.id, 0)
    ctx.w.apps.choose_date(ctx.app.id, "2026-12-10")
    ctx.w.apps.checkout(ctx.app.id, email=email, agreements=AGREE_ALL, success_url="/ok",
                        cancel_url="/ng")


@when(r'カードで支払う')
def _(ctx):
    app = ctx.w.apps.get(ctx.app.id)
    ctx.w.payments.authorize(app.checkout_id)
    ctx.app = ctx.w.apps.confirm_payment(app.id)


@when(r'支払いの知らせがもう一度届く')
def _(ctx):
    ctx.app = ctx.w.apps.confirm_payment(ctx.app.id)


@then(r'申込は "(?P<status>[^"]+)" である')
def _(ctx, status):
    got = ctx.w.apps.get(ctx.app.id).status
    assert got == status, got


def _mails(ctx, email, subject):
    return [m for m in ctx.w.mailer.sent if email in m[0] and subject in m[1]]


@then(r'"(?P<email>[^"]+)" に "(?P<subject>[^"]+)" のメールが (?P<n>\d+) 通届(?:く|き "(?P<text>[^"]+)" が書かれている)')
def _(ctx, email, subject, n, text):
    mails = _mails(ctx, email, subject)
    assert len(mails) == int(n), f"{len(mails)} 通: {[m[1] for m in ctx.w.mailer.sent]}"
    if text:
        assert all(text in body for _, _, body in mails)


def _payment_state(ctx):
    return ctx.w.payments.state_of(ctx.app.id)


@then(r'支払いはまだ確定していない')
def _(ctx):
    assert _payment_state(ctx) == "authorized", _payment_state(ctx)


@then(r'支払いが確定している')
def _(ctx):
    assert _payment_state(ctx) == "captured", _payment_state(ctx)


@then(r'支払いは取り消されている')
def _(ctx):
    assert _payment_state(ctx) == "canceled", _payment_state(ctx)


def _waiting_app(ctx, email, plan, d):
    ctx.app = _pay_flow(ctx, plan, d, email, "me")
    ctx.w.payments.authorize(ctx.app.checkout_id)
    ctx.app = ctx.w.apps.confirm_payment(ctx.app.id)
    assert ctx.app.status == "承認待ち"


@given(r'"(?P<email>[^"]+)" の "(?P<plan>[^"]+)" の申込が "(?P<d>[^"]+)" で承認待ちになっている')
def _(ctx, email, plan, d):
    _waiting_app(ctx, email, plan, d)


@given(r'"(?P<email>[^"]+)" の "(?P<plan>[^"]+)" の申込が "(?P<d>[^"]+)" で承認されている')
def _(ctx, email, plan, d):
    _waiting_app(ctx, email, plan, d)
    ctx.app = ctx.w.apps.approve(ctx.admin, ctx.app.id)


@when(r'ZIGEN が申込を承認する')
def _(ctx):
    _capture(ctx, lambda: ctx.w.apps.approve(ctx.admin, ctx.app.id))


@when(r'ZIGEN が "(?P<reason>[^"]*)" を理由に申込を差し戻す')
def _(ctx, reason):
    _capture(ctx, lambda: ctx.w.apps.reject(ctx.admin, ctx.app.id, reason))


@then(r'パネル "(?P<name>[^"]+)" のドット数の表示物ができている')
def _(ctx, name):
    app = ctx.w.apps.get(ctx.app.id)
    display = ctx.w.displays.get(app.display_id)
    panel = _panel(ctx.w, name)
    assert [(r.width, r.height) for r in display.renditions] == [(panel.width, panel.height)]
    assert display.category == "個人・非営利"


@step(r'日本時間 "(?P<at>[^"]+)" に毎日の処理が動く')
def _(ctx, at):
    ctx.w.clock._now = _jst(at)
    ctx.w.apps.run_daily()


@step(r'同じ端末から "(?P<plan>[^"]+)" を (?P<n>\d+) 回申し込み始める')
def _(ctx, plan, n):
    ctx.started = [_capture(ctx, lambda: _start(ctx, plan, "お祝い", "おめでとう", client="same"))
                   for _ in range(int(n))]


@then(r'(?P<n>\d+) 件とも受け付けられる')
def _(ctx, n):
    assert len([a for a in ctx.started if a is not None]) == int(n)


@step(r'同じ端末からもう1回申し込み始める')
def _(ctx):
    ctx.app = _capture(ctx, lambda: _start(ctx, "お祝い", "お祝い", "おめでとう", client="same"))


@then(r'申込が続いたと断られる')
def _(ctx):
    assert isinstance(ctx.error, LimitReached), ctx.error


@then(r'受け付けられる')
def _(ctx):
    assert ctx.error is None and ctx.app is not None, ctx.error


@then(r'申込のメールアドレスはまだ残っている')
def _(ctx):
    assert ctx.w.apps.get(ctx.app.id).email == "hanako@example.com"


@then(r'申込のメールアドレスは消えている')
def _(ctx):
    app = ctx.w.apps.get(ctx.app.id)
    assert app.email == "" and app.email_erased


@then(r'申込の記録は残っている')
def _(ctx):
    app = ctx.w.apps.get(ctx.app.id)
    assert app.status == "終了" and app.amount == 1000 and app.start_date == "2026-12-10"


# ---- AI の確認（FR-601）と個人・非営利（Q-17） ---------------------------------------
@given(r'パネル "(?P<name>[^"]+)" の設置先は "(?P<names>[^"]+)" を競合として扱っている')
def _(ctx, name, names):
    panel = _panel(ctx.w, name)
    ctx.w.panels.set_competitors(ctx.w.qr_admin, panel.site_id, names)


@given(r'AI の確認が (?P<n>\d+) 回失敗する')
def _(ctx, n):
    left = {"n": int(n)}
    real = FakeChecker()

    def flaky(**kw):
        if left["n"] > 0:
            left["n"] -= 1
            raise RuntimeError("AI が落ちた")
        return real.check(**kw)
    ctx.w.checker.behavior = flaky


@then(r'AI の確認で "(?P<category>[^"]+)" が挙がっている')
def _(ctx, category):
    app = ctx.w.apps.get(ctx.app.id)
    assert app.check_state == "済み", app.check_state
    assert category in [f.category for f in app.check_findings], app.check_findings


@then(r'AI の確認では何も挙がっていない')
def _(ctx):
    app = ctx.w.apps.get(ctx.app.id)
    assert (app.check_state, app.check_findings) == ("済み", []), (app.check_state, app.check_findings)


@then(r'AI の確認は "(?P<state>[^"]+)" である')
def _(ctx, state):
    assert ctx.w.apps.get(ctx.app.id).check_state == state


@then(r'表示物の区分は "(?P<category>[^"]+)" である')
def _(ctx, category):
    app = ctx.w.apps.get(ctx.app.id)
    assert ctx.w.displays.get(app.display_id).category == category

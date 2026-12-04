"""管理画面（段階1：ZIGEN のみ）と定期処理の窓口。Cloud Run で動かす。"""
from __future__ import annotations

import functools
import hmac
import logging
import mimetypes
import os
import secrets
from typing import Optional

from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

from ..config import Services, build_services
from ..domain import text_rules
from ..domain.errors import DomainError, Forbidden, LimitReached, NotFound, ValidationError
from ..domain.models import CATEGORIES, KINDS, ROLE_ZIGEN, User
from ..domain.panels import STATUS_SILENT

log = logging.getLogger(__name__)

SESSION_COOKIE = "mm_session"
PREVIEW_SCALE_MAX = 4096


def create_app(services: Optional[Services] = None) -> Flask:
    services = services or build_services()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=services.secret_key,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=services.production,
        MAX_CONTENT_LENGTH=60 * 1024 * 1024,
    )
    app.extensions["mm"] = services
    s = services

    # 手元で動かすときは、最初の管理者を環境変数で作れる
    dev_admin = os.environ.get("MMCLOUD_DEV_ADMIN", "").strip()
    if dev_admin and not s.production:
        if s.users.find_by_email(dev_admin) is None:
            s.users.create("system", email=dev_admin, display_name="開発用管理者", role=ROLE_ZIGEN)
        password = os.environ.get("MMCLOUD_DEV_ADMIN_PASSWORD", "")
        if password and getattr(s.auth, "using_emulator", lambda: False)():
            s.auth.ensure_dev_user(dev_admin, password)

    # ---- ログイン状態 --------------------------------------------------------
    def current_user() -> Optional[User]:
        if "user" in g:
            return g.user
        if s.auth.kind == "dev":
            email = s.auth.verify_session(session.get("auth", ""))
        else:
            email = s.auth.verify_session(request.cookies.get(SESSION_COOKIE, ""))
        user = s.users.find_by_email(email) if email else None
        g.user = user if user is not None and user.active else None
        return g.user

    def login_required(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("login", next=request.path))
            if user.role != ROLE_ZIGEN:  # 段階1は ZIGEN だけ
                abort(403)
            return view(*args, **kwargs)
        return wrapped

    def csrf_token() -> str:
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    @app.before_request
    def check_csrf():
        if request.method != "POST" or request.path.startswith(("/tasks/", "/webhooks/")):
            return
        sent = request.form.get("csrf") or request.headers.get("X-CSRF-Token", "")
        if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
            abort(400, "画面を開き直してから、もう一度送ってください")

    @app.context_processor
    def inject():
        me = current_user()
        return {"me": me, "csrf_token": csrf_token, "kinds": KINDS,
                "waiting_applications": s.apps.waiting_count() if me else 0,
                "categories": CATEGORIES, "auth_kind": s.auth.kind,
                "line1_max": text_rules.LINE1_MAX, "line2_max": text_rules.LINE2_MAX}

    @app.errorhandler(Forbidden)
    def _forbidden(e):
        return render_template("error.html", message=str(e)), 403

    @app.errorhandler(NotFound)
    def _not_found(e):
        return render_template("error.html", message=str(e)), 404

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    # ---- ログイン ------------------------------------------------------------
    @app.get("/login")
    def login():
        if s.auth.kind == "dev":
            users = [u for u in s.user_repo.list() if u.active]
            return render_template("login_dev.html", users=users)
        return render_template("login_firebase.html", firebase=s.firebase_web)

    @app.post("/login")
    def login_dev():
        if s.auth.kind != "dev":
            abort(404)
        cookie, _ = s.auth.create_session(request.form.get("email", ""))
        session["auth"] = cookie
        return redirect(_safe_next(request.form.get("next")))

    @app.post("/session")
    def login_firebase():
        if s.auth.kind != "firebase":
            abort(404)
        from ..adapters.auth import AuthError
        try:
            cookie, email = s.auth.create_session(request.get_json(force=True).get("idToken", ""))
        except AuthError as e:
            return jsonify(error=str(e)), 401
        user = s.users.find_by_email(email)
        if user is None or not user.active:
            return jsonify(error="このアカウントは登録されていません。ZIGEN の管理者に連絡してください"), 403
        resp = jsonify(ok=True)
        resp.set_cookie(SESSION_COOKIE, cookie, max_age=int(s.auth.expires.total_seconds()),
                        httponly=True, secure=s.production, samesite="Lax")
        return resp

    @app.post("/logout")
    def logout():
        session.clear()
        resp = redirect(url_for("login"))
        resp.delete_cookie(SESSION_COOKIE)
        return resp

    @app.get("/")
    @login_required
    def index():
        return redirect(url_for("panels"))

    @app.get("/healthz")
    def healthz():
        return "ok"

    # ---- パネル（F1） --------------------------------------------------------
    @app.get("/panels")
    @login_required
    def panels():
        rows = s.panels.list_status(current_user())
        silent = sum(1 for r in rows if r.status == STATUS_SILENT)
        displays = {d.id: d.title for d in s.display_repo.list()}
        return render_template("panels.html", rows=rows, silent=silent, displays=displays)

    def _panel_form(panel=None, errors=None, values=None):
        sites = sorted(s.site_repo.list(), key=lambda x: x.name)
        return render_template("panel_form.html", panel=panel, sites=sites, errors=errors or {},
                               values=values or (panel.to_dict() if panel else {}))

    @app.route("/panels/new", methods=["GET", "POST"])
    @login_required
    def panel_new():
        if request.method == "GET":
            return _panel_form(values={"lit_from": "07:00", "lit_until": "22:00"})
        try:
            panel = s.panels.register(current_user(), request.form.to_dict())
        except ValidationError as e:
            return _panel_form(errors=e.errors, values=request.form.to_dict()), 400
        flash(f"パネル「{panel.name}」を登録しました")
        return redirect(url_for("panels"))

    @app.route("/panels/<panel_id>/edit", methods=["GET", "POST"])
    @login_required
    def panel_edit(panel_id):
        panel = s.panels.get(panel_id)
        if request.method == "GET":
            return _panel_form(panel)
        try:
            s.panels.update(current_user(), panel_id, request.form.to_dict())
        except ValidationError as e:
            return _panel_form(panel, e.errors, request.form.to_dict()), 400
        flash("パネルを更新しました")
        return redirect(url_for("panels"))

    @app.route("/sites", methods=["GET", "POST"])
    @login_required
    def sites():
        errors, values = {}, {}
        if request.method == "POST":
            try:
                site = s.panels.create_site(current_user(), **{
                    k: request.form.get(k, "") for k in ("name", "contact_person", "contact", "competitors")})
                flash(f"設置先「{site.name}」を登録しました")
                return redirect(url_for("sites"))
            except ValidationError as e:
                errors, values = e.errors, request.form.to_dict()
        return render_template("sites.html", sites=sorted(s.site_repo.list(), key=lambda x: x.name),
                               errors=errors, values=values), (400 if errors else 200)

    @app.route("/sites/<site_id>", methods=["GET", "POST"])
    @login_required
    def site_edit(site_id):
        site = s.site_repo.get(site_id)
        if site is None:
            abort(404)
        if request.method == "POST":
            s.panels.set_competitors(current_user(), site_id, request.form.get("competitors", ""))
            flash(f"設置先「{site.name}」の競合を保存しました")
            return redirect(url_for("sites"))
        return render_template("site_edit.html", site=site)

    # ---- AI の表示づくり（F2） ------------------------------------------------
    def _preview_sizes():
        sizes = []
        for p in s.panels.panels.list():
            if (p.width, p.height) not in sizes:
                sizes.append((p.width, p.height))
        return sizes or [(135, 70), (75, 75)]

    @app.route("/designs/new", methods=["GET", "POST"])
    @login_required
    def design_new():
        if request.method == "GET":
            return render_template("design_new.html", errors={}, values={})
        try:
            draft = s.design.start(current_user(), request.form.to_dict())
        except ValidationError as e:
            return render_template("design_new.html", errors=e.errors,
                                   values=request.form.to_dict()), 400
        return redirect(url_for("design_show", draft_id=draft.id))

    @app.get("/designs/<draft_id>")
    @login_required
    def design_show(draft_id):
        draft = s.design.get_draft(draft_id)
        return render_template("design_show.html", draft=draft, sizes=_preview_sizes(),
                               remaining=s.design.remaining_regenerations(draft),
                               templates=s.catalog)

    @app.post("/designs/<draft_id>/regenerate")
    @login_required
    def design_regenerate(draft_id):
        try:
            s.design.regenerate(current_user(), draft_id)
        except LimitReached as e:
            flash(str(e), "error")
        return redirect(url_for("design_show", draft_id=draft_id))

    def _edits_from(source) -> dict:
        return {k: source[k] for k in ("line1", "line2", "band", "template", "fg", "bg")
                if k in source}

    @app.get("/designs/<draft_id>/preview/<int:index>.png")
    @login_required
    def design_preview(draft_id, index):
        draft = s.design.get_draft(draft_id)
        try:
            proposal = s.design.edit(draft, index, _edits_from(request.args))
            w, h = int(request.args.get("w", 135)), int(request.args.get("h", 70))
            if not (8 <= w <= 1024 and 8 <= h <= 1024):
                raise ValueError
        except (ValidationError, ValueError):
            abort(400)
        return Response(s.design.preview(proposal, w, h), mimetype="image/png",
                        headers={"Cache-Control": "private, max-age=60"})

    @app.route("/designs/<draft_id>/edit/<int:index>", methods=["GET", "POST"])
    @login_required
    def design_edit(draft_id, index):
        draft = s.design.get_draft(draft_id)
        if not 0 <= index < len(draft.proposals):
            abort(404)
        panels_ = sorted(s.panels.panels.list(), key=lambda p: p.name)
        values = draft.proposals[index].to_dict()
        errors = {}
        if request.method == "POST":
            values.update(_edits_from(request.form))
            try:
                display = s.design.export(current_user(), draft_id, index,
                                          _edits_from(request.form),
                                          request.form.getlist("panel_ids"),
                                          request.form.get("seconds", 10))
                flash("書き出しました。動画と静止画をダウンロードして、既存製品の画面から登録してください")
                return redirect(url_for("display_show", display_id=display.id))
            except ValidationError as e:
                errors = e.errors
        return render_template("design_edit.html", draft=draft, index=index, values=values,
                               errors=errors, panels=panels_, sizes=_preview_sizes(),
                               templates=s.catalog,
                               selected=request.form.getlist("panel_ids")), (400 if errors else 200)

    # ---- 表示物 --------------------------------------------------------------
    @app.get("/displays")
    @login_required
    def displays():
        items = sorted(s.display_repo.list(), key=lambda d: d.created_at, reverse=True)
        return render_template("displays.html", items=items)

    @app.get("/displays/<display_id>")
    @login_required
    def display_show(display_id):
        return render_template("display_show.html", d=s.design.get_display(display_id))

    @app.route("/displays/upload", methods=["GET", "POST"])
    @login_required
    def display_upload():
        panels_ = sorted(s.panels.panels.list(), key=lambda p: p.name)
        errors, values = {}, {"seconds": 10}
        if request.method == "POST":
            f = request.files.get("file")
            values = request.form.to_dict()
            try:
                d = s.design.upload(current_user(), data=f.read() if f else b"",
                                    filename=f.filename if f else "",
                                    title=request.form.get("title", ""),
                                    panel_ids=request.form.getlist("panel_ids"),
                                    seconds=request.form.get("seconds", 10),
                                    industry=request.form.get("industry", ""))
                flash("変換しました")
                return redirect(url_for("display_show", display_id=d.id))
            except ValidationError as e:
                errors = e.errors
            except RuntimeError:
                log.exception("持ち込み素材の変換に失敗")
                errors = {"file": "変換できませんでした。ファイルが壊れていないか確認してください"}
        return render_template("upload.html", panels=panels_, errors=errors, values=values,
                               selected=request.form.getlist("panel_ids")), (400 if errors else 200)

    @app.get("/files/<path:path>")
    @login_required
    def files(path):
        if not path.startswith("displays/") or ".." in path:
            abort(404)
        try:
            data = s.blobs.get(path)
        except (KeyError, FileNotFoundError):
            abort(404)
        except Exception:  # noqa: BLE001  Cloud Storage の NotFound など
            log.exception("ファイルを取り出せません: %s", path)
            abort(404)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        headers = {"Cache-Control": "private, max-age=300"}
        if request.args.get("download"):
            headers["Content-Disposition"] = f'attachment; filename="{os.path.basename(path)}"'
        return Response(data, mimetype=mime, headers=headers)

    # ---- 利用者・操作記録（F10） ----------------------------------------------
    @app.route("/users", methods=["GET", "POST"])
    @login_required
    def users():
        errors, values = {}, {}
        if request.method == "POST":
            try:
                u = s.users.create(current_user().id, email=request.form.get("email", ""),
                                   display_name=request.form.get("display_name", ""),
                                   role=ROLE_ZIGEN, actor=current_user())
                flash(f"{u.email} を登録しました")
                return redirect(url_for("users"))
            except ValidationError as e:
                errors, values = e.errors, request.form.to_dict()
        items = sorted(s.user_repo.list(), key=lambda u: u.email)
        return render_template("users.html", items=items, errors=errors, values=values,
                               firebase=s.auth.kind == "firebase"), (400 if errors else 200)

    @app.post("/users/<user_id>/active")
    @login_required
    def user_active(user_id):
        try:
            s.users.set_active(current_user(), user_id, request.form.get("active") == "1")
        except ValidationError as e:
            flash(str(e), "error")
        return redirect(url_for("users"))

    @app.get("/audit")
    @login_required
    def audit():
        users_ = {u.id: u.email for u in s.user_repo.list()}
        return render_template("audit.html", entries=s.audit_log.list(300), users=users_)

    # ---- 定期処理（Cloud Scheduler から） --------------------------------------
    @app.post("/tasks/check-silent")
    def task_check_silent():
        token = request.headers.get("X-Task-Token", "")
        if not s.task_token or not hmac.compare_digest(token, s.task_token):
            abort(403)
        newly = s.panels.check_silent()
        return jsonify(newly_silent=[p.id for p in newly])

    from .apply import register as register_apply
    register_apply(app, s, login_required, current_user)

    @app.errorhandler(DomainError)
    def _domain_error(e):
        return render_template("error.html", message=str(e)), 400

    return app


def _safe_next(target: Optional[str]) -> str:
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return "/"

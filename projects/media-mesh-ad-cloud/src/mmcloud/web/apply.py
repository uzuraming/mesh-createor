"""QR 申込（F4・F5・F6 の一部）の画面と窓口。

- 申込の画面（/q/…, /apply/…）はログインなし。スマホで使う
- 申込の画面は、始めたブラウザでだけ開ける（セッションに申込番号を覚える）。番号だけ知っていても開けない
- 承認の画面（/applications/…）と QR の発行（/panels/<id>/qr）は ZIGEN だけ
"""
from __future__ import annotations

import hashlib
import hmac
import io
import logging
from datetime import date

from flask import Response, abort, flash, redirect, render_template, request, session, url_for

from ..domain.applications import AGREEMENTS, REJECT_REASONS
from ..domain.errors import LimitReached, NotFound, ValidationError
from ..domain.models import (APP_DRAFT, APP_PAYING, APP_WAITING, NOTICE_KINDS, PERSONAL_KINDS, PLAN_PERSONAL,
                             PLAN_NOTICE, PLANS)

log = logging.getLogger(__name__)

SESSION_APPS = "apply_ids"
STEPS = ("内容", "案", "日付", "確認と支払い")


def register(app, s, login_required, current_user):
    apps = s.apps
    app.add_template_filter(lambda d: date.fromisoformat(d).weekday(), "weekday")

    # ---- 共通 --------------------------------------------------------------
    def client_key() -> str:
        """連続投稿の制限に使う端末の鍵。IP アドレスは残さず、鍵つきのハッシュだけを使う。"""
        ip = request.remote_addr or ""
        if s.trust_proxy and request.headers.get("X-Forwarded-For"):
            ip = request.headers["X-Forwarded-For"].split(",")[-1].strip()
        return hmac.new(s.secret_key.encode(), ip.encode(), hashlib.sha256).hexdigest()[:24]

    def remember(app_id: str) -> None:
        ids = [i for i in session.get(SESSION_APPS, []) if i != app_id]
        session[SESSION_APPS] = (ids + [app_id])[-10:]

    def mine(app_id: str):
        if app_id not in session.get(SESSION_APPS, []):
            abort(404)
        return apps.get(app_id)

    def public_url(endpoint: str, **values) -> str:
        if s.public_url:
            return s.public_url + url_for(endpoint, **values)
        return url_for(endpoint, _external=True, **values)

    def page(template: str, a=None, step: int = 99, status: int = 200, **kw):
        panel = apps.panels.get(a.panel_id) if a else kw.pop("panel", None)
        return render_template(template, a=a, panel=panel, step=step, steps=STEPS,
                               legal=s.legal, settings=apps.settings, plans=PLANS,
                               **kw), status

    def closed():
        return page("apply/closed.html", status=503)

    # ---- QR から（FR-401） -----------------------------------------------------
    @app.get("/q/<token>")
    def qr_open(token):
        try:
            apps.record_scan(token)
        except NotFound as e:
            return page("apply/closed.html", message=str(e), status=404)
        return redirect(url_for("apply_start", token=token))

    @app.route("/apply/p/<token>", methods=["GET", "POST"])
    def apply_start(token):
        try:
            panel = apps.panel_for_token(token)
        except NotFound as e:
            return page("apply/closed.html", message=str(e), status=404)
        if not s.qr_open:
            return closed()
        errors, values = {}, {"plan": request.args.get("plan", PLAN_NOTICE)}
        if request.method == "POST":
            values = request.form.to_dict()
            data = dict(values)
            if data.get("plan") == PLAN_PERSONAL:
                data["kind"] = data.get("personal_kind", "")
            try:
                a = apps.start(token, data, client_key())
                remember(a.id)
                return redirect(url_for("apply_design", app_id=a.id))
            except ValidationError as e:
                errors = e.errors
                if values.get("plan") == PLAN_PERSONAL and "kind" in errors:
                    errors["personal_kind"] = errors.pop("kind")
            except LimitReached as e:
                errors = {"limit": str(e)}
        return page("apply/start.html", panel=panel, step=0, errors=errors, values=values,
                    notice_kinds=NOTICE_KINDS, personal_kinds=PERSONAL_KINDS, PLAN_NOTICE=PLAN_NOTICE,
                    PLAN_PERSONAL=PLAN_PERSONAL, status=400 if errors else 200)

    def editable_or_status(a):
        if a.status not in (APP_DRAFT, APP_PAYING):
            return redirect(url_for("apply_status", app_id=a.id))
        return None

    @app.route("/apply/<app_id>/design", methods=["GET", "POST"])
    def apply_design(app_id):
        a = mine(app_id)
        if (r := editable_or_status(a)) is not None:
            return r
        errors = {}
        if request.method == "POST":
            try:
                apps.choose(a.id, request.form.get("chosen"))
                return redirect(url_for("apply_date", app_id=a.id))
            except ValidationError as e:
                errors = e.errors
        return page("apply/design.html", a, step=1, errors=errors,
                    remaining=apps.remaining_regenerations(a), status=400 if errors else 200)

    @app.post("/apply/<app_id>/regenerate")
    def apply_regenerate(app_id):
        a = mine(app_id)
        try:
            apps.regenerate(a.id)
        except (LimitReached, ValidationError) as e:
            flash(str(e) if isinstance(e, LimitReached) else "作り直せません", "error")
        return redirect(url_for("apply_design", app_id=a.id))

    @app.get("/apply/<app_id>/preview/<int:index>.png")
    def apply_preview(app_id, index):
        a = mine(app_id)
        if not 0 <= index < len(a.proposals):
            abort(404)
        panel = apps.panels.get(a.panel_id)
        return Response(s.design.preview(a.proposals[index], panel.width, panel.height),
                        mimetype="image/png", headers={"Cache-Control": "private, max-age=300"})

    @app.route("/apply/<app_id>/date", methods=["GET", "POST"])
    def apply_date(app_id):
        a = mine(app_id)
        if (r := editable_or_status(a)) is not None:
            return r
        if a.proposal is None:
            return redirect(url_for("apply_design", app_id=a.id))
        errors = {}
        if request.method == "POST":
            try:
                apps.choose_date(a.id, request.form.get("start_date", ""))
                return redirect(url_for("apply_confirm", app_id=a.id))
            except ValidationError as e:
                errors = e.errors
        return page("apply/date.html", a, step=2, errors=errors, options=apps.day_options(a),
                    status=400 if errors else 200)

    @app.route("/apply/<app_id>/confirm", methods=["GET", "POST"])
    def apply_confirm(app_id):
        a = mine(app_id)
        if (r := editable_or_status(a)) is not None:
            return r
        if a.proposal is None or not a.start_date:
            return redirect(url_for("apply_date", app_id=a.id))
        errors, values = {}, {"email": a.email}
        if request.method == "POST":
            values = request.form.to_dict()
            try:
                url = apps.checkout(
                    a.id, email=values.get("email", ""),
                    agreements={k: values.get(k) for k in AGREEMENTS},
                    success_url=public_url("apply_paid", app_id=a.id),
                    cancel_url=public_url("apply_confirm", app_id=a.id))
                return redirect(url, code=303)
            except ValidationError as e:
                errors = e.errors
            except Exception:  # noqa: BLE001  支払いサービス側の失敗
                log.exception("支払い画面を作れませんでした: %s", a.id)
                errors = {"payment": "支払いの画面を開けませんでした。少したってからもう一度お試しください。"}
        return page("apply/confirm.html", a, step=3, errors=errors, values=values,
                    agreements=AGREEMENTS, end_date=apps.end_date(a),
                    status=400 if errors else 200)

    @app.get("/apply/<app_id>/paid")
    def apply_paid(app_id):
        a = mine(app_id)
        try:
            apps.confirm_payment(a.id)
        except Exception:  # noqa: BLE001  通知（webhook）でも確かめるので、ここでは画面を出す
            log.exception("支払いを確かめられませんでした: %s", a.id)
        return redirect(url_for("apply_status", app_id=a.id))

    @app.get("/apply/<app_id>")
    def apply_status(app_id):
        a = mine(app_id)
        return page("apply/status.html", a, step=4, end_date=apps.end_date(a))

    @app.get("/legal/<section>")
    def legal(section):
        if section not in ("rules", "law", "refund"):
            abort(404)
        return page("apply/legal.html", section=section)

    # ---- テスト用の支払い画面（MMCLOUD_PAYMENT=fake のときだけ） -------------------
    def fake():
        from ..adapters.payments import FakePayments
        if not isinstance(s.payments, FakePayments):
            abort(404)
        return s.payments

    @app.route("/pay/fake/<checkout_id>", methods=["GET", "POST"])
    def fake_pay(checkout_id):
        co = fake().get(checkout_id)
        if co is None:
            abort(404)
        if request.method == "POST":
            fake().authorize(checkout_id)
            return redirect(co.success_url)
        return page("apply/fake_pay.html", co=co)

    # ---- Stripe からの通知 ----------------------------------------------------
    @app.post("/webhooks/stripe")
    def stripe_webhook():
        parse = getattr(s.payments, "parse_webhook", None)
        if parse is None:
            abort(404)
        event = parse(request.get_data(), request.headers.get("Stripe-Signature", ""))
        if event is None:
            abort(400)
        if event.get("type") in ("checkout.session.completed",):
            obj = event.get("data", {}).get("object", {})
            app_id = (obj.get("metadata") or {}).get("application_id") or obj.get("client_reference_id")
            if app_id:
                try:
                    apps.confirm_payment(app_id)
                except NotFound:
                    log.warning("通知の申込が見つかりません: %s", app_id)
        return {"ok": True}

    # ---- 承認（ZIGEN） ---------------------------------------------------------
    @app.get("/applications")
    @login_required
    def applications():
        items = apps.list_for_admin(current_user())
        panels = {p.id: p for p in apps.panels.list()}
        return render_template("applications.html", items=items, panels=panels,
                               end_date=apps.end_date, age=apps.authorization_age_days)

    @app.get("/applications/<app_id>")
    @login_required
    def application_show(app_id):
        a = apps.get(app_id)
        panel = apps.panels.get(a.panel_id)
        display = s.display_repo.get(a.display_id) if a.display_id else None
        return render_template("application_show.html", a=a, panel=panel, display=display,
                               end_date=apps.end_date(a), reasons=REJECT_REASONS,
                               age=apps.authorization_age_days(a), waiting=a.status == APP_WAITING)

    @app.get("/applications/<app_id>/preview.png")
    @login_required
    def application_preview(app_id):
        a = apps.get(app_id)
        panel = apps.panels.get(a.panel_id)
        if a.proposal is None:
            abort(404)
        return Response(s.design.preview(a.proposal, panel.width, panel.height),
                        mimetype="image/png", headers={"Cache-Control": "private, max-age=300"})

    @app.post("/applications/<app_id>/approve")
    @login_required
    def application_approve(app_id):
        try:
            apps.approve(current_user(), app_id)
            flash("承認しました。支払いを確定し、表示物を作りました")
        except ValidationError as e:
            flash(" ".join(e.errors.values()), "error")
        except Exception:  # noqa: BLE001  支払いの確定の失敗など
            log.exception("承認できませんでした: %s", app_id)
            flash("承認できませんでした。支払いの状態を確かめてから、もう一度お試しください", "error")
        return redirect(url_for("application_show", app_id=app_id))

    @app.post("/applications/<app_id>/reject")
    @login_required
    def application_reject(app_id):
        try:
            apps.reject(current_user(), app_id, request.form.get("reason", ""))
            flash("差し戻しました。請求はせず、理由をメールで伝えました")
        except ValidationError as e:
            flash(" ".join(e.errors.values()), "error")
        except Exception:  # noqa: BLE001
            log.exception("差し戻せませんでした: %s", app_id)
            flash("差し戻せませんでした。もう一度お試しください", "error")
        return redirect(url_for("application_show", app_id=app_id))

    # ---- QR の発行（ZIGEN） ----------------------------------------------------
    @app.get("/panels/<panel_id>/qr")
    @login_required
    def panel_qr(panel_id):
        panel = s.panels.get(panel_id)
        from datetime import timedelta
        week = apps.today() - timedelta(days=6)
        return render_template("panel_qr.html", panel=panel,
                               url=public_url("qr_open", token=panel.qr_token) if panel.qr_token else "",
                               total=apps.scan_count(panel.id), week=apps.scan_count(panel.id, week))

    @app.post("/panels/<panel_id>/qr")
    @login_required
    def panel_qr_issue(panel_id):
        apps.issue_qr(current_user(), panel_id)
        flash("QR を発行しました。前の QR は使えなくなりました" if request.form.get("reissue")
              else "QR を発行しました")
        return redirect(url_for("panel_qr", panel_id=panel_id))

    @app.get("/panels/<panel_id>/qr.<fmt>")
    @login_required
    def panel_qr_image(panel_id, fmt):
        import segno
        panel = s.panels.get(panel_id)
        if not panel.qr_token or fmt not in ("svg", "png"):
            abort(404)
        qr = segno.make(public_url("qr_open", token=panel.qr_token), error="m")
        buf = io.BytesIO()
        if fmt == "svg":
            qr.save(buf, kind="svg", scale=8, border=4, xmldecl=False)
            mime = "image/svg+xml"
        else:
            qr.save(buf, kind="png", scale=16, border=4)
            mime = "image/png"
        headers = {"Cache-Control": "private, no-store"}
        if request.args.get("download"):
            headers["Content-Disposition"] = f'attachment; filename="qr-{panel.id[:8]}.{fmt}"'
        return Response(buf.getvalue(), mimetype=mime, headers=headers)

    # ---- 毎日の処理（Cloud Scheduler から） ----------------------------------------
    @app.post("/tasks/daily")
    def task_daily():
        token = request.headers.get("X-Task-Token", "")
        if not s.task_token or not hmac.compare_digest(token, s.task_token):
            abort(403)
        return apps.run_daily()

"""管理画面のログイン。

- FirebaseAuth: 画面で Firebase Authentication にログインして得た ID トークンを、
  サーバーでセッション Cookie に替える（firebase_admin）。
- DevAuth: 手元で動かすとき用。登録済みのメールアドレスを選ぶだけでログインできる。
  本番では使えないよう、config で MMCLOUD_ENV=production のときは選べなくしている。

どちらも「ログインした人のメールアドレス」を返す。画面に入れるかどうかは、
そのメールアドレスが ZIGEN の利用者として登録済みかで決める（未登録なら入れない）。
"""
from __future__ import annotations

import datetime
import os
from typing import Optional


class AuthError(Exception):
    pass


class FirebaseAuth:
    kind = "firebase"

    def __init__(self, project_id: str = "", session_days: int = 5):
        import firebase_admin
        from firebase_admin import auth

        if not firebase_admin._apps:
            options = {"projectId": project_id} if project_id else None
            firebase_admin.initialize_app(options=options)
        self._auth = auth
        self.expires = datetime.timedelta(days=session_days)

    @staticmethod
    def using_emulator() -> bool:
        return bool(os.environ.get("FIREBASE_AUTH_EMULATOR_HOST"))

    def ensure_dev_user(self, email: str, password: str) -> None:
        """エミュレータのときだけ、開発用のログインアカウントを用意する。"""
        if not self.using_emulator():
            raise RuntimeError("開発用アカウントはエミュレータでだけ作れます")
        try:
            self._auth.get_user_by_email(email)
        except self._auth.UserNotFoundError:
            self._auth.create_user(email=email, password=password, email_verified=True)

    def create_session(self, id_token: str) -> tuple[str, str]:
        """(セッション Cookie, メールアドレス) を返す。直近5分以内のログインだけ受け付ける。"""
        try:
            decoded = self._auth.verify_id_token(id_token, check_revoked=True)
        except Exception as e:  # noqa: BLE001
            raise AuthError("ログインを確認できませんでした") from e
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if now - decoded["auth_time"] > 5 * 60:
            raise AuthError("もう一度ログインしてください")
        if not decoded.get("email"):
            raise AuthError("メールアドレスのあるアカウントでログインしてください")
        cookie = self._auth.create_session_cookie(id_token, expires_in=self.expires)
        return cookie, decoded["email"].lower()

    def verify_session(self, cookie: str) -> Optional[str]:
        """有効ならメールアドレスを返す。"""
        if not cookie:
            return None
        try:
            claims = self._auth.verify_session_cookie(cookie, check_revoked=True)
        except Exception:  # noqa: BLE001
            return None
        return (claims.get("email") or "").lower() or None


class DevAuth:
    """セッションの中身はメールアドレスそのもの。Flask の署名つきセッションに入れて使う。"""

    kind = "dev"

    def create_session(self, email: str) -> tuple[str, str]:
        email = (email or "").strip().lower()
        return email, email

    def verify_session(self, cookie: str) -> Optional[str]:
        return cookie or None

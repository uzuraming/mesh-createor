"""利用者と権限、操作記録（F10）。

段階1では ZIGEN（運営）のアカウントだけを作れる。設置先は段階2、広告主は段階4で開ける。
開ける役割は enabled_roles で切り替える。
"""
from __future__ import annotations

from typing import Iterable, Optional

from .errors import Forbidden, NotFound, ValidationError
from .models import (ROLE_ZIGEN, ROLES, AuditEntry, Panel, User, new_id)
from .ports import AuditLog, Clock, Repository, SystemClock

SYSTEM_ACTOR = "system"


class Auditor:
    def __init__(self, log: AuditLog, clock: Clock):
        self.log = log
        self.clock = clock

    def record(self, actor_id: str, action: str, target_type: str, target_id: str,
               **detail) -> None:
        self.log.append(AuditEntry(
            id=new_id(), at=self.clock.now(), actor_id=actor_id, action=action,
            target_type=target_type, target_id=target_id, detail=detail,
        ))


def require_role(user: Optional[User], *roles: str) -> User:
    if user is None or not user.active:
        raise Forbidden("ログインしてください")
    if user.role not in roles:
        raise Forbidden("この操作をする権限がありません")
    return user


def can_view_panel(user: User, panel: Panel) -> bool:
    """FR-1002: 設置先は自分のパネルだけ見える。ZIGEN はすべて。"""
    if not user.active:
        return False
    if user.role == ROLE_ZIGEN:
        return True
    if user.role == "site":
        return user.site_id is not None and user.site_id == panel.site_id
    return False


class UserService:
    def __init__(self, users: Repository[User], auditor: Auditor,
                 enabled_roles: Iterable[str] = (ROLE_ZIGEN,), clock: Clock | None = None):
        self.users = users
        self.auditor = auditor
        self.enabled_roles = tuple(enabled_roles)
        self.clock = clock or SystemClock()

    def find_by_email(self, email: str) -> Optional[User]:
        email = (email or "").strip().lower()
        return next((u for u in self.users.list() if u.email == email), None)

    def create(self, actor_id: str, *, email: str, display_name: str, role: str,
               uid: Optional[str] = None, actor: Optional[User] = None) -> User:
        """アカウントを作る。actor が None のときは初回の管理者づくり（CLI）だけ許す。"""
        if actor is not None:
            require_role(actor, ROLE_ZIGEN)
        email = (email or "").strip().lower()
        errors = {}
        if "@" not in email:
            errors["email"] = "メールアドレスを入れてください"
        if not (display_name or "").strip():
            errors["display_name"] = "名前を入れてください"
        if role not in ROLES:
            errors["role"] = "役割が正しくありません"
        elif role not in self.enabled_roles:
            errors["role"] = "この役割のアカウントはまだ作れません（段階2以降）"
        if not errors and self.find_by_email(email):
            errors["email"] = "このメールアドレスは登録済みです"
        if errors:
            raise ValidationError(errors)
        user = User(id=uid or new_id(), email=email, display_name=display_name.strip(),
                    role=role, created_at=self.clock.now())
        self.users.save(user)
        self.auditor.record(actor_id, "user.create", "user", user.id, email=email, role=role)
        return user

    def set_active(self, actor: User, user_id: str, active: bool) -> User:
        require_role(actor, ROLE_ZIGEN)
        user = self.users.get(user_id)
        if user is None:
            raise NotFound("利用者が見つかりません")
        if user.id == actor.id and not active:
            raise ValidationError({"active": "自分自身は止められません"})
        user.active = active
        self.users.save(user)
        self.auditor.record(actor.id, "user.activate" if active else "user.deactivate",
                            "user", user.id)
        return user

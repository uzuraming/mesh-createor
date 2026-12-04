"""外のサービスとの差し替え口。実装は mmcloud.adapters にある。

ドメインはここに書いた形だけを使う。Firestore / Cloud Storage / Gemini / メールの
どれを使っているかをドメインは知らない。
"""
from __future__ import annotations

from datetime import datetime
from typing import Generic, Iterable, Optional, Protocol, TypeVar

from .models import AuditEntry, CheckFinding, DesignRequest, Proposal

T = TypeVar("T")


class Repository(Protocol, Generic[T]):
    def get(self, id: str) -> Optional[T]: ...
    def list(self) -> list[T]: ...
    def save(self, item: T) -> None: ...


class AuditLog(Protocol):
    """操作記録。追記と参照だけ。消す・書き換える口は持たせない（FR-1003）。"""

    def append(self, entry: AuditEntry) -> None: ...
    def list(self, limit: int = 200) -> list[AuditEntry]: ...


class AiClient(Protocol):
    def propose(self, request: DesignRequest, count: int, templates: Iterable[str]) -> list[Proposal]:
        """方向の違う案を count 個返す。失敗したら例外を投げる。"""


class ContentChecker(Protocol):
    """申込の文を確かめ、気になる点を返す（FR-601）。competitors は設置先が競合として扱う店・業種。"""

    def check(self, *, plan: str, request: DesignRequest, proposal: Optional[Proposal],
              competitors: str) -> list[CheckFinding]: ...


class Mailer(Protocol):
    def send(self, to: list[str], subject: str, body: str) -> None: ...


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        from .models import utcnow
        return utcnow()


class BlobStore(Protocol):
    """動画・画像の置き場（本番は Cloud Storage、手元はローカルのディレクトリ）。"""

    def put(self, path: str, data: bytes, content_type: str) -> None: ...
    def get(self, path: str) -> bytes: ...


class Checkout:
    """支払い画面（Stripe Checkout）を開いた結果。"""

    def __init__(self, id: str, url: str):
        self.id = id
        self.url = url


class CheckoutStatus:
    """authorized: カードの仮押さえが済んだ（まだ請求は確定していない）。"""

    def __init__(self, authorized: bool, payment_id: str = ""):
        self.authorized = authorized
        self.payment_id = payment_id


class PaymentGateway(Protocol):
    """支払い（F5）。承認で確定し、差し戻しなら請求しない（FR-502）ので、仮押さえ→確定／取り消しの形にする。"""

    def create_checkout(self, *, reference: str, amount: int, description: str, email: str,
                        success_url: str, cancel_url: str, expires_at: datetime) -> Checkout: ...
    def checkout_status(self, checkout_id: str) -> CheckoutStatus: ...
    def capture(self, payment_id: str) -> None: ...
    def cancel(self, payment_id: str) -> None: ...


class Renderer(Protocol):
    """パネルのドット数に合わせて書き出す（FR-205, FR-207）。template は TemplateDef。"""

    def render_still(self, proposal: Proposal, template, width: int, height: int) -> bytes:
        """静止画（png）。"""

    def render_video(self, proposal: Proposal, template, width: int, height: int,
                     seconds: int) -> bytes:
        """動画（mp4）。帯が長いときは横に流す。"""

    def convert_upload(self, data: bytes, filename: str, width: int, height: int,
                       seconds: int) -> tuple[bytes, bytes]:
        """持ち込みの画像・動画を (png, mp4) にする。"""

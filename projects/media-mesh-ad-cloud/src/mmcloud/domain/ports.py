"""外のサービスとの差し替え口。実装は mmcloud.adapters にある。

ドメインはここに書いた形だけを使う。Firestore / Cloud Storage / Gemini / メールの
どれを使っているかをドメインは知らない。
"""
from __future__ import annotations

from datetime import datetime
from typing import Generic, Iterable, Optional, Protocol, TypeVar

from .models import AuditEntry, DesignRequest, Proposal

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

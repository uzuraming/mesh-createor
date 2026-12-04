"""手元・テスト用の実装。標準ライブラリだけ。"""
from __future__ import annotations

import copy
import os
import re
import threading
from typing import Callable, Generic, Iterable, Optional, TypeVar

from ..domain.models import AuditEntry, CheckFinding, DesignRequest, Proposal

T = TypeVar("T")


class MemoryRepository(Generic[T]):
    def __init__(self):
        self._items: dict[str, T] = {}
        self._lock = threading.Lock()

    def get(self, id: str) -> Optional[T]:
        with self._lock:
            item = self._items.get(id)
            return copy.deepcopy(item) if item is not None else None

    def list(self) -> list[T]:
        with self._lock:
            return [copy.deepcopy(i) for i in self._items.values()]

    def save(self, item: T) -> None:
        with self._lock:
            self._items[item.id] = copy.deepcopy(item)


class MemoryAuditLog:
    def __init__(self):
        self._entries: list[AuditEntry] = []

    def append(self, entry: AuditEntry) -> None:
        self._entries.append(copy.deepcopy(entry))

    def list(self, limit: int = 200) -> list[AuditEntry]:
        return [copy.deepcopy(e) for e in reversed(self._entries[-limit:])]


class MemoryBlobStore:
    def __init__(self):
        self.items: dict[str, tuple[bytes, str]] = {}

    def put(self, path: str, data: bytes, content_type: str) -> None:
        self.items[path] = (data, content_type)

    def get(self, path: str) -> bytes:
        return self.items[path][0]


class LocalBlobStore:
    """ローカルのディレクトリに置く（手元で動かすとき）。"""

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def _path(self, path: str) -> str:
        full = os.path.abspath(os.path.join(self.root, path))
        if not full.startswith(self.root + os.sep):
            raise ValueError("不正なパスです")
        return full

    def put(self, path: str, data: bytes, content_type: str) -> None:
        full = self._path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)

    def get(self, path: str) -> bytes:
        with open(self._path(path), "rb") as f:
            return f.read()


class FakeAiClient:
    """AI の代わり。決まった案を返すか、behavior で失敗・遅延を再現する。"""

    def __init__(self, behavior: Optional[Callable[[DesignRequest], list[Proposal]]] = None):
        self.behavior = behavior
        self.calls = 0

    def propose(self, request: DesignRequest, count: int,
                templates: Iterable[str]) -> list[Proposal]:
        self.calls += 1
        if self.behavior is not None:
            return self.behavior(request)
        templates = list(templates)
        shop = request.shop_name[:7] or "ご来店を"
        samples = [("本日限り", shop, "今日だけを強調"),
                   ("冬の特価", "最大半額", "値引きを前に出す"),
                   ("ぜひ来て", "お待ちしてます", "来店を誘う")]
        return [Proposal(line1=l1, line2=l2, band=request.address_or_url,
                         template=templates[i % len(templates)], fg="#ffffff", bg="#000000",
                         direction=d, source="ai")
                for i, (l1, l2, d) in enumerate(samples[:count])]


class FakeRenderer:
    """書き出しの代わり。中身はサイズが分かる短いバイト列。"""

    def __init__(self):
        self.calls: list[tuple] = []

    def render_still(self, proposal, template, width, height) -> bytes:
        self.calls.append(("still", width, height))
        return f"PNG {width}x{height} {proposal.line1}".encode()

    def render_video(self, proposal, template, width, height, seconds) -> bytes:
        self.calls.append(("video", width, height, seconds))
        return f"MP4 {width}x{height} {seconds}s".encode()

    def convert_upload(self, data, filename, width, height, seconds):
        self.calls.append(("upload", width, height, seconds))
        return f"PNG {width}x{height}".encode(), f"MP4 {width}x{height} {seconds}s".encode()


class FixedClock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now

    def advance(self, delta):
        self._now = self._now + delta


class FakeChecker:
    """AI の確認の代わり（手元・テスト用）。決まった言葉と形だけで拾う。本物は GeminiChecker。"""

    WORDS = {
        "悪口": ("バカ", "馬鹿", "アホ", "死ね", "クソ", "最低な"),
        "性的な内容": ("アダルト", "エロ"),
        "政治・宗教": ("選挙", "投票", "政党", "入信"),
    }
    PHONE = re.compile(r"0\d{1,4}-?\d{1,4}-?\d{3,4}")
    MAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

    def __init__(self, behavior: Optional[Callable[..., list]] = None):
        self.behavior = behavior
        self.calls = 0

    def check(self, *, plan, request, proposal, competitors):
        self.calls += 1
        if self.behavior is not None:
            return self.behavior(plan=plan, request=request, proposal=proposal, competitors=competitors)
        texts = [request.message, request.shop_name, request.address_or_url]
        if proposal is not None:
            texts += [proposal.line1, proposal.line2, proposal.band]
        text = " ".join(t for t in texts if t)
        found = []
        for category, words in self.WORDS.items():
            hit = next((w for w in words if w in text), None)
            if hit:
                found.append(CheckFinding(category, f"「{hit}」が含まれています"))
        if self.PHONE.search(text) or self.MAIL.search(text):
            found.append(CheckFinding("個人情報", "電話番号かメールアドレスのようなものが含まれています"))
        for name in (c.strip() for c in (competitors or "").splitlines()):
            if name and name in text:
                found.append(CheckFinding("競合", f"設置先が競合として扱う「{name}」が含まれています"))
        return found

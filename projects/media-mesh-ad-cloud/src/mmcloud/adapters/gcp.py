"""GCP の実装（Firestore、Cloud Storage）。本番だけで使う。"""
from __future__ import annotations

from typing import Generic, Optional, Type, TypeVar

from ..domain.models import AuditEntry

T = TypeVar("T")


class FirestoreRepository(Generic[T]):
    """1種類のデータ = 1コレクション。ドキュメント id はデータの id。"""

    def __init__(self, client, collection: str, cls: Type[T]):
        self._col = client.collection(collection)
        self._cls = cls

    def get(self, id: str) -> Optional[T]:
        snap = self._col.document(id).get()
        return self._cls.from_dict(snap.to_dict()) if snap.exists else None

    def list(self) -> list[T]:
        return [self._cls.from_dict(s.to_dict()) for s in self._col.stream()]

    def save(self, item: T) -> None:
        self._col.document(item.id).set(item.to_dict())


class FirestoreAuditLog:
    """追記だけ。Firestore のセキュリティルールでもクライアントからの書き換えを禁止する。"""

    def __init__(self, client, collection: str = "audit_log"):
        self._col = client.collection(collection)

    def append(self, entry: AuditEntry) -> None:
        self._col.document(entry.id).create(entry.to_dict())

    def list(self, limit: int = 200) -> list[AuditEntry]:
        from google.cloud import firestore
        query = self._col.order_by("at", direction=firestore.Query.DESCENDING).limit(limit)
        return [AuditEntry.from_dict(s.to_dict()) for s in query.stream()]


class GcsBlobStore:
    def __init__(self, bucket_name: str, project: Optional[str] = None):
        import os

        from google.cloud import storage
        if os.environ.get("STORAGE_EMULATOR_HOST"):
            # 手元のエミュレータ（fake-gcs-server）。認証なしで使い、バケットが無ければ作る
            from google.auth.credentials import AnonymousCredentials
            client = storage.Client(project=project or "demo", credentials=AnonymousCredentials())
            bucket = client.bucket(bucket_name)
            if not bucket.exists():
                client.create_bucket(bucket_name)
        else:
            client = storage.Client(project=project)
        self._bucket = client.bucket(bucket_name)

    def put(self, path: str, data: bytes, content_type: str) -> None:
        self._bucket.blob(path).upload_from_string(data, content_type=content_type)

    def get(self, path: str) -> bytes:
        return self._bucket.blob(path).download_as_bytes()

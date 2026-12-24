"""File storage: Supabase Storage (REST) when configured, otherwise a local `.storage/` directory."""

from pathlib import Path

import httpx

from admission_bot.config import Settings


class Storage:
    def __init__(
        self,
        *,
        supabase_url: str | None = None,
        service_key: str | None = None,
        bucket: str = "documents",
        local_dir: Path | str = ".storage",
        timeout: float = 60.0,
    ):
        self.supabase_url = supabase_url.rstrip("/") if supabase_url else None
        self._service_key = service_key  # never logged or included in errors
        self.bucket = bucket
        self.local_dir = Path(local_dir)
        self.timeout = timeout

    @classmethod
    def from_settings(cls, settings: Settings) -> "Storage":
        key = settings.supabase_service_key.get_secret_value() if settings.supabase_service_key else None
        return cls(supabase_url=settings.supabase_url, service_key=key, bucket=settings.storage_bucket)

    @property
    def remote(self) -> bool:
        return bool(self.supabase_url and self._service_key)

    def put(self, key: str, data: bytes, content_type: str) -> str:
        """Store `data` under `key` and return the key (relative to the bucket / local dir)."""
        parts = Path(key).parts
        if not key or key.startswith("/") or ".." in parts:
            raise ValueError(f"invalid storage key: {key!r}")
        if self.remote:
            resp = httpx.post(
                f"{self.supabase_url}/storage/v1/object/{self.bucket}/{key}",
                content=data,
                headers={
                    "Authorization": f"Bearer {self._service_key}",
                    "Content-Type": content_type,
                    "x-upsert": "true",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return key
        path = self.local_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def get(self, key: str) -> bytes:
        """Return the bytes stored under `key` (raises if missing)."""
        parts = Path(key).parts
        if not key or key.startswith("/") or ".." in parts:
            raise ValueError(f"invalid storage key: {key!r}")
        if self.remote:
            resp = httpx.get(
                f"{self.supabase_url}/storage/v1/object/{self.bucket}/{key}",
                headers={"Authorization": f"Bearer {self._service_key}"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.content
        return (self.local_dir / key).read_bytes()

    def delete(self, key: str) -> None:
        """Delete the object stored under `key`; a missing object counts as deleted."""
        parts = Path(key).parts
        if not key or key.startswith("/") or ".." in parts:
            raise ValueError(f"invalid storage key: {key!r}")
        if self.remote:
            resp = httpx.delete(
                f"{self.supabase_url}/storage/v1/object/{self.bucket}/{key}",
                headers={"Authorization": f"Bearer {self._service_key}"},
                timeout=self.timeout,
            )
            if resp.status_code in (400, 404) and "not found" in resp.text.lower():
                return
            resp.raise_for_status()
            return
        (self.local_dir / key).unlink(missing_ok=True)

    def ping(self, timeout: float = 5.0) -> None:
        """Cheap reachability check: list at most one object in the bucket (raises on failure)."""
        if self.remote:
            resp = httpx.post(
                f"{self.supabase_url}/storage/v1/object/list/{self.bucket}",
                headers={"Authorization": f"Bearer {self._service_key}"},
                json={"prefix": "", "limit": 1},
                timeout=timeout,
            )
            resp.raise_for_status()
            return
        self.local_dir.mkdir(parents=True, exist_ok=True)

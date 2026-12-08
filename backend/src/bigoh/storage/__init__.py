"""Published files (videos, chapters): S3-compatible storage (R2 in production, MinIO in
compose), or a local directory the API serves at /media when no endpoint is configured."""

from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from bigoh.config import Settings, settings


class StorageError(RuntimeError):
    pass


class Storage(Protocol):
    def put_file(self, key: str, path: Path, content_type: str) -> str:
        """Store a file under key and return its public URL."""
        ...


def check_key(key: str) -> str:
    p = PurePosixPath(key)
    if not key or p.is_absolute() or ".." in p.parts or "\\" in key:
        raise StorageError(f"bad storage key: {key!r}")
    return key


def public_url(base: str, key: str) -> str:
    return f"{base.rstrip('/')}/{key}"


class LocalStorage:
    def __init__(self, root: Path, base_url: str) -> None:
        self.root = root
        self.base_url = base_url

    def put_file(self, key: str, path: Path, content_type: str) -> str:
        dest = self.root / check_key(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        return public_url(self.base_url, key)


class S3Storage:
    def __init__(self, client: Any, bucket: str, base_url: str) -> None:
        self.client = client
        self.bucket = bucket
        self.base_url = base_url

    @classmethod
    def from_settings(cls, cfg: Settings) -> S3Storage:
        import boto3  # pyright: ignore[reportMissingTypeStubs]

        client: Any = boto3.client(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            "s3",
            endpoint_url=cfg.storage_endpoint,
            aws_access_key_id=cfg.storage_access_key_id,
            aws_secret_access_key=cfg.storage_secret_access_key,
            region_name=cfg.storage_region,
        )
        return cls(client, cfg.storage_bucket, cfg.public_video_base_url)

    def ensure_bucket(self) -> bool:
        """Create the bucket if it's missing. True if it was created."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return False
        except Exception:
            pass
        try:
            self.client.create_bucket(Bucket=self.bucket)
        except Exception as e:
            raise StorageError(f"cannot create bucket {self.bucket}: {e}") from e
        return True

    def put_file(self, key: str, path: Path, content_type: str) -> str:
        try:
            self.client.upload_file(
                str(path),
                self.bucket,
                check_key(key),
                ExtraArgs={
                    "ContentType": content_type,
                    # Keys are content-versioned (they include the render id): cache forever.
                    "CacheControl": "public, max-age=31536000, immutable",
                },
            )
        except Exception as e:  # botocore raises many unrelated types
            raise StorageError(f"upload of {key} failed: {e}") from e
        return public_url(self.base_url, key)


def get_storage(cfg: Settings | None = None) -> Storage:
    cfg = cfg or settings()
    if cfg.storage_endpoint:
        return S3Storage.from_settings(cfg)
    return LocalStorage(cfg.storage_local_dir, cfg.public_video_base_url)

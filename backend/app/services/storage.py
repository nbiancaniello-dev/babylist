from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from ..config import Settings, UPLOADS_DIR, get_settings


@dataclass
class StoredImage:
    """Result of persisting an image to AWS S3 or local disk."""

    url: str
    key: str
    backend: str  # "s3" | "local"


class StorageService:
    """Stores item images in AWS S3 when configured, with local disk fallback."""

    def __init__(self, settings: Settings | None = None, uploads_dir: Path | None = None) -> None:
        self.settings = settings or get_settings()
        self.uploads_dir = uploads_dir or UPLOADS_DIR

    @property
    def mode(self) -> str:
        """Return active storage backend ('s3' or 'local')."""
        return "s3" if self.settings.is_s3_configured else "local"

    def _s3_client(self):
        kwargs = {
            "region_name": self.settings.aws_region.strip() or "us-east-1",
        }
        if self.settings.has_explicit_aws_keys:
            kwargs["aws_access_key_id"] = self.settings.aws_access_key_id
            kwargs["aws_secret_access_key"] = self.settings.aws_secret_access_key
        if self.settings.s3_endpoint_url.strip():
            kwargs["endpoint_url"] = self.settings.s3_endpoint_url.strip()
        return boto3.client("s3", **kwargs)

    def _build_s3_url(self, key: str) -> str:
        base = self.settings.s3_public_base_url.strip().rstrip("/")
        if base:
            return f"{base}/{key}"
        endpoint = self.settings.s3_endpoint_url.strip().rstrip("/")
        bucket = self.settings.s3_bucket_name.strip()
        if endpoint:
            return f"{endpoint}/{bucket}/{key}"
        return f"https://{bucket}.s3.{self.settings.aws_region}.amazonaws.com/{key}"

    def public_url_for_key(self, key: str, backend: str) -> str | None:
        """Compute expected public URL for a stored key on the given backend."""
        if backend == "s3":
            return self._build_s3_url(key)
        if backend == "local":
            return f"/uploads/{key}"
        return None

    def is_key_owned_by_baby(self, key: str, backend: str, baby_id: int) -> bool:
        """Verify a client-supplied storage key belongs to the given baby's upload namespace."""
        if not key or ".." in key:
            return False
        if backend == "s3":
            return key.startswith(f"babylist/items/{baby_id}/")
        if backend == "local":
            return (
                "/" not in key
                and "\\" not in key
                and key.startswith(f"{baby_id}_")
                and (self.uploads_dir / key).is_file()
            )
        return False

    def save_image(
        self,
        content: bytes,
        content_type: str,
        extension: str,
        baby_id: int | None = None,
    ) -> StoredImage:
        """Persist image bytes to S3 (when configured) or local uploads directory."""
        safe_ext = extension if extension.startswith(".") else f".{extension}"
        filename = f"{uuid4().hex}{safe_ext}"

        if self.mode == "s3":
            key = f"babylist/items/{baby_id}/{filename}" if baby_id is not None else f"babylist/items/{filename}"
            client = self._s3_client()
            client.put_object(
                Bucket=self.settings.s3_bucket_name.strip(),
                Key=key,
                Body=content,
                ContentType=content_type,
            )
            return StoredImage(
                url=self._build_s3_url(key),
                key=key,
                backend="s3",
            )

        local_name = f"{baby_id}_{filename}" if baby_id is not None else filename
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        dest = self.uploads_dir / local_name
        dest.write_bytes(content)
        return StoredImage(
            url=f"/uploads/{local_name}",
            key=local_name,
            backend="local",
        )

    def delete_image(self, key: str | None, backend: str | None) -> None:
        """Delete an image from its backing store; ignores missing files."""
        if not key or not backend or backend == "none" or ".." in key:
            return

        if backend == "s3" and self.settings.is_s3_configured:
            if not key.startswith("babylist/items/"):
                return
            try:
                client = self._s3_client()
                client.delete_object(Bucket=self.settings.s3_bucket_name.strip(), Key=key)
            except (BotoCoreError, ClientError):
                pass
            return

        if backend == "local":
            target = (self.uploads_dir / Path(key).name).resolve()
            uploads_root = self.uploads_dir.resolve()
            if target.parent == uploads_root and target.exists():
                target.unlink(missing_ok=True)


def get_storage_service() -> StorageService:
    """FastAPI dependency returning a StorageService bound to current settings."""
    return StorageService(settings=get_settings(), uploads_dir=UPLOADS_DIR)

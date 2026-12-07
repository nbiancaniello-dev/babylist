from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOADS_DIR = BASE_DIR / "uploads"


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and environment variables."""

    database_url: str = "sqlite:///./babylist.db"
    jwt_secret_key: str = ""
    jwt_expire_hours: int = 168
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = ""

    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_use_iam_role: bool = False
    aws_region: str = "us-east-1"
    s3_bucket_name: str = ""
    s3_public_base_url: str = ""
    s3_endpoint_url: str = ""
    ses_from_email: str = ""

    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def resolved_database_url(self) -> str:
        """Anchor relative SQLite paths and normalize PostgreSQL URLs to use psycopg."""
        url = self.database_url.strip()
        if url.startswith("sqlite:///./"):
            rel_path = url[len("sqlite:///./"):]
            return f"sqlite:///{(BASE_DIR / rel_path).as_posix()}"
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def has_explicit_aws_keys(self) -> bool:
        """Return True when both static AWS access key ID and secret key are set."""
        return bool(self.aws_access_key_id.strip() and self.aws_secret_access_key.strip())

    @property
    def has_aws_credentials(self) -> bool:
        """Return True when explicit AWS keys or an ECS/IAM role credential source is available."""
        return bool(
            self.has_explicit_aws_keys
            or self.aws_use_iam_role
            or os.getenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI")
            or os.getenv("AWS_CONTAINER_CREDENTIALS_FULL_URI")
        )

    @property
    def is_s3_configured(self) -> bool:
        """Return True when S3 bucket name and AWS credentials (keys or IAM role) are configured."""
        return bool(self.s3_bucket_name.strip() and self.has_aws_credentials)

    @property
    def is_ses_configured(self) -> bool:
        """Return True when verified SES sender email and AWS credentials are configured."""
        return bool(self.ses_from_email.strip() and self.has_aws_credentials)

    @property
    def is_smtp_configured(self) -> bool:
        """Return True when SMTP host, username, and password are provided."""
        return bool(
            self.smtp_host.strip()
            and self.smtp_username.strip()
            and self.smtp_password.strip()
        )

    @property
    def resolved_smtp_from_email(self) -> str:
        """Return explicit SMTP sender email or fall back to SMTP username."""
        return self.smtp_from_email.strip() or self.smtp_username.strip()

    @property
    def resolved_smtp_password(self) -> str:
        """Strip whitespace from SMTP passwords (e.g., Google 16-char App Passwords)."""
        return "".join(self.smtp_password.split())

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

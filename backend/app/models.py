from datetime import datetime, timezone
import secrets

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def generate_share_id() -> str:
    """Generate an unguessable URL-safe share identifier for a family's wishlist."""
    return secrets.token_urlsafe(16)


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""


class BabySettings(Base):
    """Per-family configuration for the unborn baby, share link, theme, and welcome copy."""

    __tablename__ = "baby_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    share_id: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False,
        default=generate_share_id,
    )
    baby_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Baby")
    baby_sex: Mapped[str] = mapped_column(String(20), nullable=False, default="surprise")
    theme: Mapped[str] = mapped_column(String(30), nullable=False, default="sage")
    language: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="en",
        server_default="en",
    )
    due_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    welcome_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="We are so excited to welcome our little one! Thank you for helping us prepare for this next chapter.",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class WishlistItem(Base):
    """A baby wishlist item added by parents and optionally reserved by guests."""

    __tablename__ = "wishlist_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    baby_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("baby_settings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    image_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    storage_backend: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    price: Mapped[str | None] = mapped_column(String(60), nullable=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Essentials")
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_reserved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reserved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reserved_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


class AppState(Base):
    """Key-value application state (e.g., auto-generated JWT secret)."""

    __tablename__ = "app_state"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class ParentAccount(Base):
    """Registered parent or co-parent account authenticated via Email + OTP."""

    __tablename__ = "parent_accounts"
    __table_args__ = (
        Index(
            "uq_parent_single_owner_per_baby",
            "baby_id",
            unique=True,
            sqlite_where=text("role = 'owner'"),
            postgresql_where=text("role = 'owner'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    baby_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("baby_settings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="owner")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )


class EmailOtpCode(Base):
    """Short-lived 6-digit OTP code for passwordless parent authentication."""

    __tablename__ = "email_otp_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

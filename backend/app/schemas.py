import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_THEMES = ("sage", "blossom", "sky", "lemon", "lavender")
VALID_SEXES = ("boy", "girl", "surprise")
VALID_LANGUAGES = ("en", "es")
VALID_PRIORITIES = ("must_have", "medium", "nice_to_have")

_EMAIL_REGEX = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}$"
)


def normalize_and_validate_email(value: str) -> str:
    """Strip, lowercase, and validate an email address format."""
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 320 or not _EMAIL_REGEX.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


class AuthStatusResponse(BaseModel):
    registration_open: bool = True
    email_mode: Literal["ses", "smtp", "local"]


class RequestCodePayload(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    mode: Literal["register", "login"]

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)


class RequestCodeResponse(BaseModel):
    message: str
    email: str
    mode: Literal["register", "login"]
    expires_in_seconds: int = 600
    email_mode: Literal["ses", "smtp", "local"]
    dev_code: str | None = None


class VerifyCodePayload(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    code: str = Field(min_length=6, max_length=12)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        cleaned = value.strip()
        if not re.fullmatch(r"\d{6}", cleaned):
            raise ValueError("Verification code must be a 6-digit number.")
        return cleaned


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    email: str
    role: Literal["owner", "co_parent"]
    baby_id: int
    share_id: str


class ParentMeResponse(BaseModel):
    id: int
    email: str
    role: Literal["owner", "co_parent"]
    baby_id: int
    share_id: str

    model_config = ConfigDict(from_attributes=True)


class ParentAccountResponse(BaseModel):
    id: int
    email: str
    role: Literal["owner", "co_parent"]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AddParentRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_and_validate_email(value)


class BabySettingsResponse(BaseModel):
    id: int
    share_id: str
    baby_name: str
    baby_sex: Literal["boy", "girl", "surprise"]
    theme: Literal["sage", "blossom", "sky", "lemon", "lavender"]
    language: Literal["en", "es"] = "en"
    due_date: str | None = None
    welcome_message: str
    storage_mode: Literal["s3", "local"]
    email_mode: Literal["ses", "smtp", "local"]
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PublicBabySettingsResponse(BaseModel):
    share_id: str
    baby_name: str
    baby_sex: Literal["boy", "girl", "surprise"]
    theme: Literal["sage", "blossom", "sky", "lemon", "lavender"]
    language: Literal["en", "es"] = "en"
    due_date: str | None = None
    welcome_message: str
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BabySettingsUpdate(BaseModel):
    baby_name: str = Field(min_length=1, max_length=120)
    baby_sex: Literal["boy", "girl", "surprise"]
    theme: Literal["sage", "blossom", "sky", "lemon", "lavender"]
    language: Literal["en", "es"] | None = None
    due_date: str | None = Field(default=None, max_length=40)
    welcome_message: str = Field(min_length=1, max_length=2000)

    @field_validator("baby_name")
    @classmethod
    def clean_baby_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("welcome_message")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("due_date")
    @classmethod
    def clean_optional_date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LinkPreviewRequest(BaseModel):
    url: str = Field(min_length=4, max_length=2048)


class LinkPreviewResponse(BaseModel):
    url: str
    valid_format: bool = True
    reachable: bool
    title: str = ""
    image_url: str | None = None
    price: str | None = None
    description: str | None = None
    store_domain: str = ""
    warning: str | None = None


class UploadedImageResponse(BaseModel):
    image_url: str
    image_storage_key: str
    storage_backend: Literal["s3", "local"]


class WishlistItemBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    url: str = Field(min_length=4, max_length=2048)
    price: str | None = Field(default=None, max_length=60)
    category: str = Field(default="Essentials", min_length=1, max_length=80)
    priority: Literal["must_have", "medium", "nice_to_have"] = "medium"
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("title", "category")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("price", "notes")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class WishlistItemCreate(WishlistItemBase):
    image_url: str | None = Field(default=None, max_length=2048)
    image_storage_key: str | None = Field(default=None, max_length=512)
    storage_backend: Literal["s3", "local", "none"] = "none"


class WishlistItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    url: str | None = Field(default=None, min_length=4, max_length=2048)
    price: str | None = Field(default=None, max_length=60)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    priority: Literal["must_have", "medium", "nice_to_have"] | None = None
    notes: str | None = Field(default=None, max_length=1000)
    image_url: str | None = Field(default=None, max_length=2048)
    image_storage_key: str | None = Field(default=None, max_length=512)
    storage_backend: Literal["s3", "local", "none"] | None = None
    replace_image: bool = False


class WishlistItemResponse(BaseModel):
    id: int
    title: str
    url: str
    image_url: str | None = None
    image_storage_key: str | None = None
    storage_backend: str
    price: str | None = None
    category: str
    priority: str
    notes: str | None = None
    is_reserved: bool
    reserved_by: str | None = None
    reserved_note: str | None = None
    reserved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReserveItemRequest(BaseModel):
    reserved_by: str = Field(min_length=1, max_length=120)
    reserved_note: str | None = Field(default=None, max_length=500)

    @field_validator("reserved_by")
    @classmethod
    def strip_reserver(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Please enter your name.")
        return cleaned

    @field_validator("reserved_note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PublicWishlistItemResponse(BaseModel):
    id: int
    title: str
    url: str
    image_url: str | None = None
    price: str | None = None
    category: str
    priority: str
    notes: str | None = None
    is_reserved: bool
    reserved_by: str | None = None
    reserved_note: str | None = None
    reserved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PublicWishlistResponse(BaseModel):
    settings: PublicBabySettingsResponse
    items: list[PublicWishlistItemResponse]

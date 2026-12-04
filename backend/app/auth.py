import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .database import get_db
from .models import AppState, ParentAccount

bearer_scheme = HTTPBearer(auto_error=False)
JWT_SECRET_STATE_KEY = "jwt_secret"


def get_jwt_secret(db: Session, settings: Settings) -> str:
    """Return configured JWT secret or auto-generate and persist one in app_state."""
    configured = settings.jwt_secret_key.strip()
    if configured:
        return configured

    existing = db.get(AppState, JWT_SECRET_STATE_KEY)
    if existing is not None and existing.value:
        return existing.value

    generated = secrets.token_urlsafe(48)
    try:
        db.add(AppState(key=JWT_SECRET_STATE_KEY, value=generated))
        db.commit()
        return generated
    except IntegrityError:
        db.rollback()
        existing = db.get(AppState, JWT_SECRET_STATE_KEY)
        if existing is not None and existing.value:
            return existing.value
        raise


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit OTP code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(email: str, code: str, secret: str) -> str:
    """Compute an HMAC-SHA256 hex digest binding the OTP code to the normalized email."""
    message = f"{email.strip().lower()}:{code}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def create_access_token(email: str, baby_id: int, secret: str, expire_hours: int) -> str:
    """Issue a signed HS256 JWT for the authenticated parent email and baby_id."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": email.strip().lower(),
        "baby_id": baby_id,
        "iat": now,
        "exp": now + timedelta(hours=expire_hours),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def get_current_parent(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ParentAccount:
    """Require a valid Bearer JWT and return the corresponding ParentAccount row."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Parent authentication required.",
        )

    secret = get_jwt_secret(db, settings)
    try:
        payload = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"],
        )
        subject = payload.get("sub")
        baby_id = payload.get("baby_id")
        if (
            not subject
            or not isinstance(subject, str)
            or isinstance(baby_id, bool)
            or not isinstance(baby_id, int)
        ):
            raise ValueError("Invalid token claims.")

        normalized_email = subject.strip().lower()
        parent = (
            db.query(ParentAccount)
            .filter(
                ParentAccount.email == normalized_email,
                ParentAccount.baby_id == baby_id,
            )
            .first()
        )
        if parent is None:
            raise ValueError("Parent account does not exist.")
        return parent
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired parent session. Please sign in again.",
        ) from exc

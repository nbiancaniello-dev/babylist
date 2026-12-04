import hmac
from datetime import timedelta, timezone

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import asc, desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import (
    create_access_token,
    generate_otp_code,
    get_current_parent,
    get_jwt_secret,
    hash_otp_code,
)
from ..config import Settings, get_settings
from ..database import get_db
from ..models import BabySettings, EmailOtpCode, ParentAccount, generate_share_id, utc_now
from ..schemas import (
    AddParentRequest,
    AuthStatusResponse,
    ParentAccountResponse,
    ParentMeResponse,
    RequestCodePayload,
    RequestCodeResponse,
    TokenResponse,
    VerifyCodePayload,
)
from ..services.email import EmailDeliveryError, EmailService, get_email_service

router = APIRouter(prefix="/api/auth", tags=["auth"])

OTP_TTL_SECONDS = 600
MAX_OTP_ATTEMPTS = 5


def _ensure_utc(dt):
    """Normalize SQLite naive datetimes to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@router.get("/status", response_model=AuthStatusResponse)
def get_auth_status(
    email_service: EmailService = Depends(get_email_service),
) -> AuthStatusResponse:
    """Public endpoint reporting registration availability and active email mode."""
    return AuthStatusResponse(
        registration_open=True,
        email_mode=email_service.mode,
    )


@router.post("/request-code", response_model=RequestCodeResponse)
def request_otp_code(
    payload: RequestCodePayload,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_service: EmailService = Depends(get_email_service),
) -> RequestCodeResponse:
    """Generate and deliver a 6-digit OTP code for family registration or parent login."""
    existing_parent = db.query(ParentAccount).filter(ParentAccount.email == payload.email).first()

    if payload.mode == "register":
        if existing_parent is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already registered as a parent.",
            )
        baby_name = "Baby"
    else:
        if existing_parent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This email is not registered as a parent.",
            )
        baby_settings = db.get(BabySettings, existing_parent.baby_id)
        baby_name = baby_settings.baby_name if baby_settings and baby_settings.baby_name else "Baby"

    secret = get_jwt_secret(db, settings)
    now = utc_now()
    (
        db.query(EmailOtpCode)
        .filter(EmailOtpCode.email == payload.email, EmailOtpCode.consumed_at.is_(None))
        .update({"consumed_at": now}, synchronize_session=False)
    )

    code = generate_otp_code()
    otp = EmailOtpCode(
        email=payload.email,
        code_hash=hash_otp_code(payload.email, code, secret),
        purpose=payload.mode,
        expires_at=now + timedelta(seconds=OTP_TTL_SECONDS),
        attempts=0,
        consumed_at=None,
    )
    db.add(otp)

    try:
        delivery = email_service.send_otp_code(
            to_email=payload.email,
            code=code,
            purpose=payload.mode,
            baby_name=baby_name,
        )
    except (EmailDeliveryError, BotoCoreError, ClientError) as exc:
        db.rollback()
        if email_service.mode == "ses":
            detail = "Could not deliver verification email via AWS SES. Please check your SES configuration."
        elif email_service.mode == "smtp":
            detail = "Could not deliver verification email via SMTP. Please check your SMTP/Gmail credentials and settings."
        else:
            detail = "Could not deliver verification email. Please check your email configuration."
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail,
        ) from exc

    db.commit()

    return RequestCodeResponse(
        message="Verification code sent.",
        email=payload.email,
        mode=payload.mode,
        expires_in_seconds=OTP_TTL_SECONDS,
        email_mode=delivery.mode,
        dev_code=delivery.dev_code,
    )


@router.post("/verify-code", response_model=TokenResponse)
def verify_otp_code(
    payload: VerifyCodePayload,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Verify a 6-digit OTP code, register the first owner if needed, and issue a JWT."""
    otp = (
        db.query(EmailOtpCode)
        .filter(EmailOtpCode.email == payload.email, EmailOtpCode.consumed_at.is_(None))
        .order_by(desc(EmailOtpCode.created_at), desc(EmailOtpCode.id))
        .first()
    )
    if otp is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code. Please request a new code.",
        )

    now = utc_now()
    if _ensure_utc(otp.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code has expired. Please request a new code.",
        )

    if otp.attempts >= MAX_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many incorrect attempts. Please request a new verification code.",
        )

    secret = get_jwt_secret(db, settings)
    expected_hash = hash_otp_code(payload.email, payload.code, secret)
    if not hmac.compare_digest(otp.code_hash, expected_hash):
        db.query(EmailOtpCode).filter(
            EmailOtpCode.id == otp.id,
            EmailOtpCode.consumed_at.is_(None),
            EmailOtpCode.attempts < MAX_OTP_ATTEMPTS,
        ).update({"attempts": EmailOtpCode.attempts + 1}, synchronize_session=False)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code. Please check the 6 digits and try again.",
        )

    consumed_rows = (
        db.query(EmailOtpCode)
        .filter(
            EmailOtpCode.id == otp.id,
            EmailOtpCode.consumed_at.is_(None),
            EmailOtpCode.attempts < MAX_OTP_ATTEMPTS,
        )
        .update({"consumed_at": now}, synchronize_session=False)
    )
    if consumed_rows == 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code is no longer valid. Please request a new code.",
        )

    if otp.purpose == "register":
        if db.query(ParentAccount).filter(ParentAccount.email == payload.email).first() is not None:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already registered as a parent.",
            )
        baby = BabySettings(share_id=generate_share_id())
        db.add(baby)
        db.flush()

        parent = ParentAccount(email=payload.email, role="owner", baby_id=baby.id)
        db.add(parent)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already registered as a parent.",
            ) from exc
        db.refresh(parent)
        db.refresh(baby)
    else:
        parent = db.query(ParentAccount).filter(ParentAccount.email == payload.email).first()
        db.commit()
        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Parent account no longer exists.",
            )
        baby = db.get(BabySettings, parent.baby_id)
        if baby is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Baby wishlist no longer exists.",
            )

    token = create_access_token(parent.email, parent.baby_id, secret, settings.jwt_expire_hours)
    return TokenResponse(
        access_token=token,
        email=parent.email,
        role=parent.role,
        baby_id=parent.baby_id,
        share_id=baby.share_id,
    )


@router.get("/me", response_model=ParentMeResponse)
def get_me(
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
) -> ParentMeResponse:
    """Return the currently authenticated parent's id, email, role, baby_id, and share_id."""
    baby = db.get(BabySettings, current_parent.baby_id)
    if baby is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Baby wishlist not found.",
        )
    return ParentMeResponse(
        id=current_parent.id,
        email=current_parent.email,
        role=current_parent.role,
        baby_id=current_parent.baby_id,
        share_id=baby.share_id,
    )


@router.get("/parents", response_model=list[ParentAccountResponse])
def list_parents(
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
) -> list[ParentAccount]:
    """List registered parents and co-parents for the authenticated family's baby."""
    return (
        db.query(ParentAccount)
        .filter(ParentAccount.baby_id == current_parent.baby_id)
        .order_by(asc(ParentAccount.created_at), asc(ParentAccount.id))
        .all()
    )


@router.post("/parents", response_model=ParentAccountResponse, status_code=status.HTTP_201_CREATED)
def add_co_parent(
    payload: AddParentRequest,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
) -> ParentAccount:
    """Invite/register a co-parent email for the authenticated family's baby."""
    existing = db.query(ParentAccount).filter(ParentAccount.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email is already registered as a parent.",
        )

    parent = ParentAccount(
        email=payload.email,
        role="co_parent",
        baby_id=current_parent.baby_id,
    )
    db.add(parent)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email is already registered as a parent.",
        ) from exc
    db.refresh(parent)
    return parent


@router.delete("/parents/{parent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_parent(
    parent_id: int,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
) -> None:
    """Remove a co-parent account on the same baby (owner only; cannot remove self, owner, or last parent)."""
    if current_parent.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the primary wishlist owner can remove parent accounts.",
        )

    target = (
        db.query(ParentAccount)
        .filter(
            ParentAccount.id == parent_id,
            ParentAccount.baby_id == current_parent.baby_id,
        )
        .first()
    )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent account not found.",
        )

    if target.id == current_parent.id or target.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The primary owner account cannot be removed.",
        )

    if (
        db.query(ParentAccount)
        .filter(ParentAccount.baby_id == current_parent.baby_id)
        .count()
        <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the last remaining parent account.",
        )

    (
        db.query(EmailOtpCode)
        .filter(EmailOtpCode.email == target.email, EmailOtpCode.consumed_at.is_(None))
        .update({"consumed_at": utc_now()}, synchronize_session=False)
    )
    db.delete(target)
    db.commit()

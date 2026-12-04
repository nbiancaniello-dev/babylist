from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import get_current_parent
from ..database import get_db
from ..models import BabySettings, ParentAccount, generate_share_id, utc_now
from ..schemas import VALID_LANGUAGES, BabySettingsResponse, BabySettingsUpdate
from ..services.email import EmailService, get_email_service
from ..services.storage import StorageService, get_storage_service

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _get_baby_settings(db: Session, baby_id: int) -> BabySettings:
    record = db.get(BabySettings, baby_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Baby wishlist settings not found.",
        )
    return record


def _to_response(
    record: BabySettings,
    storage: StorageService,
    email_service: EmailService,
) -> BabySettingsResponse:
    return BabySettingsResponse(
        id=record.id,
        share_id=record.share_id,
        baby_name=record.baby_name,
        baby_sex=record.baby_sex,
        theme=record.theme,
        language=record.language if record.language in VALID_LANGUAGES else "en",
        due_date=record.due_date,
        welcome_message=record.welcome_message,
        storage_mode=storage.mode,
        email_mode=email_service.mode,
        updated_at=record.updated_at,
    )


@router.get("", response_model=BabySettingsResponse)
def read_baby_settings(
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
    email_service: EmailService = Depends(get_email_service),
) -> BabySettingsResponse:
    """Authenticated parent endpoint returning the family's baby settings and share link."""
    record = _get_baby_settings(db, current_parent.baby_id)
    return _to_response(record, storage, email_service)


@router.put("", response_model=BabySettingsResponse)
def update_baby_settings(
    payload: BabySettingsUpdate,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
    email_service: EmailService = Depends(get_email_service),
) -> BabySettingsResponse:
    """Authenticated parent endpoint to update baby info and theme."""
    record = _get_baby_settings(db, current_parent.baby_id)
    record.baby_name = payload.baby_name
    record.baby_sex = payload.baby_sex
    record.theme = payload.theme
    if payload.language is not None:
        record.language = payload.language
    record.due_date = payload.due_date
    record.welcome_message = payload.welcome_message
    record.updated_at = utc_now()

    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_response(record, storage, email_service)


@router.post("/regenerate-share-link", response_model=BabySettingsResponse)
def regenerate_share_link(
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
    email_service: EmailService = Depends(get_email_service),
) -> BabySettingsResponse:
    """Authenticated parent endpoint to rotate the family's public share_id."""
    record = _get_baby_settings(db, current_parent.baby_id)
    new_share_id = generate_share_id()
    while (
        db.query(BabySettings.id)
        .filter(BabySettings.share_id == new_share_id, BabySettings.id != record.id)
        .first()
        is not None
    ):
        new_share_id = generate_share_id()

    record.share_id = new_share_id
    record.updated_at = utc_now()

    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_response(record, storage, email_service)

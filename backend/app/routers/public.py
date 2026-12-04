from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import BabySettings, WishlistItem, utc_now
from ..schemas import (
    VALID_LANGUAGES,
    PublicBabySettingsResponse,
    PublicWishlistItemResponse,
    PublicWishlistResponse,
    ReserveItemRequest,
)

router = APIRouter(prefix="/api/b", tags=["public"])


def _get_baby_by_share_id(db: Session, share_id: str) -> BabySettings:
    """Resolve a BabySettings row by its public share_id, or raise 404."""
    baby = db.query(BabySettings).filter(BabySettings.share_id == share_id).first()
    if baby is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared wishlist not found.",
        )
    return baby


@router.get("/{share_id}", response_model=PublicWishlistResponse)
def get_public_wishlist(
    share_id: str,
    db: Session = Depends(get_db),
) -> PublicWishlistResponse:
    """Public endpoint returning baby info and wishlist items for a valid share_id."""
    baby = _get_baby_by_share_id(db, share_id)
    items = (
        db.query(WishlistItem)
        .filter(WishlistItem.baby_id == baby.id)
        .order_by(asc(WishlistItem.is_reserved), desc(WishlistItem.created_at))
        .all()
    )
    public_settings = PublicBabySettingsResponse(
        share_id=baby.share_id,
        baby_name=baby.baby_name,
        baby_sex=baby.baby_sex,
        theme=baby.theme,
        language=baby.language if baby.language in VALID_LANGUAGES else "en",
        due_date=baby.due_date,
        welcome_message=baby.welcome_message,
        updated_at=baby.updated_at,
    )
    return PublicWishlistResponse(settings=public_settings, items=items)


@router.post("/{share_id}/items/{item_id}/reserve", response_model=PublicWishlistItemResponse)
def reserve_shared_item(
    share_id: str,
    item_id: int,
    payload: ReserveItemRequest,
    db: Session = Depends(get_db),
) -> WishlistItem:
    """Public endpoint allowing friends & family to reserve an item on a shared wishlist."""
    baby = _get_baby_by_share_id(db, share_id)
    now = utc_now()
    updated_rows = (
        db.query(WishlistItem)
        .filter(
            WishlistItem.id == item_id,
            WishlistItem.baby_id == baby.id,
            WishlistItem.is_reserved.is_(False),
        )
        .update(
            {
                "is_reserved": True,
                "reserved_by": payload.reserved_by,
                "reserved_note": payload.reserved_note,
                "reserved_at": now,
                "updated_at": now,
            },
            synchronize_session=False,
        )
    )
    if updated_rows == 0:
        existing = (
            db.query(WishlistItem)
            .filter(WishlistItem.id == item_id, WishlistItem.baby_id == baby.id)
            .first()
        )
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Wishlist item not found.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This item has already been reserved.",
        )

    db.commit()
    item = (
        db.query(WishlistItem)
        .filter(WishlistItem.id == item_id, WishlistItem.baby_id == baby.id)
        .first()
    )
    return item

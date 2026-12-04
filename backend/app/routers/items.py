from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from ..auth import get_current_parent
from ..database import get_db
from ..models import ParentAccount, WishlistItem, utc_now
from ..schemas import (
    LinkPreviewRequest,
    LinkPreviewResponse,
    UploadedImageResponse,
    WishlistItemCreate,
    WishlistItemResponse,
    WishlistItemUpdate,
)
from ..services.scraper import (
    MAX_IMAGE_BYTES,
    ImageDownloadError,
    URLValidationError,
    download_image,
    extension_for_content_type,
    fetch_article_metadata,
    validate_public_url,
)
from ..services.storage import StorageService, get_storage_service

router = APIRouter(prefix="/api/items", tags=["items"])


async def _persist_item_image(
    *,
    baby_id: int,
    article_url: str,
    image_url: str | None,
    image_storage_key: str | None,
    storage_backend: str | None,
    storage: StorageService,
) -> tuple[str | None, str | None, str]:
    """Resolve and store an item image in S3 or local uploads, returning (url, key, backend)."""
    if image_storage_key and storage_backend in ("s3", "local"):
        if not storage.is_key_owned_by_baby(image_storage_key, storage_backend, baby_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or unauthorized image storage key.",
            )
        expected_url = storage.public_url_for_key(image_storage_key, storage_backend)
        if not expected_url or image_url != expected_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Image URL does not match the uploaded storage key.",
            )
        return expected_url, image_storage_key, storage_backend

    candidate_image_url = image_url.strip() if image_url else None
    if not candidate_image_url:
        metadata = await fetch_article_metadata(article_url)
        candidate_image_url = metadata.get("image_url")

    if not candidate_image_url:
        return None, None, "none"

    try:
        content, content_type, ext = await download_image(candidate_image_url)
    except (URLValidationError, ImageDownloadError):
        # Some storefronts block automated image fetches; keep item creation resilient.
        return None, None, "none"

    stored = storage.save_image(
        content=content,
        content_type=content_type,
        extension=ext,
        baby_id=baby_id,
    )
    return stored.url, stored.key, stored.backend


def _get_baby_item(db: Session, item_id: int, baby_id: int) -> WishlistItem:
    """Fetch a wishlist item scoped to the authenticated parent's baby_id, or raise 404."""
    item = (
        db.query(WishlistItem)
        .filter(WishlistItem.id == item_id, WishlistItem.baby_id == baby_id)
        .first()
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wishlist item not found.")
    return item


@router.get("", response_model=list[WishlistItemResponse])
def list_items(
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
) -> list[WishlistItem]:
    """Authenticated parent endpoint returning wishlist items for the parent's baby."""
    return (
        db.query(WishlistItem)
        .filter(WishlistItem.baby_id == current_parent.baby_id)
        .order_by(asc(WishlistItem.is_reserved), desc(WishlistItem.created_at))
        .all()
    )


@router.post("/preview", response_model=LinkPreviewResponse)
async def preview_link(
    payload: LinkPreviewRequest,
    _parent: ParentAccount = Depends(get_current_parent),
) -> LinkPreviewResponse:
    """Validate an article URL and extract OpenGraph/HTML metadata for quick form filling."""
    try:
        data = await fetch_article_metadata(payload.url)
    except URLValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return LinkPreviewResponse(**data)


@router.post("/upload-image", response_model=UploadedImageResponse)
async def upload_item_image(
    file: UploadFile = File(...),
    current_parent: ParentAccount = Depends(get_current_parent),
    storage: StorageService = Depends(get_storage_service),
) -> UploadedImageResponse:
    """Manual image upload fallback stored in S3 or local uploads/."""
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only image files (JPG, PNG, WebP, GIF, AVIF) are allowed.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image exceeds the 10 MB size limit.",
        )

    ext = extension_for_content_type(content_type, file.filename or "")
    stored = storage.save_image(
        content=content,
        content_type=content_type,
        extension=ext,
        baby_id=current_parent.baby_id,
    )
    return UploadedImageResponse(
        image_url=stored.url,
        image_storage_key=stored.key,
        storage_backend=stored.backend,
    )


@router.post("", response_model=WishlistItemResponse, status_code=status.HTTP_201_CREATED)
async def create_item(
    payload: WishlistItemCreate,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> WishlistItem:
    """Create a wishlist item after validating its link and persisting its image to S3/local."""
    try:
        validated_url = validate_public_url(payload.url)
    except URLValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    stored_url, stored_key, stored_backend = await _persist_item_image(
        baby_id=current_parent.baby_id,
        article_url=validated_url,
        image_url=payload.image_url,
        image_storage_key=payload.image_storage_key,
        storage_backend=payload.storage_backend,
        storage=storage,
    )

    item = WishlistItem(
        baby_id=current_parent.baby_id,
        title=payload.title,
        url=validated_url,
        image_url=stored_url,
        image_storage_key=stored_key,
        storage_backend=stored_backend,
        price=payload.price,
        category=payload.category,
        priority=payload.priority,
        notes=payload.notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{item_id}", response_model=WishlistItemResponse)
async def update_item(
    item_id: int,
    payload: WishlistItemUpdate,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> WishlistItem:
    """Update a wishlist item's details and optionally replace its stored image."""
    item = _get_baby_item(db, item_id, current_parent.baby_id)

    if payload.url is not None:
        try:
            item.url = validate_public_url(payload.url)
        except URLValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if payload.title is not None:
        cleaned_title = payload.title.strip()
        if not cleaned_title:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Title cannot be blank.")
        item.title = cleaned_title

    if payload.category is not None:
        cleaned_cat = payload.category.strip()
        if not cleaned_cat:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category cannot be blank.")
        item.category = cleaned_cat

    if payload.priority is not None:
        item.priority = payload.priority

    if "price" in payload.model_fields_set:
        item.price = payload.price.strip() if payload.price else None

    if "notes" in payload.model_fields_set:
        item.notes = payload.notes.strip() if payload.notes else None

    if payload.replace_image:
        old_key = item.image_storage_key
        old_backend = item.storage_backend
        stored_url, stored_key, stored_backend = await _persist_item_image(
            baby_id=current_parent.baby_id,
            article_url=item.url,
            image_url=payload.image_url,
            image_storage_key=payload.image_storage_key,
            storage_backend=payload.storage_backend,
            storage=storage,
        )
        item.image_url = stored_url
        item.image_storage_key = stored_key
        item.storage_backend = stored_backend
        if old_key and old_key != stored_key:
            storage.delete_image(old_key, old_backend)

    item.updated_at = utc_now()
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: int,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> None:
    """Delete a wishlist item and clean up its stored image."""
    item = _get_baby_item(db, item_id, current_parent.baby_id)

    old_key = item.image_storage_key
    old_backend = item.storage_backend

    db.delete(item)
    db.commit()
    storage.delete_image(old_key, old_backend)


@router.post("/{item_id}/unreserve", response_model=WishlistItemResponse)
def unreserve_item(
    item_id: int,
    current_parent: ParentAccount = Depends(get_current_parent),
    db: Session = Depends(get_db),
) -> WishlistItem:
    """Authenticated parent endpoint to clear an item's reservation."""
    item = _get_baby_item(db, item_id, current_parent.baby_id)

    item.is_reserved = False
    item.reserved_by = None
    item.reserved_note = None
    item.reserved_at = None
    item.updated_at = utc_now()

    db.add(item)
    db.commit()
    db.refresh(item)
    return item

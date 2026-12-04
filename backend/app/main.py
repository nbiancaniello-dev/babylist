from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import UPLOADS_DIR, get_settings
from .database import get_db, init_db
from .routers import auth, items, public, settings as settings_router
from .services.email import EmailService, get_email_service
from .services.storage import StorageService, get_storage_service

app_settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables, default settings row, and local upload folder."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    yield


app = FastAPI(
    title="Baby Wishlist API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origins_list,
    allow_origin_regex=app_settings.cors_origin_regex.strip() or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")

app.include_router(auth.router)
app.include_router(settings_router.router)
app.include_router(items.router)
app.include_router(public.router)


@app.get("/api/health")
def health_check(
    db: Session = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
    email_service: EmailService = Depends(get_email_service),
) -> dict[str, str]:
    """Health check endpoint reporting active image storage and email delivery backends."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable.",
        ) from exc

    return {
        "status": "ok",
        "storage_mode": storage.mode,
        "email_mode": email_service.mode,
    }

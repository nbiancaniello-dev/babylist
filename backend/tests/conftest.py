import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings, get_settings  # noqa: E402
from app.database import get_db, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.email import EmailService, get_email_service  # noqa: E402
from app.services.storage import StorageService, get_storage_service  # noqa: E402


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create an isolated SQLite database and uploads directory per test."""
    db_path = tmp_path / "test_babylist.db"
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.delenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI", raising=False)
    monkeypatch.delenv("AWS_CONTAINER_CREDENTIALS_FULL_URI", raising=False)

    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    init_db(target_engine=engine, target_session_factory=TestingSessionLocal)

    monkeypatch.setattr("app.main.UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(
        "app.main.init_db",
        lambda target_engine=engine, target_session_factory=TestingSessionLocal: init_db(
            target_engine=target_engine,
            target_session_factory=target_session_factory,
        ),
    )

    local_settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{db_path.as_posix()}",
        jwt_secret_key="",
        aws_access_key_id="",
        aws_secret_access_key="",
        aws_use_iam_role=False,
        s3_bucket_name="",
        s3_public_base_url="",
        s3_endpoint_url="",
        ses_from_email="",
        smtp_username="",
        smtp_password="",
        smtp_from_email="",
    )
    storage_service = StorageService(settings=local_settings, uploads_dir=uploads_dir)
    email_service = EmailService(settings=local_settings)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: local_settings
    app.dependency_overrides[get_storage_service] = lambda: storage_service
    app.dependency_overrides[get_email_service] = lambda: email_service

    with TestClient(app) as client:
        yield {
            "client": client,
            "uploads_dir": uploads_dir,
            "storage": storage_service,
            "email": email_service,
            "settings": local_settings,
            "session_factory": TestingSessionLocal,
            "engine": engine,
        }

    app.dependency_overrides.clear()
    engine.dispose()

import asyncio
import smtplib
import socket
from email.message import EmailMessage
from pathlib import Path

import httpx
import pytest
from botocore.exceptions import ClientError
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.auth import get_jwt_secret
from app.config import BASE_DIR, Settings
from app.database import init_db
from app.models import BabySettings, ParentAccount, WishlistItem
from app.services import scraper
from app.services.email import EmailDeliveryError, EmailService
from app.services.storage import StorageService


def test_resolved_database_url_normalization():
    rel_sqlite = Settings(database_url="sqlite:///./babylist.db")
    assert rel_sqlite.resolved_database_url == f"sqlite:///{(BASE_DIR / 'babylist.db').as_posix()}"

    abs_sqlite = Settings(database_url="sqlite:////tmp/custom.db")
    assert abs_sqlite.resolved_database_url == "sqlite:////tmp/custom.db"

    legacy_postgres = Settings(database_url="postgres://user:pass@db:5432/babylist")
    assert legacy_postgres.resolved_database_url == "postgresql+psycopg://user:pass@db:5432/babylist"

    standard_postgres = Settings(database_url="postgresql://user:pass@db:5432/babylist")
    assert standard_postgres.resolved_database_url == "postgresql+psycopg://user:pass@db:5432/babylist"

    explicit_psycopg = Settings(database_url="postgresql+psycopg://user:pass@db:5432/babylist")
    assert explicit_psycopg.resolved_database_url == "postgresql+psycopg://user:pass@db:5432/babylist"


def test_init_db_migrates_legacy_baby_settings_without_language_column(tmp_path: Path):
    db_path = tmp_path / "legacy_babylist.db"
    legacy_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    LegacySessionLocal = sessionmaker(
        bind=legacy_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    try:
        with legacy_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE baby_settings (
                        id INTEGER PRIMARY KEY,
                        baby_name VARCHAR(120) NOT NULL,
                        baby_sex VARCHAR(20) NOT NULL,
                        theme VARCHAR(30) NOT NULL,
                        due_date VARCHAR(40),
                        welcome_message TEXT NOT NULL,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO baby_settings (id, baby_name, baby_sex, theme, due_date, welcome_message)
                    VALUES (1, 'Mateo', 'boy', 'sky', '2027-03-01', 'Legacy welcome')
                    """
                )
            )

        assert "language" not in {
            col["name"] for col in inspect(legacy_engine).get_columns("baby_settings")
        }

        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)
        # Second call verifies idempotency
        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)

        assert "language" in {
            col["name"] for col in inspect(legacy_engine).get_columns("baby_settings")
        }

        with LegacySessionLocal() as db:
            row = db.get(BabySettings, 1)
            assert row is not None
            assert row.baby_name == "Mateo"
            assert row.language == "en"
            assert row.share_id and len(row.share_id) >= 16
    finally:
        legacy_engine.dispose()


def test_init_db_migrates_pre_multi_family_sqlite_schema_idempotently(tmp_path: Path):
    db_path = tmp_path / "legacy_multi_family.db"
    legacy_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    LegacySessionLocal = sessionmaker(
        bind=legacy_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    try:
        with legacy_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE baby_settings (
                        id INTEGER PRIMARY KEY,
                        baby_name VARCHAR(120) NOT NULL,
                        baby_sex VARCHAR(20) NOT NULL,
                        theme VARCHAR(30) NOT NULL,
                        due_date VARCHAR(40),
                        welcome_message TEXT NOT NULL,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TABLE parent_accounts (
                        id INTEGER PRIMARY KEY,
                        email VARCHAR(320) NOT NULL UNIQUE,
                        role VARCHAR(20) NOT NULL DEFAULT 'owner',
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX uq_parent_single_owner "
                    "ON parent_accounts (role) WHERE role = 'owner'"
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TABLE wishlist_items (
                        id INTEGER PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        url VARCHAR(2048) NOT NULL,
                        image_url VARCHAR(2048),
                        image_storage_key VARCHAR(512),
                        storage_backend VARCHAR(20) NOT NULL DEFAULT 'none',
                        price VARCHAR(60),
                        category VARCHAR(80) NOT NULL DEFAULT 'Essentials',
                        priority VARCHAR(20) NOT NULL DEFAULT 'medium',
                        notes TEXT,
                        is_reserved BOOLEAN NOT NULL DEFAULT 0,
                        reserved_by VARCHAR(120),
                        reserved_note TEXT,
                        reserved_at DATETIME,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )

            conn.execute(
                text(
                    """
                    INSERT INTO baby_settings (id, baby_name, baby_sex, theme, due_date, welcome_message)
                    VALUES (1, 'Elena', 'girl', 'blossom', '2027-07-04', 'Legacy family')
                    """
                )
            )
            conn.execute(
                text(
                    "INSERT INTO parent_accounts (id, email, role) VALUES "
                    "(1, 'owner@example.com', 'owner'), "
                    "(2, 'co@example.com', 'co_parent')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO wishlist_items (id, title, url) VALUES "
                    "(1, 'Legacy Bassinet', 'https://shop.example.com/bassinet')"
                )
            )

        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)
        # Second call verifies idempotency
        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)

        inspector = inspect(legacy_engine)
        baby_cols = {c["name"] for c in inspector.get_columns("baby_settings")}
        parent_cols = {c["name"] for c in inspector.get_columns("parent_accounts")}
        item_cols = {c["name"] for c in inspector.get_columns("wishlist_items")}
        assert {"language", "share_id"}.issubset(baby_cols)
        assert "baby_id" in parent_cols
        assert "baby_id" in item_cols

        baby_indexes = {idx["name"] for idx in inspector.get_indexes("baby_settings")}
        parent_indexes = {idx["name"] for idx in inspector.get_indexes("parent_accounts")}
        item_indexes = {idx["name"] for idx in inspector.get_indexes("wishlist_items")}
        assert "ix_baby_settings_share_id" in baby_indexes
        assert "uq_parent_single_owner" not in parent_indexes
        assert "uq_parent_single_owner_per_baby" in parent_indexes
        assert "ix_parent_accounts_baby_id" in parent_indexes
        assert "ix_wishlist_items_baby_id" in item_indexes

        with LegacySessionLocal() as db:
            baby = db.get(BabySettings, 1)
            assert baby is not None
            assert baby.language == "en"
            assert baby.share_id and len(baby.share_id) >= 16
            initial_share_id = baby.share_id

            owner = db.get(ParentAccount, 1)
            co_parent = db.get(ParentAccount, 2)
            item = db.get(WishlistItem, 1)
            assert owner.baby_id == 1
            assert co_parent.baby_id == 1
            assert item.baby_id == 1

            # Confirm second family can also register an 'owner' row after migration
            second_baby = BabySettings(baby_name="Noah")
            db.add(second_baby)
            db.flush()
            db.add(ParentAccount(email="family2@example.com", role="owner", baby_id=second_baby.id))
            db.commit()

        # Re-running init_db preserves existing share_id and rows
        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)
        with LegacySessionLocal() as db:
            assert db.get(BabySettings, 1).share_id == initial_share_id
    finally:
        legacy_engine.dispose()


def test_init_db_backfills_orphaned_rows_when_baby_settings_empty(tmp_path: Path):
    db_path = tmp_path / "legacy_orphans.db"
    legacy_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    LegacySessionLocal = sessionmaker(
        bind=legacy_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    try:
        with legacy_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE baby_settings (
                        id INTEGER PRIMARY KEY,
                        baby_name VARCHAR(120) NOT NULL,
                        baby_sex VARCHAR(20) NOT NULL,
                        theme VARCHAR(30) NOT NULL,
                        due_date VARCHAR(40),
                        welcome_message TEXT NOT NULL,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TABLE parent_accounts (
                        id INTEGER PRIMARY KEY,
                        email VARCHAR(320) NOT NULL UNIQUE,
                        role VARCHAR(20) NOT NULL DEFAULT 'owner',
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TABLE wishlist_items (
                        id INTEGER PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        url VARCHAR(2048) NOT NULL,
                        image_url VARCHAR(2048),
                        image_storage_key VARCHAR(512),
                        storage_backend VARCHAR(20) NOT NULL DEFAULT 'none',
                        price VARCHAR(60),
                        category VARCHAR(80) NOT NULL DEFAULT 'Essentials',
                        priority VARCHAR(20) NOT NULL DEFAULT 'medium',
                        notes TEXT,
                        is_reserved BOOLEAN NOT NULL DEFAULT 0,
                        reserved_by VARCHAR(120),
                        reserved_note TEXT,
                        reserved_at DATETIME,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text("INSERT INTO parent_accounts (id, email, role) VALUES (1, 'orphan@example.com', 'owner')")
            )
            conn.execute(
                text("INSERT INTO wishlist_items (id, title, url) VALUES (1, 'Orphan Item', 'https://example.com/1')")
            )

        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)
        init_db(target_engine=legacy_engine, target_session_factory=LegacySessionLocal)

        with LegacySessionLocal() as db:
            babies = db.query(BabySettings).all()
            assert len(babies) == 1
            assert babies[0].share_id and len(babies[0].share_id) >= 16
            assert db.get(ParentAccount, 1).baby_id == babies[0].id
            assert db.get(WishlistItem, 1).baby_id == babies[0].id
    finally:
        legacy_engine.dispose()


def test_get_jwt_secret_configured_and_generated(tmp_path: Path):
    db_path = tmp_path / "jwt_test.db"
    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        init_db(target_engine=test_engine, target_session_factory=TestSession)
        configured = Settings(jwt_secret_key="explicit-secret-value")
        with TestSession() as db:
            assert get_jwt_secret(db, configured) == "explicit-secret-value"

        # Verify blank jwt_secret_key generates and persists a secret when missing
        with test_engine.begin() as conn:
            conn.execute(text("DELETE FROM app_state WHERE key = 'jwt_secret'"))

        blank = Settings(jwt_secret_key="")
        with TestSession() as db:
            generated = get_jwt_secret(db, blank)
            assert len(generated) >= 32
            assert get_jwt_secret(db, blank) == generated
    finally:
        test_engine.dispose()


def test_scraper_validate_public_url_and_ssrf(monkeypatch):
    with pytest.raises(scraper.URLValidationError):
        scraper.validate_public_url("   ")

    with pytest.raises(scraper.URLValidationError):
        scraper.validate_public_url("ftp://example.com/item")

    with pytest.raises(scraper.URLValidationError):
        scraper.validate_public_url("https:///missing-host")

    for bad_host in (
        "http://localhost/admin",
        "http://127.0.0.1/admin",
        "http://10.0.0.1/internal",
        "http://192.168.1.50/router",
        "http://169.254.169.254/latest/meta-data/",
    ):
        with pytest.raises(scraper.URLValidationError):
            scraper.validate_public_url(bad_host)

    # DNS failure
    def fail_dns(_host, _port):
        raise socket.gaierror("DNS failed")

    monkeypatch.setattr(scraper.socket, "getaddrinfo", fail_dns)
    with pytest.raises(scraper.URLValidationError):
        scraper.validate_public_url("https://nonexistent.example.invalid/item")

    # DNS resolving to private IP
    monkeypatch.setattr(
        scraper.socket,
        "getaddrinfo",
        lambda _host, _port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 0))],
    )
    with pytest.raises(scraper.URLValidationError):
        scraper.validate_public_url("https://rebind.example.com/item")

    # DNS resolving to public IP
    monkeypatch.setattr(
        scraper.socket,
        "getaddrinfo",
        lambda _host, _port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )
    assert scraper.validate_public_url("  https://example.com/product  ") == "https://example.com/product"


def test_scraper_fetch_article_metadata_variants(monkeypatch):
    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)

    json_ld_html = """
    <html>
      <head>
        <script type="application/ld+json">{bad json</script>
        <script type="application/ld+json">
          {
            "@context": "https://schema.org",
            "@graph": [
              {"@type": "WebSite", "url": "https://shop.example.com"},
              {
                "@type": "Product",
                "name": "Convertible Baby High Chair",
                "image": ["https://cdn.example.com/chair-1.jpg"],
                "offers": [{"@type": "Offer", "price": "149.00", "priceCurrency": "EUR"}]
              }
            ]
          }
        </script>
      </head>
      <body></body>
    </html>
    """

    fallback_img_html = """
    <html>
      <head><title>Minimal Store Item</title></head>
      <body>
        <img src="data:image/gif;base64,R0lGOD" />
        <img src="/static/logo.png" />
        <img data-src="/media/blanket.webp" />
      </body>
    </html>
    """

    empty_html = "<html><head></head><body><p>Plain page</p></body></html>"

    responses = {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url):
            outcome = responses[url]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    monkeypatch.setattr(scraper.httpx, "AsyncClient", FakeAsyncClient)

    # 1. JSON-LD extraction
    responses["https://shop.example.com/chair"] = httpx.Response(
        status_code=200,
        headers={"content-type": "text/html"},
        text=json_ld_html,
        request=httpx.Request("GET", "https://shop.example.com/chair"),
    )
    res_ld = asyncio.run(scraper.fetch_article_metadata("https://shop.example.com/chair"))
    assert res_ld["title"] == "Convertible Baby High Chair"
    assert res_ld["image_url"] == "https://cdn.example.com/chair-1.jpg"
    assert res_ld["price"] == "€149.00"

    # 2. Fallback <img> & title tag
    responses["https://shop.example.com/blanket"] = httpx.Response(
        status_code=200,
        headers={"content-type": "text/html"},
        text=fallback_img_html,
        request=httpx.Request("GET", "https://shop.example.com/blanket"),
    )
    res_fb = asyncio.run(scraper.fetch_article_metadata("https://shop.example.com/blanket"))
    assert res_fb["title"] == "Minimal Store Item"
    assert res_fb["image_url"] == "https://shop.example.com/media/blanket.webp"

    # 3. Direct image URL
    responses["https://cdn.example.com/diaper-bag.png"] = httpx.Response(
        status_code=200,
        headers={"content-type": "image/png"},
        content=b"png",
        request=httpx.Request("GET", "https://cdn.example.com/diaper-bag.png"),
    )
    res_img = asyncio.run(scraper.fetch_article_metadata("https://cdn.example.com/diaper-bag.png"))
    assert res_img["reachable"] is True
    assert res_img["title"] == "diaper-bag.png"
    assert res_img["image_url"] == "https://cdn.example.com/diaper-bag.png"

    # 4. Page with no tags gives warning
    responses["https://shop.example.com/empty"] = httpx.Response(
        status_code=200,
        headers={"content-type": "text/html"},
        text=empty_html,
        request=httpx.Request("GET", "https://shop.example.com/empty"),
    )
    res_empty = asyncio.run(scraper.fetch_article_metadata("https://shop.example.com/empty"))
    assert res_empty["reachable"] is True
    assert res_empty["warning"] is not None

    # 5. HTTP 404
    responses["https://shop.example.com/missing"] = httpx.Response(
        status_code=404,
        headers={"content-type": "text/html"},
        text="Not Found",
        request=httpx.Request("GET", "https://shop.example.com/missing"),
    )
    res_404 = asyncio.run(scraper.fetch_article_metadata("https://shop.example.com/missing"))
    assert res_404["reachable"] is False
    assert "404" in res_404["warning"]

    # 6. Network exception
    responses["https://shop.example.com/timeout"] = httpx.ConnectError("timed out")
    res_err = asyncio.run(scraper.fetch_article_metadata("https://shop.example.com/timeout"))
    assert res_err["reachable"] is False
    assert "ConnectError" in res_err["warning"]


def test_scraper_download_image_and_extensions(monkeypatch):
    assert scraper.extension_for_content_type("image/png; charset=utf-8") == ".png"
    assert scraper.extension_for_content_type("application/octet-stream", "https://cdn.example.com/pic.jpeg") == ".jpg"
    assert scraper.extension_for_content_type("application/octet-stream", "https://cdn.example.com/pic.webp") == ".webp"
    assert scraper.extension_for_content_type("application/octet-stream", "https://cdn.example.com/pic") == ".jpg"
    assert scraper._format_price("") == ""
    assert scraper._format_price("$19.99") == "$19.99"
    assert scraper._format_price("25.00", "CHF") == "CHF 25.00"

    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)

    outcomes = {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url):
            outcome = outcomes[url]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    monkeypatch.setattr(scraper.httpx, "AsyncClient", FakeAsyncClient)

    outcomes["https://cdn.example.com/ok.webp"] = httpx.Response(
        status_code=200,
        headers={"content-type": "image/webp"},
        content=b"RIFFwebp",
        request=httpx.Request("GET", "https://cdn.example.com/ok.webp"),
    )
    data, ctype, ext = asyncio.run(scraper.download_image("https://cdn.example.com/ok.webp"))
    assert data == b"RIFFwebp"
    assert ctype == "image/webp"
    assert ext == ".webp"

    outcomes["https://cdn.example.com/err"] = httpx.ConnectError("boom")
    with pytest.raises(scraper.ImageDownloadError):
        asyncio.run(scraper.download_image("https://cdn.example.com/err"))

    outcomes["https://cdn.example.com/403"] = httpx.Response(
        status_code=403,
        headers={"content-type": "text/html"},
        content=b"forbidden",
        request=httpx.Request("GET", "https://cdn.example.com/403"),
    )
    with pytest.raises(scraper.ImageDownloadError):
        asyncio.run(scraper.download_image("https://cdn.example.com/403"))

    outcomes["https://cdn.example.com/html"] = httpx.Response(
        status_code=200,
        headers={"content-type": "text/html"},
        content=b"<html></html>",
        request=httpx.Request("GET", "https://cdn.example.com/html"),
    )
    with pytest.raises(scraper.ImageDownloadError):
        asyncio.run(scraper.download_image("https://cdn.example.com/html"))

    outcomes["https://cdn.example.com/empty"] = httpx.Response(
        status_code=200,
        headers={"content-type": "image/png"},
        content=b"",
        request=httpx.Request("GET", "https://cdn.example.com/empty"),
    )
    with pytest.raises(scraper.ImageDownloadError):
        asyncio.run(scraper.download_image("https://cdn.example.com/empty"))

    outcomes["https://cdn.example.com/big"] = httpx.Response(
        status_code=200,
        headers={"content-type": "image/png"},
        content=b"1234567890",
        request=httpx.Request("GET", "https://cdn.example.com/big"),
    )
    with pytest.raises(scraper.ImageDownloadError):
        asyncio.run(scraper.download_image("https://cdn.example.com/big", max_bytes=5))


def test_storage_service_s3_variants_and_delete_resilience(tmp_path: Path, monkeypatch):
    client_kwargs = []

    class FakeS3Client:
        def put_object(self, **_kwargs):
            pass

        def delete_object(self, **_kwargs):
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "Denied"}}, "DeleteObject")

    def fake_boto(service_name, **kwargs):
        client_kwargs.append((service_name, kwargs))
        return FakeS3Client()

    monkeypatch.setattr("app.services.storage.boto3.client", fake_boto)

    # S3_PUBLIC_BASE_URL (e.g., CloudFront)
    cf_settings = Settings(
        aws_access_key_id="AKIA",
        aws_secret_access_key="SECRET",
        s3_bucket_name="bucket",
        s3_public_base_url="https://d123.cloudfront.net/",
    )
    cf_storage = StorageService(settings=cf_settings, uploads_dir=tmp_path)
    stored_cf = cf_storage.save_image(b"img", "image/png", "png")
    assert stored_cf.url == f"https://d123.cloudfront.net/{stored_cf.key}"

    # S3_ENDPOINT_URL (e.g., MinIO / custom endpoint)
    ep_settings = Settings(
        aws_access_key_id="AKIA",
        aws_secret_access_key="SECRET",
        s3_bucket_name="bucket",
        s3_endpoint_url="http://minio:9000/",
    )
    ep_storage = StorageService(settings=ep_settings, uploads_dir=tmp_path)
    stored_ep = ep_storage.save_image(b"img", "image/jpeg", ".jpg")
    assert stored_ep.url == f"http://minio:9000/bucket/{stored_ep.key}"
    assert client_kwargs[-1][1]["endpoint_url"] == "http://minio:9000/"

    # delete_image swallows ClientError and ignores empty/none backends
    ep_storage.delete_image(stored_ep.key, "s3")
    ep_storage.delete_image(None, "local")
    ep_storage.delete_image("abc.png", "none")


def test_email_service_mode_precedence_and_smtp_settings():
    local_service = EmailService(settings=Settings())
    assert local_service.mode == "local"

    smtp_only_settings = Settings(
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="  parents@gmail.com ",
        smtp_password="abcd efgh ijkl mnop",
        smtp_use_tls=True,
    )
    assert smtp_only_settings.is_smtp_configured is True
    assert smtp_only_settings.is_ses_configured is False
    assert smtp_only_settings.resolved_smtp_password == "abcdefghijklmnop"
    assert smtp_only_settings.resolved_smtp_from_email == "parents@gmail.com"
    assert EmailService(settings=smtp_only_settings).mode == "smtp"

    explicit_from_settings = Settings(
        smtp_username="parents@gmail.com",
        smtp_password="abcd efgh ijkl mnop",
        smtp_from_email="  wishlist@gmail.com ",
    )
    assert explicit_from_settings.resolved_smtp_from_email == "wishlist@gmail.com"

    both_configured_settings = Settings(
        aws_access_key_id="AKIA_TEST",
        aws_secret_access_key="SECRET_TEST",
        ses_from_email="wishlist@example.com",
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="parents@gmail.com",
        smtp_password="abcd efgh ijkl mnop",
    )
    assert EmailService(settings=both_configured_settings).mode == "ses"


def test_email_service_smtp_starttls_and_ssl(monkeypatch):
    import ssl

    smtp_calls = []
    ssl_calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None, context=None, *, store=None):
            self.record = {
                "host": host,
                "port": port,
                "timeout": timeout,
                "context": context,
                "ehlo_count": 0,
                "starttls_count": 0,
                "starttls_context": None,
                "login": None,
                "messages": [],
            }
            store.append(self.record)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            self.record["ehlo_count"] += 1

        def starttls(self, context=None):
            self.record["starttls_count"] += 1
            self.record["starttls_context"] = context

        def login(self, username, password):
            self.record["login"] = (username, password)

        def send_message(self, msg):
            self.record["messages"].append(msg)

    monkeypatch.setattr(
        "app.services.email.smtplib.SMTP",
        lambda host, port, timeout=None: FakeSMTP(host, port, timeout, store=smtp_calls),
    )
    monkeypatch.setattr(
        "app.services.email.smtplib.SMTP_SSL",
        lambda host, port, timeout=None, context=None: FakeSMTP(
            host, port, timeout, context=context, store=ssl_calls
        ),
    )

    # Port 587 STARTTLS
    tls_service = EmailService(
        settings=Settings(
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_username="family@gmail.com",
            smtp_password="abcd efgh ijkl mnop",
            smtp_use_tls=True,
        )
    )
    assert tls_service.mode == "smtp"
    res_tls = tls_service.send_otp_code(
        to_email="coparent@example.com",
        code="482910",
        purpose="login",
        baby_name="Luna",
    )
    assert res_tls.mode == "smtp"
    assert res_tls.dev_code is None
    assert len(smtp_calls) == 1
    assert smtp_calls[0]["host"] == "smtp.gmail.com"
    assert smtp_calls[0]["port"] == 587
    assert smtp_calls[0]["ehlo_count"] == 2
    assert smtp_calls[0]["starttls_count"] == 1
    assert isinstance(smtp_calls[0]["starttls_context"], ssl.SSLContext)
    assert smtp_calls[0]["starttls_context"].verify_mode == ssl.CERT_REQUIRED
    assert smtp_calls[0]["starttls_context"].check_hostname is True
    assert smtp_calls[0]["login"] == ("family@gmail.com", "abcdefghijklmnop")
    assert len(smtp_calls[0]["messages"]) == 1

    sent_msg = smtp_calls[0]["messages"][0]
    assert isinstance(sent_msg, EmailMessage)
    assert sent_msg["To"] == "coparent@example.com"
    assert sent_msg["From"] == "family@gmail.com"
    assert "482910" in sent_msg["Subject"]
    plain_part = sent_msg.get_body(preferencelist=("plain",))
    html_part = sent_msg.get_body(preferencelist=("html",))
    assert plain_part is not None and plain_part.get_content_type() == "text/plain"
    assert html_part is not None and html_part.get_content_type() == "text/html"
    assert "482910" in plain_part.get_content()
    assert "482910" in html_part.get_content()

    # Port 465 SMTP_SSL
    ssl_service = EmailService(
        settings=Settings(
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            smtp_username="family@gmail.com",
            smtp_password="qrst uvwx yzab cdef",
            smtp_use_tls=True,
        )
    )
    res_ssl = ssl_service.send_otp_code(
        to_email="owner@example.com",
        code="739201",
        purpose="register",
        baby_name="Mateo",
    )
    assert res_ssl.mode == "smtp"
    assert res_ssl.dev_code is None
    assert len(ssl_calls) == 1
    assert ssl_calls[0]["host"] == "smtp.gmail.com"
    assert ssl_calls[0]["port"] == 465
    assert ssl_calls[0]["starttls_count"] == 0
    assert isinstance(ssl_calls[0]["context"], ssl.SSLContext)
    assert ssl_calls[0]["context"].verify_mode == ssl.CERT_REQUIRED
    assert ssl_calls[0]["context"].check_hostname is True
    assert ssl_calls[0]["login"] == ("family@gmail.com", "qrstuvwxyzabcdef")
    ssl_msg = ssl_calls[0]["messages"][0]
    assert isinstance(ssl_msg, EmailMessage)
    assert ssl_msg["To"] == "owner@example.com"
    assert "739201" in ssl_msg.get_body(preferencelist=("plain",)).get_content()
    assert "739201" in ssl_msg.get_body(preferencelist=("html",)).get_content()


def test_email_service_smtp_errors_raise_email_delivery_error(monkeypatch):
    class AuthFailSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, _username, _password):
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

    class NetworkFailSMTPSSL:
        def __init__(self, *_args, **_kwargs):
            raise OSError("Network unreachable")

    monkeypatch.setattr("app.services.email.smtplib.SMTP", AuthFailSMTP)
    monkeypatch.setattr("app.services.email.smtplib.SMTP_SSL", NetworkFailSMTPSSL)

    tls_service = EmailService(
        settings=Settings(
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_username="family@gmail.com",
            smtp_password="abcd efgh ijkl mnop",
        )
    )
    with pytest.raises(EmailDeliveryError):
        tls_service.send_otp_code("parent@example.com", "123456", "login", "Baby")

    ssl_service = EmailService(
        settings=Settings(
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            smtp_username="family@gmail.com",
            smtp_password="abcd efgh ijkl mnop",
        )
    )
    with pytest.raises(EmailDeliveryError):
        ssl_service.send_otp_code("parent@example.com", "123456", "login", "Baby")


def test_storage_service_iam_role_mode(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI", raising=False)
    monkeypatch.delenv("AWS_CONTAINER_CREDENTIALS_FULL_URI", raising=False)

    client_kwargs = []

    class FakeS3Client:
        def put_object(self, **_kwargs):
            pass

    def fake_boto(service_name, **kwargs):
        client_kwargs.append((service_name, kwargs))
        return FakeS3Client()

    monkeypatch.setattr("app.services.storage.boto3.client", fake_boto)

    no_creds_settings = Settings(
        aws_access_key_id="",
        aws_secret_access_key="",
        aws_use_iam_role=False,
        s3_bucket_name="bucket",
    )
    assert StorageService(settings=no_creds_settings, uploads_dir=tmp_path).mode == "local"

    flag_settings = Settings(
        aws_access_key_id="",
        aws_secret_access_key="",
        aws_use_iam_role=True,
        aws_region="us-east-2",
        s3_bucket_name="bucket",
    )
    flag_storage = StorageService(settings=flag_settings, uploads_dir=tmp_path)
    assert flag_storage.mode == "s3"
    stored = flag_storage.save_image(b"img", "image/png", ".png")
    assert stored.backend == "s3"
    assert client_kwargs[-1] == ("s3", {"region_name": "us-east-2"})

    monkeypatch.setenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI", "/v2/credentials/ecs-task")
    ecs_env_settings = Settings(
        aws_access_key_id="",
        aws_secret_access_key="",
        aws_use_iam_role=False,
        aws_region="us-east-2",
        s3_bucket_name="bucket",
    )
    ecs_storage = StorageService(settings=ecs_env_settings, uploads_dir=tmp_path)
    assert ecs_storage.mode == "s3"
    ecs_storage.save_image(b"img", "image/png", ".png")
    assert client_kwargs[-1] == ("s3", {"region_name": "us-east-2"})

from collections.abc import Generator
import secrets

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings
from .models import AppState, BabySettings, Base, generate_share_id

settings = get_settings()
db_url = settings.resolved_database_url
is_sqlite = db_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=not is_sqlite,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_baby_settings(target_engine) -> None:
    """Ensure baby_settings has language and unique share_id columns and index."""
    with target_engine.begin() as conn:
        conn_inspector = inspect(conn)
        columns = {col["name"] for col in conn_inspector.get_columns("baby_settings")}
        added_share_id = "share_id" not in columns
        if "language" not in columns:
            conn.execute(
                text("ALTER TABLE baby_settings ADD COLUMN language VARCHAR(10) NOT NULL DEFAULT 'en'")
            )
        if added_share_id:
            conn.execute(text("ALTER TABLE baby_settings ADD COLUMN share_id VARCHAR(64)"))

        rows = conn.execute(
            text("SELECT id FROM baby_settings WHERE share_id IS NULL OR share_id = ''")
        ).fetchall()
        for (row_id,) in rows:
            conn.execute(
                text("UPDATE baby_settings SET share_id = :share_id WHERE id = :id"),
                {"share_id": generate_share_id(), "id": row_id},
            )

        if added_share_id and target_engine.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE baby_settings ALTER COLUMN share_id SET NOT NULL"))

        index_names = {idx["name"] for idx in conn_inspector.get_indexes("baby_settings")}
        if "ix_baby_settings_share_id" not in index_names:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_baby_settings_share_id "
                    "ON baby_settings (share_id)"
                )
            )


def _migrate_multi_family_columns(target_engine, target_session_factory) -> None:
    """Add baby_id scoping columns, backfill orphaned rows, and update owner index."""
    with target_engine.begin() as conn:
        conn_inspector = inspect(conn)
        parent_columns = {col["name"] for col in conn_inspector.get_columns("parent_accounts")}
        item_columns = {col["name"] for col in conn_inspector.get_columns("wishlist_items")}
        added_parent_baby_id = "baby_id" not in parent_columns
        added_item_baby_id = "baby_id" not in item_columns

        if added_parent_baby_id:
            conn.execute(
                text(
                    "ALTER TABLE parent_accounts ADD COLUMN baby_id INTEGER "
                    "REFERENCES baby_settings(id) ON DELETE CASCADE"
                )
            )
        if added_item_baby_id:
            conn.execute(
                text(
                    "ALTER TABLE wishlist_items ADD COLUMN baby_id INTEGER "
                    "REFERENCES baby_settings(id) ON DELETE CASCADE"
                )
            )

    with target_session_factory() as db:
        orphan_parents = db.execute(
            text("SELECT COUNT(*) FROM parent_accounts WHERE baby_id IS NULL")
        ).scalar_one()
        orphan_items = db.execute(
            text("SELECT COUNT(*) FROM wishlist_items WHERE baby_id IS NULL")
        ).scalar_one()

        if orphan_parents > 0 or orphan_items > 0:
            baby = db.query(BabySettings).order_by(BabySettings.id.asc()).first()
            if baby is None:
                baby = BabySettings(share_id=generate_share_id())
                db.add(baby)
                db.flush()

            if orphan_parents > 0:
                db.execute(
                    text("UPDATE parent_accounts SET baby_id = :baby_id WHERE baby_id IS NULL"),
                    {"baby_id": baby.id},
                )
            if orphan_items > 0:
                db.execute(
                    text("UPDATE wishlist_items SET baby_id = :baby_id WHERE baby_id IS NULL"),
                    {"baby_id": baby.id},
                )
            db.commit()

    with target_engine.begin() as conn:
        conn_inspector = inspect(conn)
        if target_engine.dialect.name == "postgresql":
            if added_parent_baby_id:
                conn.execute(text("ALTER TABLE parent_accounts ALTER COLUMN baby_id SET NOT NULL"))
            if added_item_baby_id:
                conn.execute(text("ALTER TABLE wishlist_items ALTER COLUMN baby_id SET NOT NULL"))

        parent_indexes = {idx["name"] for idx in conn_inspector.get_indexes("parent_accounts")}
        if "uq_parent_single_owner" in parent_indexes:
            conn.execute(text("DROP INDEX IF EXISTS uq_parent_single_owner"))
        if "uq_parent_single_owner_per_baby" not in parent_indexes:
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_parent_single_owner_per_baby "
                    "ON parent_accounts (baby_id) WHERE role = 'owner'"
                )
            )
        if "ix_parent_accounts_baby_id" not in parent_indexes:
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_parent_accounts_baby_id "
                    "ON parent_accounts (baby_id)"
                )
            )

        item_indexes = {idx["name"] for idx in conn_inspector.get_indexes("wishlist_items")}
        if "ix_wishlist_items_baby_id" not in item_indexes:
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_wishlist_items_baby_id "
                    "ON wishlist_items (baby_id)"
                )
            )


def init_db(target_engine=engine, target_session_factory=SessionLocal) -> None:
    """Create database tables, run idempotent schema migrations, and ensure jwt_secret exists."""
    Base.metadata.create_all(bind=target_engine)

    _migrate_baby_settings(target_engine)
    _migrate_multi_family_columns(target_engine, target_session_factory)

    with target_session_factory() as db:
        jwt_state = db.get(AppState, "jwt_secret")
        if jwt_state is None or not jwt_state.value:
            try:
                db.add(AppState(key="jwt_secret", value=secrets.token_urlsafe(48)))
                db.commit()
            except IntegrityError:
                db.rollback()

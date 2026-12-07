# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Summary

**Baby Wishlist (`babylist`)** is a multi-family, privacy-first baby registry web app built with **Python 3.12 + FastAPI**, **React 19 + Vite 6**, **PostgreSQL 16** (SQLite fallback), **AWS S3 + CloudFront** (local disk fallback), and **AWS SES / Gmail SMTP** (local dev OTP fallback).

- Product requirements: `AGENTS.md`
- Architecture, ERD, API reference, and UML diagrams: `docs/TECHNICAL_DESIGN.md`
- AWS provisioning & deployment guides: `docs/AWS_SETUP.md`, `docs/AWS_DEPLOY.md`

## Repository Map

```text
babylist/
├── AGENTS.md                   # Core product & stack requirements
├── CLAUDE.md                   # This guide
├── docker-compose.yml          # Postgres 16 + FastAPI backend + React/Nginx frontend
├── amplify.yml                 # AWS Amplify Hosting build spec (appRoot: frontend)
├── .circleci/config.yml        # CI pipeline (backend-tests & frontend-tests, >=80% coverage)
├── docs/
│   ├── TECHNICAL_DESIGN.md     # Full technical design with Mermaid UML diagrams
│   ├── AWS_DEPLOY.md           # Amplify + App Runner + RDS + S3/CloudFront deployment
│   └── AWS_SETUP.md            # S3, CloudFront OAC, IAM policy, SES & Gmail SMTP setup
├── backend/
│   ├── apprunner.yaml          # AWS App Runner build/run config (port 8000)
│   ├── requirements.txt        # FastAPI, SQLAlchemy 2, PyJWT, httpx, bs4, boto3, psycopg, pytest
│   ├── app/
│   │   ├── main.py             # FastAPI app, lifespan init_db(), CORS, /uploads mount, /api/health
│   │   ├── config.py           # Pydantic BaseSettings & AWS/SMTP/DB fallback properties
│   │   ├── database.py         # SQLAlchemy engine/session + idempotent init_db() migrations
│   │   ├── models.py           # BabySettings, WishlistItem, ParentAccount, EmailOtpCode, AppState
│   │   ├── schemas.py          # Pydantic v2 request/response models & validators
│   │   ├── auth.py             # HS256 JWT issuance/verification, HMAC-SHA256 OTP hashing
│   │   ├── routers/
│   │   │   ├── auth.py         # /api/auth/* (status, request-code, verify-code, me, parents CRUD)
│   │   │   ├── settings.py     # /api/settings/* (read, update, regenerate-share-link)
│   │   │   ├── items.py        # /api/items/* (CRUD, /preview, /upload-image, /unreserve)
│   │   │   └── public.py       # /api/b/{share_id} & atomic gift reservation
│   │   └── services/
│   │       ├── email.py        # EmailService (ses -> smtp -> local dev console/banner)
│   │       ├── scraper.py      # SSRF-guarded URL validation, OpenGraph/JSON-LD scraper, image fetch
│   │       └── storage.py      # StorageService (s3 -> local uploads/, baby_id key ownership checks)
│   └── tests/
│       ├── conftest.py         # test_env fixture (isolated temp SQLite + uploads/ + overrides)
│       ├── test_api.py         # API integration & multi-family isolation tests
│       └── test_services.py    # Scraper, storage, email & config unit tests
└── frontend/
    ├── vite.config.js          # Vite proxy (/api, /uploads -> :8000) & Vitest >=80% coverage thresholds
    ├── nginx.conf              # Production SPA routing + /api & /uploads reverse proxy
    └── src/
        ├── App.jsx             # History API router (/, /settings, /b/:shareId), filter & auth state
        ├── api/client.js       # Fetch wrapper, VITE_API_BASE_URL, babylist_parent_token in localStorage
        ├── themes.js           # 5 pastel themes (sage, blossom, sky, lemon, lavender), categories
        ├── i18n/translations.js# Bilingual EN / ES dictionary + TranslationProvider / useTranslation
        ├── styles/index.css    # CSS variables keyed by [data-theme="..."]
        └── components/         # Header, HomePortal, Hero, ItemCard, ReserveModal, SettingsPage,
                                # LoginForm, AddItemForm, ShareLinkButton
```

## Essential Commands

### Docker Compose (Full Stack)
```bash
docker compose up --build
docker compose down          # Preserve postgres_data & backend_uploads volumes
```

### Local Development
- **Backend (Windows PowerShell)**:
  ```powershell
  Set-Location backend
  .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
  ```
- **Backend (macOS / Linux)**:
  ```bash
  cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
  ```
- **Frontend**:
  ```bash
  cd frontend && npm run dev   # http://localhost:5173 (proxies /api & /uploads to :8000)
  ```

### Tests, Coverage (>= 80% Enforced by CircleCI) & Build
- **Backend (Windows PowerShell)**:
  ```powershell
  Set-Location backend
  .\.venv\Scripts\pytest.exe tests -v --cov=app --cov-report=term-missing --cov-fail-under=80
  ```
- **Backend (macOS / Linux)**:
  ```bash
  cd backend && pytest tests -v --cov=app --cov-report=term-missing --cov-fail-under=80
  ```
- **Frontend**:
  ```bash
  cd frontend && npm run test:coverage
  cd frontend && npm run build
  ```

## Architecture & Coding Conventions

### Backend (`backend/app/`)
- **Dependency Injection**: Use FastAPI `Depends` with `get_db`, `get_settings`, `get_storage_service`, `get_email_service`, and `get_current_parent`. Tests override these in `backend/tests/conftest.py` (`test_env`).
- **ORM & Schemas**: Use SQLAlchemy 2.0 `Mapped[]` / `mapped_column()` in `models.py` and Pydantic v2 models in `schemas.py`.
- **No Alembic**: Database schema changes must be implemented as idempotent startup migrations inside `init_db()` (`backend/app/database.py`) that work on both SQLite and PostgreSQL.
- **SSRF Protection**: Always validate user-supplied or redirected external URLs with `validate_public_url()` from `app/services/scraper.py`.
- **Atomic Concurrency**: Use conditional SQL `UPDATE` statements for race-sensitive state changes (OTP `attempts` / `consumed_at` in `routers/auth.py`, and `is_reserved` in `routers/public.py`).

### Frontend (`frontend/src/`)
- **Plain JSX (No TypeScript, No `react-router`)**: Client-side routing lives in `parseLocation()` and `navigate()` inside `src/App.jsx` using the browser History API.
- **API Calls**: Route all HTTP requests through `src/api/client.js`. Authenticated `401` responses automatically clear `babylist_parent_token`.
- **Bilingual Requirement (`en` / `es`)**: Add every user-facing label, error, and status string to **both** `en` and `es` in `src/i18n/translations.js`.
- **Theming**: Keep theme tokens synchronized between `BABY_THEMES` (`src/themes.js`) and `[data-theme="..."]` CSS variables (`src/styles/index.css`). Unauthenticated portal and 404 views stay on `sage`.

## Non-Negotiable Security & Privacy Invariants

1. **Neutral `/` Portal**: `/` must never fetch or expose baby details or wishlist items to unauthenticated visitors.
2. **Search Engine Opt-Out**: `/b/<share_id>` must maintain `<meta name="robots" content="noindex, nofollow">` in `document.head` (and clean it up on navigation).
3. **Strict Multi-Tenant Isolation**: Every `/api/settings`, `/api/items`, and `/api/auth/parents` endpoint must depend on `get_current_parent` and scope every query/mutation to `current_parent.baby_id` (returning `404` for resources belonging to other families). Public reservation must verify the item belongs to the resolved `share_id`.
4. **Co-Parent Role & Immediate Revocation**: Only `role == "owner"` may delete co-parents, and deletion of self, owner, or the last remaining parent is forbidden. Because `get_current_parent()` queries `ParentAccount(email, baby_id)` on every request, removing a co-parent immediately invalidates their JWT.
5. **Storage Key Ownership**: Client-supplied `image_storage_key` values must pass `StorageService.is_key_owned_by_baby()` and match `public_url_for_key()`. Never trust arbitrary storage keys or paths containing `..`.
6. **Zero-Config Local Fallbacks**: Keep SQLite (`babylist.db`), local `backend/uploads/`, auto-generated `jwt_secret` in `app_state`, and local dev OTP mode (`dev_code` banner + stdout log) working when Postgres/AWS/SMTP env vars are unset.
7. **Secrets**: Never commit `.env` or `backend/.env`.

## Known Gotchas

- **SQLite Naive Datetimes**: SQLite strips timezone info from `DateTime(timezone=True)` columns. Normalize timestamps with `_ensure_utc()` before comparing with `utc_now()`.
- **Database URL Normalization**: `Settings.resolved_database_url` rewrites `postgres://` and `postgresql://` to `postgresql+psycopg://` (`psycopg` v3 driver).
- **Gmail SMTP App Passwords**: `Settings.resolved_smtp_password` automatically strips spaces from 16-character Google App Passwords.
- **Image Key Namespacing**: S3 keys use `babylist/items/{baby_id}/{uuid}.{ext}`; local keys use `{baby_id}_{uuid}.{ext}`. Deleting or replacing an item image must clean up the previous key via `StorageService.delete_image()`.
- **Amplify SPA Refresh Routing**: Production AWS Amplify Hosting requires a `200 (Rewrite)` rule to `/index.html` for `/b/<share_id>` and `/settings` direct loads/refreshes (documented in `docs/AWS_DEPLOY.md`).

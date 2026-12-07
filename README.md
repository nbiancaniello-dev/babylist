# Baby Wishlist

A warm, shareable baby wishlist web app built with **Python + FastAPI**, **React + Vite**, **PostgreSQL**, **AWS S3**, and **AWS SES** (with automatic SQLite, local disk, and local dev OTP fallbacks until Docker/PostgreSQL or AWS credentials are configured).

[![CircleCI](https://dl.circleci.com/status-badge/img/gh/nbiancaniello-dev/babylist/tree/main.svg?style=svg)](https://dl.circleci.com/status-badge/redirect/gh/nbiancaniello-dev/babylist/tree/main)


## Features

- **Welcome Portal (`/`)**: Unauthenticated visitors land on a neutral portal with **Create a Baby Wishlist** (`/settings?mode=register`), **Sign In** (`/settings?mode=login`), and an `EN` / `ES` switcher — no baby details or wishlist items are fetched or exposed on `/`. Signed-in parents visiting `/` are automatically redirected to their `/b/<share_id>` page.
- **Multi-Family Isolated Wishlists & Public Share Page (`/b/<share_id>`)**:
  - Each registered family gets an isolated wishlist (`baby_id`) and an unguessable URL-safe `share_id` token (`secrets.token_urlsafe(16)`).
  - Sharing `/b/<share_id>` (`GET /api/b/{share_id}`) displays the unborn baby's name, sex badge (`Baby Boy` / `Niño`, `Baby Girl` / `Niña`, or `Sweet Surprise` / `Sorpresa`), optional due date, welcome message, gifting progress bar, and wishlist items with category/status filters and search. Invalid or rotated `share_id` links render a 404 Not Found screen.
- **Privacy & Cross-Baby Isolation**:
  - **Unguessable `share_id` URLs**: Public access uses random `share_id` tokens rather than sequential IDs or the root `/` path.
  - **Search Engine Opt-Out (`noindex`)**: Rendering `/b/<share_id>` injects `<meta name="robots" content="noindex, nofollow">` into the document `<head>` (and cleans it up on navigation) so private family wishlists are not indexed by search engines.
  - **Strict Cross-Baby Isolation**: All `/api/settings`, `/api/items`, and `/api/auth/parents` endpoints require authentication (`401` when unauthenticated) and scope every read, update, delete, unreserve, and co-parent action to the signed-in parent's `baby_id` (returning `404` for items or parents from other families). Public gift reservations (`POST /api/b/{share_id}/items/{item_id}/reserve`) also verify the item belongs to that `share_id` (`404` otherwise).
- **English (`en`) & Spanish (`es`) Site-Wide Translation**: Parents can switch between **English** and **Español** in **Settings → Baby & Theme**; the selected language persists in the database (`baby_settings.language`) and immediately updates all copy across both Parent Settings and `/b/<share_id>` (including gendered Spanish greetings `¡Bienvenido!` / `¡Bienvenida!`).
- **Guest Gifting / Reservations**: Friends & family on `/b/<share_id>` can open store links directly and reserve items with their name and a personal note (`POST /api/b/{share_id}/items/{item_id}/reserve`) to avoid duplicate gifts.
- **Passwordless Parent Authentication & Co-Parent Invites (`/settings`)**:
  - **Zero required auth `.env` variables**: No static username, password, or manual JWT secret needed. Leave `JWT_SECRET_KEY` blank and the backend automatically generates and persists a secure secret in the database (`app_state`).
  - **Multi-Family Registration**: Any new family can create an independent wishlist by entering an unregistered email and verifying a 6-digit one-time code (`POST /api/auth/request-code` with `mode="register"` + `POST /api/auth/verify-code`) to become the `owner` of a new `baby_id` and `share_id` (duplicate registration of an existing parent email returns `409`).
  - **Passwordless Login**: Registered parents sign in anytime with their email and a 6-digit OTP code (`mode="login"`, 10-minute expiry, max 5 incorrect attempts before requiring a new code) to receive a Bearer JWT session bound to their `baby_id`.
  - **Email OTP Delivery (`ses` / `smtp` / `local`)**: Automatically uses **AWS SES** when SES keys are configured, **Gmail / SMTP** when `SES_FROM_EMAIL` is blank and `SMTP_USERNAME` + `SMTP_PASSWORD` are set, or falls back to **Local Dev Mode** (printing codes in `[BabyList Dev Email]` logs and showing an in-app **Local Dev Mode** banner with a one-click **Fill code** button).
  - **Co-Parent Invites**: Signed-in parents can invite or remove co-parents for their own family from the **Parents & Access** tab in Settings (`POST /api/auth/parents` / `DELETE /api/auth/parents/{id}`). Invited co-parents can immediately sign in via Email + 6-digit OTP, and removing a co-parent immediately invalidates their JWT.
- **Share Link Management, Baby Profile & Wishlist Management (`/settings`)**:
  - **Share & Regenerate Link**: Copy the family's `/b/<share_id>` URL from the Settings share card or header, preview the public page, or click **Regenerate Link** (`POST /api/settings/regenerate-share-link`) to issue a new `share_id` — immediately returning `404` for the old `/b/<old_share_id>` URL while keeping all baby settings and existing items intact.
  - Customize baby's name, sex, expected due date, welcome message, language (`en` / `es`), and choose from 5 curated pastel themes (**Neutral Sage**, **Soft Blossom**, **Sky Blue**, **Sunny Lemon**, **Lavender Dream**) with live preview.
  - Add wishlist items by pasting a product URL: validates the link, fetches OpenGraph/HTML details (`title`, `price`, `image`), and stores the image in **AWS S3** (or local uploads storage when S3 keys aren't set). Includes a manual image upload fallback for stores that block automated scraping.
  - Unreserve or delete items cleanly (automatically removes stored images from S3/local disk).

## Quick Start (Docker Compose + PostgreSQL)

Run the full stack (**PostgreSQL 16**, **FastAPI backend**, and **React + Nginx frontend**) with a single command — no `.env` file is required to get started:

```bash
docker compose up --build
```

- **App URL**: http://localhost:5173 (Nginx serves the React SPA and proxies `/api/*` and `/uploads/*` to `backend:8000`)
- **Backend API docs**: http://localhost:8000/docs
- **Health check**: http://localhost:5173/api/health
- **Optional configuration**: Copy `.env.example` to `.env` in the repository root if you want to customize PostgreSQL credentials, ports, or connect AWS S3 / SES.
- **Stop & clean up**:
  - Stop containers (preserve database & uploaded images): `docker compose down`
  - Stop and remove volumes: `docker compose down -v`

## Quick Start (Local Development)

### 1. Backend (FastAPI)

In Windows PowerShell:

```powershell
Set-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Or on macOS/Linux:

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

- API docs: http://127.0.0.1:8000/docs
- **Create your family wishlist**: No `.env` credentials are required. Open `/` (or `/settings?mode=register`) in the frontend, enter your email address, and use the 6-digit code displayed in the in-app **Local Dev Mode** banner (or backend terminal log) to create a wishlist and receive your private `/b/<share_id>` URL.

### 2. Frontend (React + Vite)

In a second terminal:

```powershell
Set-Location frontend
npm run dev
```

- App URL: http://localhost:5173
- Vite proxies `/api/*` and `/uploads/*` to `http://127.0.0.1:8000`.

## Running Tests, Coverage (>= 80%) & Frontend Build

### Backend Tests + Coverage

In Windows PowerShell:

```powershell
Set-Location backend
.\.venv\Scripts\pytest.exe tests -v --cov=app --cov-report=term-missing --cov-fail-under=80
```

On macOS/Linux:

```bash
cd backend
pytest tests -v --cov=app --cov-report=term-missing --cov-fail-under=80
```

### Frontend Tests + Coverage & Production Build

```bash
cd frontend
npm run test:coverage
npm run build
```

### CircleCI

[`.circleci/config.yml`](.circleci/config.yml) runs `backend-tests` (`cimg/python:3.12`) and `frontend-tests` (`cimg/node:lts`) in parallel on every push, enforcing the **>= 80%** test coverage threshold on both suites, uploading JUnit/coverage reports, and verifying `npm run build`.

## Connecting AWS S3, AWS SES, Gmail SMTP & Deploying 100% on AWS

- **100% AWS Deployment (Amplify + App Runner + RDS + S3/CloudFront)**: Follow **[`docs/AWS_DEPLOY.md`](docs/AWS_DEPLOY.md)** for step-by-step instructions using [`amplify.yml`](amplify.yml) and [`backend/apprunner.yaml`](backend/apprunner.yaml).
- **AWS S3, CloudFront, IAM & Gmail SMTP Setup**: See **[`docs/AWS_SETUP.md`](docs/AWS_SETUP.md)** for S3 bucket policies / CloudFront OAC, SES domain/email verification, **Gmail SMTP Setup (No Domain Required)**, the exact least-privilege IAM policy JSON, and verification steps.

### Gmail SMTP Setup (No Domain Required)

To send real 6-digit OTP emails through Gmail without setting up an AWS SES domain (see **[`docs/AWS_SETUP.md#gmail-smtp-setup-no-domain-required`](docs/AWS_SETUP.md#gmail-smtp-setup-no-domain-required)**):

1. Turn on **2-Step Verification** in your Google Account → **Security** → **App passwords** and generate a 16-character App Password.
2. Add your Gmail credentials in root `.env` (leave `SES_FROM_EMAIL` blank; spaces in the 16-character App Password are stripped automatically):

```env
SES_FROM_EMAIL=
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USERNAME=your.name@gmail.com
SMTP_PASSWORD=xxxx xxxx xxxx xxxx
```

3. Run `docker compose up -d` and verify `/api/health` shows `"email_mode": "smtp"`.

### AWS S3, SES & External PostgreSQL / RDS

Quick reference for the AWS environment variables (in root `.env` for Docker Compose or `backend/.env` for local dev):

```env
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_REGION=us-east-1
S3_BUCKET_NAME=your-babylist-bucket
# Optional (e.g., CloudFront distribution URL or S3-compatible endpoint):
S3_PUBLIC_BASE_URL=
S3_ENDPOINT_URL=
# Optional (leave blank for local dev OTP mode):
SES_FROM_EMAIL=wishlist@yourdomain.com
```

For an external PostgreSQL / AWS RDS database outside Docker Compose, set `DATABASE_URL` in `backend/.env`:

```env
DATABASE_URL=postgresql+psycopg://user:password@your-rds-endpoint:5432/babylist
```

# Technical Design Document — Baby Wishlist (`babylist`)

## 1. Overview & Goals

**Baby Wishlist** (`babylist`) is a multi-family, privacy-first baby registry web application built with **Python 3.12 + FastAPI**, **React 19 + Vite 6**, **PostgreSQL 16** (with SQLite fallback), **AWS S3 + CloudFront** (with local disk fallback), and **AWS SES / Gmail SMTP** (with local dev OTP fallback).

### Core Architectural Goals

- **Zero-Friction Local & Cloud Portability**: Runs out of the box locally with zero required `.env` secrets (SQLite `backend/babylist.db`, local `backend/uploads/`, auto-generated JWT secret in `app_state`, and in-app Local Dev Mode OTP banner) while seamlessly switching to PostgreSQL/RDS, S3/CloudFront, and SES/SMTP when configured.
- **Multi-Family Isolation & Privacy**:
  - Neutral root portal (`/`) exposes no baby data or wishlist items to unauthenticated visitors.
  - Each family receives an isolated `baby_id` tenant and an unguessable 128-bit URL-safe `share_id` (`secrets.token_urlsafe(16)`) served at `/b/<share_id>`.
  - Public `/b/<share_id>` routes dynamically inject `<meta name="robots" content="noindex, nofollow">` to opt out of search engine indexing, and `share_id` can be rotated at any time.
- **Passwordless Authentication & Co-Parenting**:
  - Email + 6-digit OTP verification creates a family (`owner` role) or signs in existing parents (`owner` / `co_parent`) with an HS256 Bearer JWT scoped to `(sub, baby_id)`.
- **Resilient Storefront Scraping & Image Persistence**:
  - Validates public HTTP(S) URLs against SSRF, extracts OpenGraph/Twitter/JSON-LD metadata (`title`, `price`, `image_url`, `description`), downloads and persists images in AWS S3 or local storage, and provides a manual multipart image upload fallback (`<= 10 MB`).
- **Guest Gifting & Personalization**:
  - Friends and family reserve items atomically on `/b/<share_id>` without authentication.
  - Parents customize baby details, choose from 5 pastel themes (`sage`, `blossom`, `sky`, `lemon`, `lavender`), and switch between **English (`en`)** and **Spanish (`es`)**.

---

## 2. System Architecture

The system follows a layered client-server architecture separating the React SPA, FastAPI REST API routers, domain/infrastructure services, and pluggable persistence/delivery backends.

```mermaid
flowchart TB
    subgraph Client["Client Tier"]
        Browser["User Browser (Parents & Guests)"]
        SPA["React 19 + Vite 6 SPA (Amplify / Nginx / Vite Dev)"]
        Browser --> SPA
    end

    subgraph API["API Tier — FastAPI (backend/app/main.py)"]
        CORS["CORSMiddleware"]
        Health["GET /api/health"]
        StaticUploads["StaticFiles Mount (/uploads)"]
        AuthRouter["Auth Router (/api/auth)"]
        SettingsRouter["Settings Router (/api/settings)"]
        ItemsRouter["Items Router (/api/items)"]
        PublicRouter["Public Router (/api/b)"]
        SPA -->|"HTTP / JSON + Bearer JWT"| CORS
        CORS --> Health
        CORS --> AuthRouter
        CORS --> SettingsRouter
        CORS --> ItemsRouter
        CORS --> PublicRouter
        SPA -->|"GET /uploads/*"| StaticUploads
    end

    subgraph Services["Service & Security Layer"]
        AuthMod["auth.py (HS256 JWT + HMAC-SHA256 OTP)"]
        Scraper["services/scraper.py (SSRF Guard + httpx + BeautifulSoup4)"]
        Storage["services/storage.py (StorageService: S3 / Local)"]
        Email["services/email.py (EmailService: SES / SMTP / Local)"]
        AuthRouter --> AuthMod
        AuthRouter --> Email
        SettingsRouter --> AuthMod
        ItemsRouter --> AuthMod
        ItemsRouter --> Scraper
        ItemsRouter --> Storage
    end

    subgraph Data["Data & External Tier"]
        DB[("PostgreSQL 16 (RDS / Docker) or SQLite (babylist.db)")]
        S3["AWS S3 (+ CloudFront OAC) or Local backend/uploads/"]
        MailProvider["AWS SES or Gmail SMTP"]
        Storefronts["External Storefront URLs"]

        AuthRouter --> DB
        SettingsRouter --> DB
        PublicRouter --> DB
        ItemsRouter --> DB
        Health --> DB
        Storage --> S3
        StaticUploads -.->|"Local fallback"| S3
        Email --> MailProvider
        Scraper -->|"Public HTTPS/HTTP"| Storefronts
    end
```

---

## 3. Domain Model & Service Classes

```mermaid
classDiagram
    class BabySettings {
        +int id
        +str share_id
        +str baby_name
        +str baby_sex
        +str theme
        +str language
        +Optional~str~ due_date
        +str welcome_message
        +datetime updated_at
    }

    class ParentAccount {
        +int id
        +int baby_id
        +str email
        +str role
        +datetime created_at
    }

    class WishlistItem {
        +int id
        +int baby_id
        +str title
        +str url
        +Optional~str~ image_url
        +Optional~str~ image_storage_key
        +str storage_backend
        +Optional~str~ price
        +str category
        +str priority
        +Optional~str~ notes
        +bool is_reserved
        +Optional~str~ reserved_by
        +Optional~str~ reserved_note
        +Optional~datetime~ reserved_at
        +datetime created_at
        +datetime updated_at
    }

    class EmailOtpCode {
        +int id
        +str email
        +str code_hash
        +str purpose
        +datetime expires_at
        +int attempts
        +Optional~datetime~ consumed_at
        +datetime created_at
    }

    class AppState {
        +str key
        +str value
    }

    class Settings {
        +str database_url
        +str jwt_secret_key
        +int jwt_expire_hours
        +str s3_bucket_name
        +str ses_from_email
        +str smtp_host
        +resolved_database_url() str
        +has_aws_credentials() bool
        +is_s3_configured() bool
        +is_ses_configured() bool
        +is_smtp_configured() bool
    }

    class StorageService {
        +Settings settings
        +Path uploads_dir
        +mode() str
        +save_image(content, content_type, extension, baby_id) StoredImage
        +delete_image(key, backend) None
        +public_url_for_key(key, backend) Optional~str~
        +is_key_owned_by_baby(key, backend, baby_id) bool
    }

    class StoredImage {
        +str url
        +str key
        +str backend
    }

    class EmailService {
        +Settings settings
        +mode() EmailMode
        +send_otp_code(to_email, code, purpose, baby_name) EmailDeliveryResult
    }

    class EmailDeliveryResult {
        +EmailMode mode
        +Optional~str~ dev_code
    }

    BabySettings "1" --> "1..*" ParentAccount : owns (baby_id)
    BabySettings "1" --> "0..*" WishlistItem : contains (baby_id)
    StorageService --> Settings : reads
    EmailService --> Settings : reads
    StorageService ..> StoredImage : returns
    EmailService ..> EmailDeliveryResult : returns
```

### Key Domain Constraints

- **`BabySettings.baby_sex`**: `"boy" | "girl" | "surprise"` (validated via Pydantic `VALID_SEXES`).
- **`BabySettings.theme`**: `"sage" | "blossom" | "sky" | "lemon" | "lavender"` (`VALID_THEMES`).
- **`BabySettings.language`**: `"en" | "es"` (`VALID_LANGUAGES`).
- **`WishlistItem.priority`**: `"must_have" | "medium" | "nice_to_have"` (`VALID_PRIORITIES`).
- **`WishlistItem.storage_backend`**: `"s3" | "local" | "none"`.
- **`ParentAccount.role`**: `"owner" | "co_parent"`.
- **`EmailOtpCode.purpose`**: `"register" | "login"`.

---

## 4. Database Schema & Migrations

### Entity-Relationship Diagram

```mermaid
erDiagram
    baby_settings ||--|{ parent_accounts : "has (ON DELETE CASCADE)"
    baby_settings ||--o{ wishlist_items : "has (ON DELETE CASCADE)"

    baby_settings {
        INTEGER id PK
        VARCHAR_64 share_id UK
        VARCHAR_120 baby_name
        VARCHAR_20 baby_sex
        VARCHAR_30 theme
        VARCHAR_10 language
        VARCHAR_40 due_date "nullable"
        TEXT welcome_message
        TIMESTAMPTZ updated_at
    }

    parent_accounts {
        INTEGER id PK
        INTEGER baby_id FK "indexed"
        VARCHAR_320 email UK
        VARCHAR_20 role "owner | co_parent"
        TIMESTAMPTZ created_at
    }

    wishlist_items {
        INTEGER id PK
        INTEGER baby_id FK "indexed"
        VARCHAR_255 title
        VARCHAR_2048 url
        VARCHAR_2048 image_url "nullable"
        VARCHAR_512 image_storage_key "nullable"
        VARCHAR_20 storage_backend "s3 | local | none"
        VARCHAR_60 price "nullable"
        VARCHAR_80 category
        VARCHAR_20 priority
        TEXT notes "nullable"
        BOOLEAN is_reserved
        VARCHAR_120 reserved_by "nullable"
        TEXT reserved_note "nullable"
        TIMESTAMPTZ reserved_at "nullable"
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    email_otp_codes {
        INTEGER id PK
        VARCHAR_320 email "indexed"
        VARCHAR_128 code_hash
        VARCHAR_20 purpose "register | login"
        TIMESTAMPTZ expires_at
        INTEGER attempts
        TIMESTAMPTZ consumed_at "nullable"
        TIMESTAMPTZ created_at
    }

    app_state {
        VARCHAR_100 key PK
        TEXT value
    }
```

### Indexes & Integrity Rules

| Table | Index / Constraint | Definition | Purpose |
| :--- | :--- | :--- | :--- |
| `baby_settings` | `ix_baby_settings_share_id` | `UNIQUE (share_id)` | Fast public lookup and uniqueness of share tokens |
| `parent_accounts` | `ix_parent_accounts_email` | `UNIQUE (email)` | Each email belongs to at most one family wishlist |
| `parent_accounts` | `ix_parent_accounts_baby_id` | `INDEX (baby_id)` | Family parent listing queries |
| `parent_accounts` | `uq_parent_single_owner_per_baby` | `UNIQUE (baby_id) WHERE role = 'owner'` | Enforces exactly one primary owner per family |
| `wishlist_items` | `ix_wishlist_items_baby_id` | `INDEX (baby_id)` | Tenant-scoped item queries |
| `email_otp_codes` | `ix_email_otp_codes_email` | `INDEX (email)` | Fast lookup of active OTPs by normalized email |

### Schema Initialization & Startup Migrations

The project does **not** use Alembic. Instead, FastAPI's `lifespan` hook (`backend/app/main.py`) invokes `init_db()` (`backend/app/database.py`) on startup:

1. `Base.metadata.create_all(bind=target_engine)` creates any missing tables.
2. `_migrate_baby_settings()` ensures `language` and `share_id` columns exist, backfills empty `share_id` values with `generate_share_id()`, enforces `NOT NULL` on PostgreSQL, and creates `ix_baby_settings_share_id`.
3. `_migrate_multi_family_columns()` ensures `baby_id` exists on `parent_accounts` and `wishlist_items` (referencing `baby_settings(id) ON DELETE CASCADE`), backfills orphaned rows into a default `BabySettings` row if needed, drops the legacy single-tenant `uq_parent_single_owner` index, and creates `uq_parent_single_owner_per_baby` and `baby_id` indexes.
4. Ensures `app_state` contains `"jwt_secret"` (auto-generated via `secrets.token_urlsafe(48)` if absent).

> **SQLite Datetime Note**: SQLite drops timezone offsets when storing `DateTime(timezone=True)` values. `backend/app/routers/auth.py` normalizes naive datetimes with `_ensure_utc()` before comparing against `utc_now()`.

---

## 5. Core Workflows (Sequence Diagrams)

### 5.1 Passwordless Family Registration & Login (OTP → JWT)

```mermaid
sequenceDiagram
    actor Parent
    participant UI as "LoginForm.jsx"
    participant Auth as "auth.py (/api/auth)"
    participant DB as "Database"
    participant EmailSvc as "EmailService"

    Parent->>UI: Enter email + choose register/login
    UI->>Auth: POST /api/auth/request-code {email, mode}
    Auth->>DB: Query ParentAccount by normalized email
    alt mode == "register" and parent exists
        Auth-->>UI: 409 Conflict ("already registered")
    else mode == "login" and parent not found
        Auth-->>UI: 404 Not Found ("not registered")
    else Valid request
        Auth->>DB: Mark prior unconsumed EmailOtpCode rows consumed
        Auth->>Auth: generate_otp_code() + HMAC-SHA256 hash(email:code, jwt_secret)
        Auth->>DB: Insert EmailOtpCode (expires_at = now + 600s, attempts = 0)
        Auth->>EmailSvc: send_otp_code(email, code, mode, baby_name)
        alt Delivery fails (SES / SMTP error)
            EmailSvc-->>Auth: EmailDeliveryError / BotoCoreError
            Auth->>DB: rollback()
            Auth-->>UI: 502 Bad Gateway
        else Delivery succeeds
            EmailSvc-->>Auth: EmailDeliveryResult(mode, dev_code?)
            Auth->>DB: commit()
            Auth-->>UI: 200 RequestCodeResponse (+ dev_code in local mode)
        end
    end

    Parent->>UI: Enter 6-digit OTP code
    UI->>Auth: POST /api/auth/verify-code {email, code}
    Auth->>DB: Fetch latest unconsumed EmailOtpCode for email
    Auth->>Auth: Check expiry, attempts < 5, hmac.compare_digest()
    alt Invalid code
        Auth->>DB: Increment attempts (+1)
        Auth-->>UI: 400 Bad Request
    else Valid code
        Auth->>DB: Atomic UPDATE EmailOtpCode SET consumed_at=now WHERE id=? AND consumed_at IS NULL AND attempts < 5
        alt mode == "register"
            Auth->>DB: Insert BabySettings(share_id) + ParentAccount(role="owner", baby_id)
        else mode == "login"
            Auth->>DB: Load ParentAccount + BabySettings
        end
        Auth->>Auth: create_access_token(email, baby_id, jwt_secret, jwt_expire_hours)
        Auth-->>UI: 200 TokenResponse {access_token, email, role, baby_id, share_id}
        UI->>UI: Store JWT in localStorage ("babylist_parent_token")
    end
```

### 5.2 Add Wishlist Item (Link Preview, Scraping & S3 Persistence)

```mermaid
sequenceDiagram
    actor Parent
    participant Form as "AddItemForm.jsx"
    participant Items as "items.py (/api/items)"
    participant Scraper as "scraper.py"
    participant Store as "External Storefront"
    participant Storage as "StorageService (S3/Local)"
    participant DB as "Database"

    Parent->>Form: Paste product URL & click Fetch Preview
    Form->>Items: POST /api/items/preview {url} (Bearer JWT)
    Items->>Scraper: fetch_article_metadata(url)
    Scraper->>Scraper: validate_public_url(url) [SSRF check]
    Scraper->>Store: GET url (httpx, 10s timeout, follow_redirects)
    Scraper->>Scraper: validate_public_url(final_url)
    Scraper->>Scraper: Parse OpenGraph / Twitter / JSON-LD / fallback img
    Scraper-->>Items: Metadata dict (+ warning if unreachable/empty)
    Items-->>Form: 200 LinkPreviewResponse

    opt Storefront blocks scraping — manual photo upload
        Parent->>Form: Select image file (<= 10 MB)
        Form->>Items: POST /api/items/upload-image (multipart/form-data)
        Items->>Storage: save_image(bytes, content_type, ext, baby_id)
        Storage-->>Items: StoredImage(url, key, backend)
        Items-->>Form: 200 UploadedImageResponse
    end

    Parent->>Form: Submit item form
    Form->>Items: POST /api/items {title, url, image_url, image_storage_key, storage_backend, ...}
    Items->>Scraper: validate_public_url(payload.url)
    alt Pre-uploaded image_storage_key provided
        Items->>Storage: is_key_owned_by_baby(key, backend, baby_id) & public_url_for_key()
    else Remote image_url (or scrape metadata image)
        Items->>Scraper: download_image(candidate_url) [SSRF check, <= 10 MB]
        alt Download succeeds
            Scraper-->>Items: (bytes, content_type, ext)
            Items->>Storage: save_image(bytes, content_type, ext, baby_id)
            Storage-->>Items: StoredImage(url, key, backend)
        else Storefront blocks image fetch
            Items->>Items: Fallback to (None, None, "none")
        end
    end
    Items->>DB: Insert WishlistItem(baby_id, ...)
    Items-->>Form: 201 WishlistItemResponse
```

### 5.3 Public Share Page & Atomic Gift Reservation

```mermaid
sequenceDiagram
    actor Guest
    participant SPA as "App.jsx / ReserveModal.jsx"
    participant Public as "public.py (/api/b)"
    participant DB as "Database"

    Guest->>SPA: Open /b/share_id
    SPA->>SPA: Inject robots meta tag (noindex, nofollow)
    SPA->>Public: GET /api/b/{share_id}
    Public->>DB: Lookup BabySettings by share_id
    alt share_id not found or rotated
        Public-->>SPA: 404 Not Found
        SPA-->>Guest: Render Not Found screen + Back Home CTA
    else Valid share_id
        Public->>DB: Query WishlistItem WHERE baby_id = baby.id ORDER BY is_reserved ASC, created_at DESC
        Public-->>SPA: 200 PublicWishlistResponse {settings, items}
        SPA-->>Guest: Render themed Hero + filterable ItemCard grid
    end

    Guest->>SPA: Click Reserve & submit name + optional note
    SPA->>Public: POST /api/b/{share_id}/items/{item_id}/reserve {reserved_by, reserved_note}
    Public->>DB: Lookup BabySettings by share_id
    Public->>DB: Atomic UPDATE wishlist_items SET is_reserved=True, reserved_by=?, reserved_note=?, reserved_at=now WHERE id=? AND baby_id=? AND is_reserved IS FALSE
    alt updated_rows == 0
        Public->>DB: Check if item exists for baby_id
        alt Item missing or belongs to another family
            Public-->>SPA: 404 Not Found
        else Already reserved concurrently
            Public-->>SPA: 409 Conflict
        end
    else updated_rows == 1
        Public->>DB: commit() & return updated WishlistItem
        Public-->>SPA: 200 PublicWishlistItemResponse
        SPA-->>Guest: Update item card state to Reserved
    end
```

---

## 6. Wishlist Item Lifecycle (State Diagram)

```mermaid
stateDiagram-v2
    [*] --> Available : POST /api/items (is_reserved = false)

    Available --> Reserved : POST /api/b/{share_id}/items/{item_id}/reserve (atomic UPDATE)
    Reserved --> Available : POST /api/items/{item_id}/unreserve (parent clears reservation)

    Available --> Available : PUT /api/items/{item_id} (replace_image deletes old key)
    Reserved --> Reserved : PUT /api/items/{item_id} (metadata/image update preserves reservation)

    Available --> Deleted : DELETE /api/items/{item_id} (removes DB row and image)
    Reserved --> Deleted : DELETE /api/items/{item_id} (removes DB row and image)
    Deleted --> [*]
```

---

## 7. REST API Reference

All authenticated routes require `Authorization: Bearer <JWT>` resolved via `get_current_parent()` (`backend/app/auth.py`).

### Health & System

| Method | Path | Auth | Request / Query | Response | Status Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | — | `{"status":"ok","storage_mode","email_mode"}` | `200`, `503` |

### Authentication & Co-Parents (`/api/auth`)

| Method | Path | Auth | Request Body | Response Schema | Status Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/auth/status` | Public | — | `AuthStatusResponse` (`registration_open`, `email_mode`) | `200` |
| `POST` | `/api/auth/request-code` | Public | `RequestCodePayload` (`email`, `mode`: `register \| login`) | `RequestCodeResponse` (`expires_in_seconds=600`, `email_mode`, `dev_code?`) | `200`, `404`, `409`, `422`, `502` |
| `POST` | `/api/auth/verify-code` | Public | `VerifyCodePayload` (`email`, `code`: 6 digits) | `TokenResponse` (`access_token`, `token_type`, `email`, `role`, `baby_id`, `share_id`) | `200`, `400`, `409`, `422` |
| `GET` | `/api/auth/me` | Bearer JWT | — | `ParentMeResponse` (`id`, `email`, `role`, `baby_id`, `share_id`) | `200`, `401`, `404` |
| `GET` | `/api/auth/parents` | Bearer JWT | — | `list[ParentAccountResponse]` | `200`, `401` |
| `POST` | `/api/auth/parents` | Bearer JWT | `AddParentRequest` (`email`) | `ParentAccountResponse` (`role="co_parent"`) | `201`, `401`, `409`, `422` |
| `DELETE` | `/api/auth/parents/{parent_id}` | Owner JWT | — | Empty | `204`, `400`, `401`, `403`, `404` |

### Baby Settings & Share Link (`/api/settings`)

| Method | Path | Auth | Request Body | Response Schema | Status Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/settings` | Bearer JWT | — | `BabySettingsResponse` | `200`, `401`, `404` |
| `PUT` | `/api/settings` | Bearer JWT | `BabySettingsUpdate` (`baby_name`, `baby_sex`, `theme`, `language?`, `due_date?`, `welcome_message`) | `BabySettingsResponse` | `200`, `401`, `404`, `422` |
| `POST` | `/api/settings/regenerate-share-link` | Bearer JWT | — | `BabySettingsResponse` (new `share_id`) | `200`, `401`, `404` |

### Wishlist Items (`/api/items`)

| Method | Path | Auth | Request Body | Response Schema | Status Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/items` | Bearer JWT | — | `list[WishlistItemResponse]` | `200`, `401` |
| `POST` | `/api/items/preview` | Bearer JWT | `LinkPreviewRequest` (`url`) | `LinkPreviewResponse` | `200`, `400`, `401`, `422` |
| `POST` | `/api/items/upload-image` | Bearer JWT | `multipart/form-data` (`file`: `image/*`, `<= 10 MB`) | `UploadedImageResponse` (`image_url`, `image_storage_key`, `storage_backend`) | `200`, `400`, `401` |
| `POST` | `/api/items` | Bearer JWT | `WishlistItemCreate` | `WishlistItemResponse` | `201`, `400`, `401`, `422` |
| `PUT` | `/api/items/{item_id}` | Bearer JWT | `WishlistItemUpdate` (`replace_image: bool`) | `WishlistItemResponse` | `200`, `400`, `401`, `404`, `422` |
| `DELETE` | `/api/items/{item_id}` | Bearer JWT | — | Empty | `204`, `401`, `404` |
| `POST` | `/api/items/{item_id}/unreserve` | Bearer JWT | — | `WishlistItemResponse` | `200`, `401`, `404` |

### Public Shared Wishlist (`/api/b`)

| Method | Path | Auth | Request Body | Response Schema | Status Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/b/{share_id}` | Public | — | `PublicWishlistResponse` (`settings`, `items`) | `200`, `404` |
| `POST` | `/api/b/{share_id}/items/{item_id}/reserve` | Public | `ReserveItemRequest` (`reserved_by`, `reserved_note?`) | `PublicWishlistItemResponse` | `200`, `404`, `409`, `422` |

---

## 8. Frontend Architecture

The frontend (`frontend/src/`) is a **React 19 + Vite 6** single-page application written in standard JSX (no TypeScript, no external router library).

### Client-Side Routing (`App.jsx`)

`parseLocation()` in `frontend/src/App.jsx` resolves routes via the browser History API (`pushState` / `replaceState` / `popstate`):

- `/` (`view: "home"`):
  - Unauthenticated: renders `HomePortal` with **Create a Baby Wishlist** (`/settings?mode=register`), **Parent Sign In** (`/settings?mode=login`), and an `EN` / `ES` switcher. Fetches zero baby or item data.
  - Authenticated: calls `api.getMe()` (if needed) and redirects via `window.history.replaceState` to `/b/<share_id>`.
- `/settings` (`view: "settings"`, optional `?mode=register|login`):
  - Unauthenticated: renders `LoginForm` inside `SettingsPage`.
  - Authenticated: fetches `api.getMe()`, `api.getSettings()`, and `api.getItems()` in parallel; renders tabs for **Baby & Theme**, **Wishlist Items** (with `AddItemForm`), **Share Link** (copy/preview/regenerate), and **Parents & Access** (invite/remove co-parents).
- `/b/<share_id>` (`view: "public-wishlist"`):
  - Fetches `api.getPublicWishlist(shareId)` (plus `api.getMe()` if a token is stored).
  - Injects `<meta name="robots" content="noindex, nofollow">` while active and restores/removes it on unmount.
  - Renders `Hero` (progress bar + `ShareLinkButton`), status/category/search toolbar, `ItemCard` grid, and `ReserveModal` (or a localized 404 screen if `share_id` is invalid/rotated).

### Component Hierarchy

```mermaid
flowchart TB
    App["App.jsx (History Router, Auth & Filter State, TranslationProvider)"]
    Header["Header.jsx (Brand, Wishlist/Settings Nav, Sign Out)"]
    HomePortal["HomePortal.jsx (Neutral Landing + EN/ES Switcher)"]
    Hero["Hero.jsx (Baby Badge, Due Date, Progress Bar)"]
    ShareBtn["ShareLinkButton.jsx (Clipboard Copy)"]
    ItemCard["ItemCard.jsx (Store Link, Badges, Reserve Trigger)"]
    ReserveModal["ReserveModal.jsx (Guest Reservation Dialog)"]
    SettingsPage["SettingsPage.jsx (Baby/Theme, Items, Share, Co-Parents)"]
    LoginForm["LoginForm.jsx (2-Step Email + 6-Digit OTP + Dev Banner)"]
    AddItemForm["AddItemForm.jsx (URL Preview, Manual Upload, Create Item)"]

    App --> Header
    App --> HomePortal
    App --> Hero
    Hero --> ShareBtn
    App --> ItemCard
    App --> ReserveModal
    App --> SettingsPage
    SettingsPage --> LoginForm
    SettingsPage --> AddItemForm
    SettingsPage --> ShareBtn
```

### API Client, Theming & i18n

- **API Client (`frontend/src/api/client.js`)**:
  - `resolveApiBase()` reads `VITE_API_BASE_URL` (empty string in local/Docker so Vite/Nginx relative `/api/*` proxies apply).
  - Stores the Bearer JWT in `localStorage` under `"babylist_parent_token"` and automatically clears it when an authenticated call receives HTTP `401`.
- **Theming (`frontend/src/themes.js`, `frontend/src/styles/index.css`)**:
  - Supports 5 themes (`sage`, `blossom`, `sky`, `lemon`, `lavender`) applied via `document.documentElement.dataset.theme`.
  - Supports instant unsaved live preview (`previewTheme`) inside Settings; portal routes and 404 pages force `"sage"`.
- **Bilingual i18n (`frontend/src/i18n/translations.js`)**:
  - `TranslationProvider`, `useTranslation()`, and `createTranslator()` provide full **English (`en`)** and **Spanish (`es`)** translations across both public wishlists and parent settings, including gendered Spanish hero greetings (`¡Bienvenido, {name}!` / `¡Bienvenida, {name}!`).

---

## 9. Security, Privacy & Multi-Tenant Isolation

1. **Unguessable Share Tokens & Rotation**:
   - `share_id` is generated via `secrets.token_urlsafe(16)` (128 bits of entropy).
   - `POST /api/settings/regenerate-share-link` issues a new collision-checked `share_id`, immediately returning `404` for the previous URL.
2. **Search Engine Opt-Out**:
   - Mounting `/b/<share_id>` sets `<meta name="robots" content="noindex, nofollow">` in `document.head`.
3. **Tenant-Scoped Authorization & Immediate Revocation**:
   - JWTs (`HS256`) contain `sub` (lowercased email), `baby_id` (int), `iat`, and `exp`.
   - `get_current_parent()` (`backend/app/auth.py`) re-queries `ParentAccount` matching both `email` and `baby_id` on every protected request. Removing a co-parent (`DELETE /api/auth/parents/{parent_id}`) immediately invalidates their existing JWT.
   - All `/api/settings`, `/api/items`, and `/api/auth/parents` queries filter strictly by `current_parent.baby_id`, returning `404` for items or parents belonging to another family.
   - Public reservation (`POST /api/b/{share_id}/items/{item_id}/reserve`) verifies both `share_id` resolution and `WishlistItem.baby_id == baby.id`.
4. **Role-Based Access Control (`owner` vs `co_parent`)**:
   - Only `owner` may delete `co_parent` accounts; self-deletion, owner deletion, and deletion of the last remaining parent are blocked (`400`/`403`).
5. **SSRF Protection (`backend/app/services/scraper.py`)**:
   - `validate_public_url()` permits only `http://` and `https://` schemes, rejects `localhost` / `localhost.localdomain`, resolves DNS (`socket.getaddrinfo`), and rejects private, loopback, link-local, reserved, multicast, and unspecified IP addresses.
   - Both `fetch_article_metadata()` and `download_image()` re-validate `response.url` after HTTP redirects.
6. **Upload & Storage Ownership Validation**:
   - Uploads are restricted to `image/*` MIME types and `<= 10 MB` (`MAX_IMAGE_BYTES`).
   - Keys are namespaced per family: `babylist/items/{baby_id}/{uuid}{ext}` (S3) or `{baby_id}_{uuid}{ext}` (local).
   - `StorageService.is_key_owned_by_baby()` rejects path traversal (`..`), verifies family prefix ownership, and `items.py` verifies `image_url == public_url_for_key(...)` before attaching pre-uploaded keys.
7. **OTP Hardening**:
   - 6-digit codes generated with `secrets.randbelow(1_000_000)` are stored as HMAC-SHA256 digests (`email:code` keyed by the JWT secret), never in plaintext.
   - Codes expire after `600` seconds, lock after `5` failed attempts, are verified with constant-time `hmac.compare_digest`, and are consumed atomically via conditional SQL `UPDATE`.

---

## 10. Configuration & Fallback Hierarchy

### Environment Variables (`backend/app/config.py`, `frontend/`, `docker-compose.yml`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./babylist.db` | SQLAlchemy URL (`postgres://` and `postgresql://` auto-normalized to `postgresql+psycopg://`) |
| `JWT_SECRET_KEY` | `""` | HS256 signing key; if blank, auto-generated & persisted in `app_state['jwt_secret']` |
| `JWT_EXPIRE_HOURS` | `168` | JWT lifetime in hours (7 days) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed CORS origins |
| `CORS_ORIGIN_REGEX` | `""` | Optional regex for dynamic origins (e.g., `^https://.*\.amplifyapp\.com$`) |
| `AWS_ACCESS_KEY_ID` | `""` | Explicit IAM access key (optional if using IAM role / ECS creds) |
| `AWS_SECRET_ACCESS_KEY` | `""` | Explicit IAM secret key |
| `AWS_USE_IAM_ROLE` | `false` | Set `true` to use attached IAM instance/task role |
| `AWS_REGION` | `us-east-1` | AWS region for S3 and SES clients |
| `S3_BUCKET_NAME` | `""` | Target S3 bucket; blank enables local disk storage |
| `S3_PUBLIC_BASE_URL` | `""` | Optional CloudFront or CDN base URL for S3 image URLs |
| `S3_ENDPOINT_URL` | `""` | Optional S3-compatible endpoint URL (e.g., MinIO/LocalStack) |
| `SES_FROM_EMAIL` | `""` | Verified SES sender address; takes priority over SMTP when configured |
| `SMTP_HOST` | `smtp.gmail.com` | SMTP server hostname |
| `SMTP_PORT` | `587` | SMTP port (`465` uses `SMTP_SSL`; otherwise `SMTP` + optional `STARTTLS`) |
| `SMTP_USERNAME` | `""` | SMTP login username |
| `SMTP_PASSWORD` | `""` | SMTP password (spaces stripped automatically for Google App Passwords) |
| `SMTP_FROM_EMAIL` | `""` | Optional From header (falls back to `SMTP_USERNAME`) |
| `SMTP_USE_TLS` | `true` | Enable `STARTTLS` on non-465 ports |
| `VITE_API_BASE_URL` | `""` | Frontend build-time API origin (empty uses same-origin `/api` proxy) |

### Backend Auto-Selection Priority

1. **Database**: `DATABASE_URL` (PostgreSQL via `psycopg` v3) → local SQLite (`backend/babylist.db`).
2. **JWT Secret**: `JWT_SECRET_KEY` → persisted random 48-byte URL-safe token in `app_state`.
3. **Image Storage (`StorageService.mode`)**: `"s3"` (requires non-empty `S3_BUCKET_NAME` + explicit AWS keys, `AWS_USE_IAM_ROLE=true`, or `AWS_CONTAINER_CREDENTIALS_*` env vars) → `"local"` (`backend/uploads/` served at `/uploads`).
4. **Email Delivery (`EmailService.mode`)**: `"ses"` (`SES_FROM_EMAIL` + AWS creds) → `"smtp"` (`SMTP_HOST` + `SMTP_USERNAME` + `SMTP_PASSWORD`) → `"local"` (logs `[BabyList Dev Email]` banner to stdout and returns `dev_code` in `/api/auth/request-code` response).

---

## 11. Deployment Architecture & CI/CD

```mermaid
flowchart TB
    subgraph Local["Local Development"]
        ViteDev["Vite Dev Server (:5173, proxies /api & /uploads)"]
        UvicornDev["Uvicorn FastAPI (:8000)"]
        SQLiteDev[("SQLite babylist.db + backend/uploads/")]
        ViteDev --> UvicornDev
        UvicornDev --> SQLiteDev
    end

    subgraph Docker["Docker Compose (docker-compose.yml)"]
        Nginx["frontend: nginx:1.27-alpine (:5173->80)"]
        FastAPIDocker["backend: python:3.12-slim (:8000)"]
        PGDocker[("postgres:16-alpine (postgres_data)")]
        UploadsVol["Volume: backend_uploads (/app/uploads)"]
        Nginx -->|"/api/* & /uploads/*"| FastAPIDocker
        FastAPIDocker --> PGDocker
        FastAPIDocker --> UploadsVol
    end

    subgraph AWS["100% AWS Production (docs/AWS_DEPLOY.md)"]
        Amplify["AWS Amplify Hosting (amplify.yml + 200 SPA Rewrite)"]
        AppRunner["AWS App Runner (backend/apprunner.yaml, port 8000)"]
        RDS[("Amazon RDS PostgreSQL 16 (sslmode=require)")]
        S3CF["Amazon S3 + CloudFront OAC"]
        AWSMail["Gmail SMTP or Amazon SES"]
        Amplify -->|"VITE_API_BASE_URL"| AppRunner
        AppRunner --> RDS
        AppRunner --> S3CF
        AppRunner --> AWSMail
        Amplify -.->|"Public image loads"| S3CF
    end
```

### Continuous Integration (`.circleci/config.yml`)

CircleCI executes two parallel jobs on every push under the `build-and-test` workflow:

- **`backend-tests`** (`cimg/python:3.12`): Installs `backend/requirements.txt` and runs `pytest tests -v --junitxml=../test-results/backend/junit.xml --cov=app --cov-report=term-missing --cov-fail-under=80`. Tests use `backend/tests/conftest.py`'s `test_env` fixture (isolated temp SQLite DB + temp `uploads/` + FastAPI dependency overrides).
- **`frontend-tests`** (`cimg/node:lts`): Runs `npm ci`, `npm run test:coverage` (Vitest + jsdom + `@vitest/coverage-v8` enforcing `>= 80%` lines, statements, and functions in `frontend/vite.config.js`), and verifies the production build via `npm run build`.

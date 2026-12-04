# 100% AWS Deployment Guide (`us-east-2`)

This guide walks you through hosting the entire Baby Wishlist stack on AWS in **`us-east-2` (Ohio)** using:
- **Amazon RDS (PostgreSQL 16)** — database (`db.t4g.micro` Free Tier eligible)
- **AWS App Runner** — FastAPI backend connected directly to GitHub via [`backend/apprunner.yaml`](../backend/apprunner.yaml)
- **AWS Amplify Hosting** — React + Vite frontend connected directly to GitHub via [`amplify.yml`](../amplify.yml)
- **Amazon S3 + CloudFront** — your existing `babylistimages` bucket & CloudFront distribution
- **Gmail SMTP** (or Amazon SES) — 6-digit OTP email delivery

> **Prerequisites**: Push your repository to GitHub (make sure root `.env` and `backend/.env` are **not** committed — they are ignored by `.gitignore`) and verify you already completed S3 + CloudFront + IAM setup from [`docs/AWS_SETUP.md`](AWS_SETUP.md).

---

## Step 1: Create Amazon RDS PostgreSQL (`us-east-2`)

1. In the **AWS Console** (`us-east-2`), search for **RDS** → **Databases → Create database**.
2. Choose **Standard create** → **PostgreSQL** (version **16.x**).
3. Under **Templates**, select **Free tier** (`db.t4g.micro`).
4. Under **Settings**:
   - **DB instance identifier**: `babylist-db`
   - **Master username**: `babylist`
   - **Master password**: choose a strong password (no `@`, `/`, or `:` makes URL-encoding unnecessary; save it).
5. Under **Connectivity**:
   - Select your **Default VPC** and keep **Public access = Yes** (required if connecting App Runner without a custom VPC Connector) **or** set **Public access = No** and add an App Runner VPC Connector later.
   - Under **Additional configuration**, set **Initial database name** to `babylist`.
6. Click **Create database** (~5 minutes).
7. Once status is **Available**, copy the **Endpoint** (e.g., `babylist-db.xxxx.us-east-2.rds.amazonaws.com`).
   - If using **Public access = Yes**, open the attached **VPC security group → Inbound rules** and temporarily/explicitly allow **PostgreSQL (TCP 5432)** (App Runner egress uses AWS IPs unless routed through a VPC Connector + NAT; for tighter network isolation, set **Public access = No** and create an **App Runner VPC Connector** in the same VPC + allow that VPC Connector's security group on RDS port `5432`).
8. Your `DATABASE_URL` string is:
   ```text
   postgresql+psycopg://babylist:YOUR_DB_PASSWORD@babylist-db.xxxx.us-east-2.rds.amazonaws.com:5432/babylist?sslmode=require
   ```

---

## Step 2: Deploy FastAPI Backend on AWS App Runner (`us-east-2`)

1. In the **AWS Console** (`us-east-2`), search for **App Runner** → **Create service**.
2. **Source and deployment**:
   - **Repository type**: **Source code repository**.
   - Click **Add new** to connect GitHub, select your `babylist` repository and branch (e.g., `main`).
   - **Source directory**: set to **`backend`** (important — this tells App Runner to read `backend/apprunner.yaml` and `backend/requirements.txt`).
   - **Deployment trigger**: Automatic (or Manual).
3. **Configure build**:
   - Choose **Use a configuration file** (App Runner automatically picks up `backend/apprunner.yaml`).
4. **Configure service**:
   - **Service name**: `babylist-backend`
   - **Virtual CPU / Memory**: `0.25 vCPU / 0.5 GB` or `1 vCPU / 2 GB`
   - **Environment variables** (add these exact keys):
     - `DATABASE_URL` = `postgresql+psycopg://babylist:YOUR_DB_PASSWORD@babylist-db.xxxx.us-east-2.rds.amazonaws.com:5432/babylist?sslmode=require`
     - `JWT_SECRET_KEY` = *(leave blank to auto-generate in RDS, or set a random 48-char secret)*
     - `JWT_EXPIRE_HOURS` = `168`
     - `CORS_ORIGINS` = `http://localhost:5173`
     - `CORS_ORIGIN_REGEX` = `^https://.*\.amplifyapp\.com$`
     - `AWS_ACCESS_KEY_ID` = *(your `babylist-app` IAM access key)*
     - `AWS_SECRET_ACCESS_KEY` = *(your `babylist-app` IAM secret key)*
     - `AWS_REGION` = `us-east-2`
     - `S3_BUCKET_NAME` = `babylistimages`
     - `S3_PUBLIC_BASE_URL` = `https://YOUR_CLOUDFRONT_ID.cloudfront.net`
     - `S3_ENDPOINT_URL` = *(leave blank)*
     - `SES_FROM_EMAIL` = *(leave blank when using Gmail SMTP)*
     - `SMTP_HOST` = `smtp.gmail.com`
     - `SMTP_PORT` = `587`
     - `SMTP_USERNAME` = `your.name@gmail.com`
     - `SMTP_PASSWORD` = *(your 16-char Google App Password)*
     - `SMTP_USE_TLS` = `true`
   - **Health check**:
     - **Protocol**: `HTTP`
     - **Path**: `/api/health`
     - **Port**: `8000`
   - *(Optional production upgrade)*: Under **Security → Instance role**, you can attach an IAM role with `BabylistS3Policy` instead of setting `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` env vars; note `StorageService` checks `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` in `is_s3_configured`, so keep the IAM keys in env vars unless you customize `config.py`.
5. Click **Create & deploy**. Once healthy, copy the **Default domain** URL (e.g., `https://xxxxxxxxxx.us-east-2.awsapprunner.com`).
6. Test `https://xxxxxxxxxx.us-east-2.awsapprunner.com/api/health` in your browser — it should return:
   ```json
   {"status":"ok","storage_mode":"s3","email_mode":"smtp"}
   ```

---

## Step 3: Deploy React Frontend on AWS Amplify (`us-east-2`)

1. In the **AWS Console** (`us-east-2`), search for **AWS Amplify** → **Create new app**.
2. Choose **GitHub**, authorize AWS Amplify, and select your `babylist` repository + branch (`main`).
3. Check **My app is a monorepo** if prompted, or confirm Amplify detects the root [`amplify.yml`](../amplify.yml) (which targets `appRoot: frontend`).
4. Expand **Advanced settings → Environment variables** and add:
   - `VITE_API_BASE_URL` = `https://xxxxxxxxxx.us-east-2.awsapprunner.com` *(your App Runner URL from Step 2, **without** a trailing slash)*
5. Click **Save and deploy**.
6. **Add SPA Rewrite Rule (Required for `/b/<share_id>` and `/settings`)**:
   - Once created, open **Amplify → Hosting → Rewrites and redirects → Manage redirects** (or **Edit**).
   - Add this rule **at the top** so React Router URLs like `/b/abc123` don't return S3/CloudFront 404s on refresh:
     - **Source address**: `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>`
     - **Target address**: `/index.html`
     - **Type**: `200 (Rewrite)`
   - Click **Save**.
7. *(If you attach a custom domain to Amplify later)*: Add `https://your-custom-domain.com` to `CORS_ORIGINS` on your App Runner backend service and redeploy/apply configuration.

---

## Step 4: Final End-to-End Check on AWS

1. Open your Amplify app URL (`https://main.xxxxxxxx.amplifyapp.com`).
2. Click **Create a Baby Wishlist** (`/settings?mode=register`), enter your email, and verify the 6-digit OTP arrives via Gmail.
3. Customize the baby's name, theme, and language (`English` / `Español`).
4. Add a wishlist item (via link or manual upload) and verify the image URL loads from `https://YOUR_CLOUDFRONT_ID.cloudfront.net/babylist/items/...`.
5. Copy the **Share Link** (`/b/<share_id>`) and open it in an incognito window to verify friends & family can browse and reserve gifts!

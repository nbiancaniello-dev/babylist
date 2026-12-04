# AWS Setup Guide (S3, SES & IAM)

Baby Wishlist automatically runs in **local mode** until AWS credentials are provided:

- **Storage (`storage_mode`)**: `"local"` (saves images to `backend/uploads/` or the Docker `backend_uploads` volume) → automatically switches to `"s3"` when `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `S3_BUCKET_NAME` are all set.
- **Email (`email_mode`)**: `"local"` (logs 6-digit OTP codes to the backend console and shows an in-app `Local Dev Mode` banner via `dev_code`) → automatically switches to `"ses"` (`dev_code: null`) when `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `SES_FROM_EMAIL` are all set, or `"smtp"` (`dev_code: null`) when `SES_FROM_EMAIL` is blank and `SMTP_HOST`, `SMTP_USERNAME`, and `SMTP_PASSWORD` are set (AWS SES takes precedence if both SES and SMTP are configured).

Follow these steps to connect real AWS S3 image storage and either AWS SES or **Gmail / SMTP** OTP email delivery.

---

## 1. AWS S3 Setup (Item Image Storage)

The backend uploads item images using `boto3` (`s3:PutObject`) under the per-baby key prefix:

```text
babylist/items/<baby_id>/<uuid>.<ext>
```

> **Important**: `StorageService.save_image()` intentionally does **not** send an object ACL (`ACL="public-read"`), so it works cleanly with modern S3 buckets where **Object Ownership** is set to **Bucket owner enforced** (ACLs disabled). The IAM/bucket policy wildcard `arn:aws:s3:::YOUR_BUCKET_NAME/babylist/items/*` covers all babies.

### 1.1 Create the S3 Bucket

1. In the **AWS Console** top search bar, search for **`S3`** (not EC2), open **S3 → Buckets**, and select the region you plan to use for `AWS_REGION` (for example, `us-east-1` or `us-east-2`).
2. Click **Create bucket**.
3. Enter a globally unique **Bucket name** (for example, `my-babylist-images-prod`). Save this for `S3_BUCKET_NAME`.
4. Leave **Object Ownership** set to **Bucket owner enforced (recommended)**.
5. Choose how guests' browsers will read uploaded item images (Option A or Option B below):

### Option A: Direct S3 Public Read (Simplest)

1. Under **Block Public Access settings for this bucket**:
   - Uncheck **Block all public access**, then uncheck only:
     - **Block public access to buckets and objects granted through *new* public bucket or access point policies**
     - **Block public and cross-account access to buckets and objects through *any* public bucket or access point policies**
   - Keep the two ACL-blocking checkboxes enabled and confirm the warning.
2. Create the bucket, open **Permissions → Bucket policy → Edit**, and paste (replacing `YOUR_BUCKET_NAME`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadBabylistItemImages",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/babylist/items/*"
    }
  ]
}
```

3. Leave `S3_PUBLIC_BASE_URL` blank. The backend will generate URLs in the form:
   `https://YOUR_BUCKET_NAME.s3.AWS_REGION.amazonaws.com/babylist/items/<baby_id>/<uuid>.<ext>`.

### Option B: CloudFront + Private S3 (Recommended for Production)

1. Keep **Block all public access** enabled (**ON**) on the S3 bucket.
2. In the AWS Console top search bar, search for **CloudFront** → click **Create distribution**.
3. Under **Specify origin**:
   - **Origin type**: select **Amazon S3**.
   - **S3 origin**: click **Browse S3** and pick your bucket (for example, `babylistimages.s3.us-east-2.amazonaws.com`).
   - **Origin path - *optional***: leave **blank** (the backend already includes `babylist/items/...` in the object key).
4. Under **Settings**:
   - Keep **Allow private S3 bucket access to CloudFront - *Recommended*** **checked** (CloudFront automatically configures Origin Access Control and updates your S3 bucket policy for you).
   - Keep **Use recommended origin settings** and **Use recommended cache settings tailored to serving S3 content** selected.
5. On the security/WAF step, choose **Do not enable security protections** (avoids extra monthly WAF charges for a personal wishlist), then review and click **Create distribution**.
6. Wait a couple of minutes for deployment to finish, copy the **Distribution domain name** (for example, `https://d111111abcdef8.cloudfront.net`), and set `S3_PUBLIC_BASE_URL` to that URL (without a trailing slash):

```env
S3_PUBLIC_BASE_URL=https://d111111abcdef8.cloudfront.net
```

### 1.2 Optional: S3 CORS Configuration

The backend downloads/uploads images server-side, so browser CORS on S3 is not required for standard `<img>` rendering. If you ever fetch image URLs directly from browser JavaScript, add the following under **Permissions → Cross-origin resource sharing (CORS)**:

```json
[
  {
    "AllowedHeaders": ["*"],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedOrigins": ["http://localhost:5173", "https://your-domain.com"],
    "ExposeHeaders": [],
    "MaxAgeSeconds": 3600
  }
]
```

> **S3-Compatible Providers (MinIO / LocalStack / Cloudflare R2)**: Set `S3_ENDPOINT_URL` (for example, `http://localhost:9000`). When `S3_ENDPOINT_URL` is set and `S3_PUBLIC_BASE_URL` is blank, the backend builds URLs as `{S3_ENDPOINT_URL}/{S3_BUCKET_NAME}/babylist/items/<uuid>.<ext>`.

---

## 2. AWS SES Setup (Parent OTP Login Emails)

1. Open the **Amazon SES Console** in the **exact same `AWS_REGION`** you will configure in `.env` (for example, `us-east-1`).
2. Go to **Identities → Create identity**:
   - **Domain identity (recommended)**: Verify your domain (e.g., `yourdomain.com`) by adding the generated **DKIM CNAME** records to your DNS provider. Any address on that domain (such as `wishlist@yourdomain.com`) can then be used as `SES_FROM_EMAIL`.
   - **Email address identity (quick test)**: Verify a single email address and click the verification link in your inbox.
3. **SES Sandbox vs. Production Access**:
   - New AWS accounts start in the **SES Sandbox**:
     - You can **only** send OTP emails **to** email addresses that are also verified in SES (and limited to 200 emails/24h).
     - For testing in Sandbox mode, verify both `SES_FROM_EMAIL` and every parent/co-parent email address in **SES → Identities**.
   - For real co-parent invites to arbitrary email addresses, go to **SES → Account dashboard → Request production access** and submit the form.
4. Once `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `SES_FROM_EMAIL` are set:
   - `GET /api/health` reports `"email_mode": "ses"`.
   - `POST /api/auth/request-code` sends real HTML + plain-text 6-digit OTP emails via `ses:SendEmail` and returns `"dev_code": null`.

---

## Gmail SMTP Setup (No Domain Required)

If you don't own a custom domain for AWS SES (or want to send real OTP codes to any parent/co-parent email immediately without waiting for SES Production Access), you can use a standard Gmail account via SMTP:

1. **Create a Google App Password**:
   - Open your Google Account and turn on **2-Step Verification** under **Security**.
   - Go to **Security → App passwords** (under 2-Step Verification) and generate a 16-character App Password (for example, `xxxx xxxx xxxx xxxx`).
2. **Configure root `.env`** (or `backend/.env` for local non-Docker development):
   - Leave `SES_FROM_EMAIL` blank (AWS SES takes precedence over SMTP whenever `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `SES_FROM_EMAIL` are all set).
   - Add your Gmail credentials and keep the Gmail STARTTLS defaults:

```env
SES_FROM_EMAIL=
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USERNAME=your.name@gmail.com
SMTP_PASSWORD=xxxx xxxx xxxx xxxx
# Optional override (defaults to SMTP_USERNAME when blank):
SMTP_FROM_EMAIL=
```

   > Spaces in Google's 16-character App Password (`xxxx xxxx xxxx xxxx`) are automatically stripped by the backend (`Settings.resolved_smtp_password`). For port `465` implicit SSL, set `SMTP_PORT=465` instead.
3. **Start Docker Compose & verify**:
   - Run `docker compose up -d`.
   - Open `http://localhost:5173/api/health` (or `http://127.0.0.1:8000/api/health`) and verify it returns `"email_mode": "smtp"`.
   - Request a verification code on `/settings`: the in-app **Local Dev Mode** banner disappears (`"dev_code": null`), `LoginForm` displays **Gmail / SMTP**, `SettingsPage` displays **Gmail / SMTP Email Active**, and the 6-digit code arrives in the recipient's inbox.

---

## 3. IAM User & Least-Privilege Policy

Create a dedicated IAM user for the application rather than using root or admin keys.

1. Open the **AWS IAM Console → Users → Create user**.
2. Name the user `babylist-app` (no AWS Management Console access required) and click **Next**.
3. Select **Attach policies directly → Create policy → JSON**, and paste this least-privilege policy matching the backend's `boto3` calls (`s3:PutObject`, `s3:DeleteObject`, `ses:SendEmail`), replacing `YOUR_BUCKET_NAME`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "BabylistS3ItemImages",
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:DeleteObject"
      ],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/babylist/items/*"
    },
    {
      "Sid": "BabylistSESSendOtpEmail",
      "Effect": "Allow",
      "Action": [
        "ses:SendEmail"
      ],
      "Resource": "*"
    }
  ]
}
```

> Optional hardening: you can scope `ses:SendEmail` from `"*"` to your verified SES identity ARN (`arn:aws:ses:AWS_REGION:AWS_ACCOUNT_ID:identity/YOUR_DOMAIN_OR_EMAIL`).

4. Finish creating the policy (e.g., `BabylistAppPolicy`), attach it to `babylist-app`, and create the user.
5. Open **babylist-app → Security credentials → Access keys → Create access key**.
6. Choose **Application running outside AWS**, create the key, and copy:
   - **Access key ID** → `AWS_ACCESS_KEY_ID`
   - **Secret access key** → `AWS_SECRET_ACCESS_KEY`

---

## 4. Environment Variables

The backend (`backend/app/config.py`) reads these exact AWS environment variables:

| Variable | Required for | Example Value | Notes |
| --- | --- | --- | --- |
| `AWS_ACCESS_KEY_ID` | S3 & SES | `AKIA...` | IAM user access key ID |
| `AWS_SECRET_ACCESS_KEY` | S3 & SES | `wJalrXUtnFEMI/...` | IAM user secret access key |
| `AWS_REGION` | S3 & SES | `us-east-1` | Must match both your S3 bucket region and SES identity region |
| `S3_BUCKET_NAME` | S3 | `my-babylist-images-prod` | Leave blank for local disk storage |
| `S3_PUBLIC_BASE_URL` | Optional (CloudFront/CDN) | `https://d111111abcdef8.cloudfront.net` | Overrides default S3 URL when set |
| `S3_ENDPOINT_URL` | Optional (S3-compatible) | `http://localhost:9000` | Leave blank for standard AWS S3 |
| `SES_FROM_EMAIL` | SES | `wishlist@yourdomain.com` | Verified SES sender; leave blank to use SMTP or local dev OTP mode |
| `SMTP_HOST` | SMTP / Gmail | `smtp.gmail.com` | SMTP server hostname (default: `smtp.gmail.com`) |
| `SMTP_PORT` | SMTP / Gmail | `587` | `587` (STARTTLS) or `465` (SSL) |
| `SMTP_USERNAME` | SMTP / Gmail | `your.name@gmail.com` | Gmail address or SMTP login username |
| `SMTP_PASSWORD` | SMTP / Gmail | `xxxx xxxx xxxx xxxx` | 16-character Google App Password (spaces are stripped automatically) |
| `SMTP_FROM_EMAIL` | Optional (SMTP) | `your.name@gmail.com` | Overrides `From` header; defaults to `SMTP_USERNAME` when blank |
| `SMTP_USE_TLS` | Optional (SMTP) | `true` | Enables STARTTLS on non-465 ports (default: `true`) |

### Option 1: Docker Compose (root `.env`)

Copy `.env.example` to `.env` in the repository root and fill in the AWS section:

```env
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
S3_BUCKET_NAME=my-babylist-images-prod
S3_PUBLIC_BASE_URL=
S3_ENDPOINT_URL=
SES_FROM_EMAIL=wishlist@yourdomain.com
```

Then restart the stack:

```bash
docker compose up --build -d
```

### Option 2: Local Development (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` and fill in the same variables, then restart `uvicorn`.

---

## 5. Verification Checklist

1. **Check `/api/health`**:
   - Open `http://localhost:5173/api/health` (Docker Compose) or `http://127.0.0.1:8000/api/health` (local dev).
   - Confirm the JSON response is:
     ```json
     {
       "status": "ok",
       "storage_mode": "s3",
       "email_mode": "ses"
     }
     ```
2. **Test S3 image storage**:
   - Sign in on `/settings`, add a wishlist item (via product URL or **Upload image**), and confirm:
     - A new object appears in your S3 bucket under `babylist/items/<baby_id>/`.
     - The item's image loads cleanly on the public shared wishlist page (`/b/<share_id>`).
     - Deleting the item from Settings removes the object from S3.
3. **Test SES OTP login**:
   - Sign out and request a login code on `/settings`.
   - Confirm the in-app **Local Dev Mode** banner does **not** appear and the 6-digit verification code arrives in your inbox.

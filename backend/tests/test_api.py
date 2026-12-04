import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import httpx
import jwt
from botocore.exceptions import ClientError
from sqlalchemy.exc import SQLAlchemyError

from app.auth import create_access_token
from app.config import Settings
from app.database import get_db
from app.main import app
from app.models import AppState, EmailOtpCode
from app.services import scraper
from app.services.email import EmailService, get_email_service
from app.services.storage import StorageService


def _authenticate_via_otp(client, email: str, mode: str) -> tuple[dict[str, str], dict]:
    req_resp = client.post(
        "/api/auth/request-code",
        json={"email": email, "mode": mode},
    )
    assert req_resp.status_code == 200
    dev_code = req_resp.json()["dev_code"]
    assert dev_code is not None and len(dev_code) == 6

    verify_resp = client.post(
        "/api/auth/verify-code",
        json={"email": email, "code": dev_code},
    )
    assert verify_resp.status_code == 200
    payload = verify_resp.json()
    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    return headers, payload


def _register_family(client, email: str) -> dict:
    headers, payload = _authenticate_via_otp(client, email=email, mode="register")
    return {
        "headers": headers,
        "token": payload,
        "email": payload["email"],
        "baby_id": payload["baby_id"],
        "share_id": payload["share_id"],
    }


def _login(client, email: str = "parent@example.com") -> dict[str, str]:
    req_resp = client.post(
        "/api/auth/request-code",
        json={"email": email, "mode": "register"},
    )
    if req_resp.status_code == 409:
        headers, _ = _authenticate_via_otp(client, email=email, mode="login")
        return headers

    assert req_resp.status_code == 200
    dev_code = req_resp.json()["dev_code"]
    verify_resp = client.post(
        "/api/auth/verify-code",
        json={"email": email, "code": dev_code},
    )
    assert verify_resp.status_code == 200
    return {"Authorization": f"Bearer {verify_resp.json()['access_token']}"}


def test_health_and_unauthenticated_endpoints_require_auth(test_env):
    client = test_env["client"]

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "storage_mode": "local",
        "email_mode": "local",
    }

    assert client.get("/api/settings").status_code == 401
    assert client.get("/api/items").status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/parents").status_code == 401
    assert client.post("/api/settings/regenerate-share-link").status_code == 401


def test_multi_family_registration_duplicate_conflict_and_protected_routes(test_env):
    client = test_env["client"]
    session_factory = test_env["session_factory"]

    status_before = client.get("/api/auth/status")
    assert status_before.status_code == 200
    assert status_before.json() == {
        "registration_open": True,
        "email_mode": "local",
    }

    login_unknown = client.post(
        "/api/auth/request-code",
        json={"email": "owner@example.com", "mode": "login"},
    )
    assert login_unknown.status_code == 404

    unauth_settings = client.put(
        "/api/settings",
        json={
            "baby_name": "Mateo",
            "baby_sex": "boy",
            "theme": "sky",
            "due_date": "2027-04-12",
            "welcome_message": "Welcome!",
        },
    )
    assert unauth_settings.status_code == 401

    req_a = client.post(
        "/api/auth/request-code",
        json={"email": "OwnerA@Example.com", "mode": "register"},
    )
    assert req_a.status_code == 200
    req_a_data = req_a.json()
    assert req_a_data["email"] == "ownera@example.com"
    assert req_a_data["mode"] == "register"
    assert req_a_data["email_mode"] == "local"
    assert len(req_a_data["dev_code"]) == 6

    verify_a = client.post(
        "/api/auth/verify-code",
        json={"email": "ownera@example.com", "code": req_a_data["dev_code"]},
    )
    assert verify_a.status_code == 200
    token_a = verify_a.json()
    assert token_a["access_token"]
    assert token_a["token_type"] == "bearer"
    assert token_a["email"] == "ownera@example.com"
    assert token_a["role"] == "owner"
    assert isinstance(token_a["baby_id"], int)
    assert len(token_a["share_id"]) >= 16

    with session_factory() as db:
        jwt_secret_row = db.get(AppState, "jwt_secret")
        assert jwt_secret_row is not None
        assert len(jwt_secret_row.value) >= 32

    status_after = client.get("/api/auth/status")
    assert status_after.status_code == 200
    assert status_after.json() == {
        "registration_open": True,
        "email_mode": "local",
    }

    headers_a = {"Authorization": f"Bearer {token_a['access_token']}"}
    me_a = client.get("/api/auth/me", headers=headers_a)
    assert me_a.status_code == 200
    assert me_a.json()["email"] == "ownera@example.com"
    assert me_a.json()["role"] == "owner"
    assert me_a.json()["baby_id"] == token_a["baby_id"]
    assert me_a.json()["share_id"] == token_a["share_id"]

    settings_a = client.get("/api/settings", headers=headers_a)
    assert settings_a.status_code == 200
    assert settings_a.json()["baby_name"] == "Baby"
    assert settings_a.json()["share_id"] == token_a["share_id"]
    assert settings_a.json()["language"] == "en"

    # Family B registers independently and receives distinct baby_id and share_id
    family_b = _register_family(client, email="ownerb@example.com")
    assert family_b["baby_id"] != token_a["baby_id"]
    assert family_b["share_id"] != token_a["share_id"]
    assert len(family_b["share_id"]) >= 16

    # Duplicate registration of an already-registered email returns 409
    dup_register = client.post(
        "/api/auth/request-code",
        json={"email": "ownera@example.com", "mode": "register"},
    )
    assert dup_register.status_code == 409

    unknown_login = client.post(
        "/api/auth/request-code",
        json={"email": "stranger@example.com", "mode": "login"},
    )
    assert unknown_login.status_code == 404


def test_cross_baby_isolation_across_settings_items_parents_and_public_reserve(test_env, monkeypatch):
    client = test_env["client"]
    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)

    async def fake_download_image(_image_url: str, max_bytes: int = 10 * 1024 * 1024):
        return b"\x89PNG\r\n\x1a\npng", "image/png", ".png"

    monkeypatch.setattr("app.routers.items.download_image", fake_download_image)

    family_a = _register_family(client, "alice@example.com")
    family_b = _register_family(client, "bob@example.com")

    # Configure distinct settings & items for each family
    assert (
        client.put(
            "/api/settings",
            headers=family_a["headers"],
            json={
                "baby_name": "Leo",
                "baby_sex": "boy",
                "theme": "sky",
                "language": "en",
                "welcome_message": "Welcome Leo!",
            },
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/settings",
            headers=family_b["headers"],
            json={
                "baby_name": "Sofia",
                "baby_sex": "girl",
                "theme": "blossom",
                "language": "es",
                "welcome_message": "Bienvenida Sofia!",
            },
        ).status_code
        == 200
    )

    item_a_resp = client.post(
        "/api/items",
        headers=family_a["headers"],
        json={
            "title": "Family A Stroller",
            "url": "https://shop.example.com/a-stroller",
            "image_url": "https://cdn.example.com/a.png",
        },
    )
    assert item_a_resp.status_code == 201
    item_a_id = item_a_resp.json()["id"]

    item_b_resp = client.post(
        "/api/items",
        headers=family_b["headers"],
        json={
            "title": "Family B Crib",
            "url": "https://shop.example.com/b-crib",
            "image_url": "https://cdn.example.com/b.png",
        },
    )
    assert item_b_resp.status_code == 201
    item_b_id = item_b_resp.json()["id"]

    # Family B invites a co-parent
    co_b_resp = client.post(
        "/api/auth/parents",
        headers=family_b["headers"],
        json={"email": "bob.partner@example.com"},
    )
    assert co_b_resp.status_code == 201
    co_b_id = co_b_resp.json()["id"]
    bob_id = client.get("/api/auth/me", headers=family_b["headers"]).json()["id"]

    # Family A only sees Family A's settings, items, and parents
    assert client.get("/api/settings", headers=family_a["headers"]).json()["baby_name"] == "Leo"
    assert [i["title"] for i in client.get("/api/items", headers=family_a["headers"]).json()] == [
        "Family A Stroller"
    ]
    assert [p["email"] for p in client.get("/api/auth/parents", headers=family_a["headers"]).json()] == [
        "alice@example.com"
    ]

    # Family B only sees Family B's settings, items, and parents
    assert client.get("/api/settings", headers=family_b["headers"]).json()["baby_name"] == "Sofia"
    assert [i["title"] for i in client.get("/api/items", headers=family_b["headers"]).json()] == [
        "Family B Crib"
    ]
    assert [p["email"] for p in client.get("/api/auth/parents", headers=family_b["headers"]).json()] == [
        "bob@example.com",
        "bob.partner@example.com",
    ]

    # Family A cannot mutate or unreserve Family B's item (404)
    assert (
        client.put(
            f"/api/items/{item_b_id}",
            headers=family_a["headers"],
            json={"title": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/items/{item_b_id}", headers=family_a["headers"]).status_code == 404
    assert (
        client.post(f"/api/items/{item_b_id}/unreserve", headers=family_a["headers"]).status_code
        == 404
    )

    # Family A cannot delete Family B's parent_id (404) or invite Family B's email (409)
    assert client.delete(f"/api/auth/parents/{bob_id}", headers=family_a["headers"]).status_code == 404
    assert client.delete(f"/api/auth/parents/{co_b_id}", headers=family_a["headers"]).status_code == 404
    assert (
        client.post(
            "/api/auth/parents",
            headers=family_a["headers"],
            json={"email": "bob@example.com"},
        ).status_code
        == 409
    )

    # Guest cannot reserve Family B's item via Family A's share link (404)
    cross_reserve = client.post(
        f"/api/b/{family_a['share_id']}/items/{item_b_id}/reserve",
        json={"reserved_by": "Sneaky Guest"},
    )
    assert cross_reserve.status_code == 404

    # Verify Family B's item and Family A's item remain untouched
    public_b = client.get(f"/api/b/{family_b['share_id']}")
    assert public_b.status_code == 200
    assert public_b.json()["items"][0]["id"] == item_b_id
    assert public_b.json()["items"][0]["is_reserved"] is False
    assert item_a_id != item_b_id

    # Family A cannot hijack Family B's uploaded image storage key to delete it
    upload_b = client.post(
        "/api/items/upload-image",
        headers=family_b["headers"],
        files={"file": ("b.png", b"\x89PNG\r\n\x1a\nb-bytes", "image/png")},
    )
    assert upload_b.status_code == 200
    uploaded_b = upload_b.json()

    cross_key_create = client.post(
        "/api/items",
        headers=family_a["headers"],
        json={
            "title": "Hijacked Key Item",
            "url": "https://shop.example.com/hijack",
            "image_url": uploaded_b["image_url"],
            "image_storage_key": uploaded_b["image_storage_key"],
            "storage_backend": uploaded_b["storage_backend"],
        },
    )
    assert cross_key_create.status_code == 400
    assert (test_env["uploads_dir"] / uploaded_b["image_storage_key"]).exists()


def test_public_share_endpoint_and_regenerate_share_link(test_env, monkeypatch):
    client = test_env["client"]
    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)

    async def fake_download_image(_image_url: str, max_bytes: int = 10 * 1024 * 1024):
        return b"\x89PNG\r\n\x1a\npng", "image/png", ".png"

    monkeypatch.setattr("app.routers.items.download_image", fake_download_image)

    family = _register_family(client, "shareowner@example.com")
    old_share_id = family["share_id"]

    assert (
        client.put(
            "/api/settings",
            headers=family["headers"],
            json={
                "baby_name": "Mateo",
                "baby_sex": "boy",
                "theme": "lemon",
                "language": "es",
                "due_date": "2027-08-10",
                "welcome_message": "¡Hola familia!",
            },
        ).status_code
        == 200
    )

    item_resp = client.post(
        "/api/items",
        headers=family["headers"],
        json={
            "title": "Muslin Blankets",
            "url": "https://shop.example.com/blankets",
            "image_url": "https://cdn.example.com/blankets.png",
        },
    )
    assert item_resp.status_code == 201
    item_id = item_resp.json()["id"]

    # Public GET returns expected fields and items
    public_resp = client.get(f"/api/b/{old_share_id}")
    assert public_resp.status_code == 200
    public_data = public_resp.json()
    assert public_data["settings"]["share_id"] == old_share_id
    assert public_data["settings"]["baby_name"] == "Mateo"
    assert public_data["settings"]["baby_sex"] == "boy"
    assert public_data["settings"]["theme"] == "lemon"
    assert public_data["settings"]["language"] == "es"
    assert public_data["settings"]["due_date"] == "2027-08-10"
    assert public_data["settings"]["welcome_message"] == "¡Hola familia!"
    assert "id" not in public_data["settings"]
    assert "storage_mode" not in public_data["settings"]
    assert "email_mode" not in public_data["settings"]
    assert [i["title"] for i in public_data["items"]] == ["Muslin Blankets"]
    assert "image_storage_key" not in public_data["items"][0]
    assert "storage_backend" not in public_data["items"][0]

    # Unknown share_id returns 404
    assert client.get("/api/b/unknown-share-id-xyz").status_code == 404
    assert (
        client.post(
            "/api/b/unknown-share-id-xyz/items/1/reserve",
            json={"reserved_by": "Guest"},
        ).status_code
        == 404
    )

    # Regenerate share link issues new share_id and immediately invalidates the old URL
    regen_resp = client.post("/api/settings/regenerate-share-link", headers=family["headers"])
    assert regen_resp.status_code == 200
    new_share_id = regen_resp.json()["share_id"]
    assert new_share_id != old_share_id
    assert len(new_share_id) >= 16

    assert client.get(f"/api/b/{old_share_id}").status_code == 404
    assert (
        client.post(
            f"/api/b/{old_share_id}/items/{item_id}/reserve",
            json={"reserved_by": "Guest"},
        ).status_code
        == 404
    )

    new_public = client.get(f"/api/b/{new_share_id}")
    assert new_public.status_code == 200
    assert new_public.json()["settings"]["share_id"] == new_share_id
    assert new_public.json()["settings"]["baby_name"] == "Mateo"
    assert [i["id"] for i in new_public.json()["items"]] == [item_id]

    assert client.get("/api/auth/me", headers=family["headers"]).json()["share_id"] == new_share_id
    assert client.get("/api/settings", headers=family["headers"]).json()["share_id"] == new_share_id


def test_auth_login_otp_and_max_attempts_rejection(test_env):
    client = test_env["client"]
    _authenticate_via_otp(client, email="owner@example.com", mode="register")

    req_resp = client.post(
        "/api/auth/request-code",
        json={"email": "owner@example.com", "mode": "login"},
    )
    assert req_resp.status_code == 200
    valid_code = req_resp.json()["dev_code"]
    wrong_code = "000000" if valid_code != "000000" else "999999"

    for _ in range(5):
        bad_verify = client.post(
            "/api/auth/verify-code",
            json={"email": "owner@example.com", "code": wrong_code},
        )
        assert bad_verify.status_code == 400

    # After 5 failed attempts, even the real code is rejected until a new code is requested
    locked_verify = client.post(
        "/api/auth/verify-code",
        json={"email": "owner@example.com", "code": valid_code},
    )
    assert locked_verify.status_code == 400
    assert "Too many incorrect attempts" in locked_verify.json()["detail"]

    # Requesting a fresh code allows normal OTP sign-in
    headers, token_data = _authenticate_via_otp(client, email="owner@example.com", mode="login")
    assert token_data["role"] == "owner"
    assert client.get("/api/auth/me", headers=headers).status_code == 200


def test_co_parent_invite_login_self_delete_guard_and_revocation(test_env):
    client = test_env["client"]
    owner_headers, _ = _authenticate_via_otp(client, email="owner@example.com", mode="register")

    owner_me = client.get("/api/auth/me", headers=owner_headers)
    assert owner_me.status_code == 200
    owner_id = owner_me.json()["id"]

    add_resp = client.post(
        "/api/auth/parents",
        headers=owner_headers,
        json={"email": "CoParent@Example.com"},
    )
    assert add_resp.status_code == 201
    co_parent = add_resp.json()
    assert co_parent["email"] == "coparent@example.com"
    assert co_parent["role"] == "co_parent"
    co_parent_id = co_parent["id"]

    dup_resp = client.post(
        "/api/auth/parents",
        headers=owner_headers,
        json={"email": "coparent@example.com"},
    )
    assert dup_resp.status_code == 409

    list_resp = client.get("/api/auth/parents", headers=owner_headers)
    assert list_resp.status_code == 200
    assert [p["email"] for p in list_resp.json()] == [
        "owner@example.com",
        "coparent@example.com",
    ]

    co_headers, co_token = _authenticate_via_otp(client, email="coparent@example.com", mode="login")
    assert co_token["email"] == "coparent@example.com"
    assert co_token["role"] == "co_parent"
    assert client.get("/api/auth/me", headers=co_headers).status_code == 200

    # Owner cannot delete self; co-parent cannot delete owner or other parents
    self_delete_owner = client.delete(f"/api/auth/parents/{owner_id}", headers=owner_headers)
    assert self_delete_owner.status_code == 400
    co_delete_self = client.delete(f"/api/auth/parents/{co_parent_id}", headers=co_headers)
    assert co_delete_self.status_code == 403
    co_delete_owner = client.delete(f"/api/auth/parents/{owner_id}", headers=co_headers)
    assert co_delete_owner.status_code == 403

    # Owner deletes co-parent -> co-parent's existing JWT is immediately rejected
    delete_co = client.delete(f"/api/auth/parents/{co_parent_id}", headers=owner_headers)
    assert delete_co.status_code == 204

    assert client.get("/api/auth/me", headers=co_headers).status_code == 401
    assert (
        client.put(
            "/api/settings",
            headers=co_headers,
            json={
                "baby_name": "Luna",
                "baby_sex": "girl",
                "theme": "blossom",
                "welcome_message": "Hi!",
            },
        ).status_code
        == 401
    )


def test_email_service_ses_sends_email_and_hides_dev_code(test_env, monkeypatch):
    client = test_env["client"]
    client_calls = []
    send_calls = []

    class FakeSESClient:
        def send_email(self, **kwargs):
            send_calls.append(kwargs)
            return {"MessageId": "fake-message-id"}

    def fake_boto_client(service_name, **kwargs):
        client_calls.append((service_name, kwargs))
        return FakeSESClient()

    monkeypatch.setattr("app.services.email.boto3.client", fake_boto_client)

    ses_settings = Settings(
        aws_access_key_id="AKIA_TEST",
        aws_secret_access_key="SECRET_TEST",
        aws_region="us-west-2",
        ses_from_email="wishlist@example.com",
    )
    email_service = EmailService(settings=ses_settings)
    assert email_service.mode == "ses"

    delivery = email_service.send_otp_code(
        to_email="parent@example.com",
        code="123456",
        purpose="register",
        baby_name="Luna",
    )
    assert delivery.mode == "ses"
    assert delivery.dev_code is None
    assert len(client_calls) == 1
    assert client_calls[0][0] == "ses"
    assert client_calls[0][1]["region_name"] == "us-west-2"
    assert len(send_calls) == 1
    assert send_calls[0]["Source"] == "wishlist@example.com"
    assert send_calls[0]["Destination"] == {"ToAddresses": ["parent@example.com"]}
    assert "123456" in send_calls[0]["Message"]["Body"]["Text"]["Data"]
    assert "123456" in send_calls[0]["Message"]["Body"]["Html"]["Data"]

    previous_override = app.dependency_overrides.get(get_email_service)
    app.dependency_overrides[get_email_service] = lambda: email_service
    try:
        req_resp = client.post(
            "/api/auth/request-code",
            json={"email": "parent@example.com", "mode": "register"},
        )
        assert req_resp.status_code == 200
        req_data = req_resp.json()
        assert req_data["email_mode"] == "ses"
        assert req_data["dev_code"] is None
        assert len(send_calls) == 2
    finally:
        if previous_override is not None:
            app.dependency_overrides[get_email_service] = previous_override


def test_update_baby_settings_and_validation(test_env):
    client = test_env["client"]
    headers = _login(client)

    update_resp = client.put(
        "/api/settings",
        headers=headers,
        json={
            "baby_name": "Luna",
            "baby_sex": "girl",
            "theme": "blossom",
            "due_date": "2027-05-20",
            "welcome_message": "Can't wait to meet baby Luna!",
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["baby_name"] == "Luna"
    assert updated["baby_sex"] == "girl"
    assert updated["theme"] == "blossom"
    assert updated["due_date"] == "2027-05-20"
    assert updated["email_mode"] == "local"

    invalid_theme = client.put(
        "/api/settings",
        headers=headers,
        json={
            "baby_name": "Luna",
            "baby_sex": "girl",
            "theme": "neon-orange",
            "welcome_message": "Hi!",
        },
    )
    assert invalid_theme.status_code == 422


def test_preview_link_scrapes_metadata_and_blocks_ssrf(test_env, monkeypatch):
    client = test_env["client"]
    headers = _login(client)

    ssrf_resp = client.post(
        "/api/items/preview",
        headers=headers,
        json={"url": "http://127.0.0.1:8000/secret"},
    )
    assert ssrf_resp.status_code == 400

    html = """
    <html>
      <head>
        <meta property="og:title" content="Organic Cotton Baby Swaddle Set" />
        <meta property="og:image" content="https://cdn.example.com/images/swaddle.jpg" />
        <meta property="product:price:amount" content="34.99" />
        <meta property="product:price:currency" content="USD" />
        <meta property="og:description" content="Ultra-soft breathable muslin swaddles." />
      </head>
    </html>
    """

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url):
            return httpx.Response(
                status_code=200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=html,
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)
    monkeypatch.setattr(scraper.httpx, "AsyncClient", FakeAsyncClient)

    preview_resp = client.post(
        "/api/items/preview",
        headers=headers,
        json={"url": "https://shop.example.com/swaddle"},
    )
    assert preview_resp.status_code == 200
    preview = preview_resp.json()
    assert preview["reachable"] is True
    assert preview["title"] == "Organic Cotton Baby Swaddle Set"
    assert preview["image_url"] == "https://cdn.example.com/images/swaddle.jpg"
    assert preview["price"] == "$34.99"
    assert preview["store_domain"] == "shop.example.com"


def test_create_item_saves_image_locally_reserve_unreserve_and_delete(test_env, monkeypatch):
    client = test_env["client"]
    uploads_dir: Path = test_env["uploads_dir"]
    family = _register_family(client, "parent@example.com")
    headers = family["headers"]
    share_id = family["share_id"]

    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)

    fake_png = b"\x89PNG\r\n\x1a\nfake-image-bytes"

    async def fake_download_image(_image_url: str, max_bytes: int = 10 * 1024 * 1024):
        return fake_png, "image/png", ".png"

    monkeypatch.setattr("app.routers.items.download_image", fake_download_image)

    create_resp = client.post(
        "/api/items",
        headers=headers,
        json={
            "title": "Wooden Baby Crib",
            "url": "https://nursery.example.com/crib",
            "image_url": "https://cdn.example.com/crib.png",
            "price": "$299",
            "category": "Nursery",
            "priority": "must_have",
            "notes": "Natural oak finish preferred",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["storage_backend"] == "local"
    assert created["image_url"].startswith("/uploads/")
    saved_file = uploads_dir / created["image_storage_key"]
    assert saved_file.exists()
    assert saved_file.read_bytes() == fake_png

    # Guest reserves item via /api/b/{share_id}/items/{id}/reserve
    reserve_resp = client.post(
        f"/api/b/{share_id}/items/{created['id']}/reserve",
        json={"reserved_by": "Aunt Clara", "reserved_note": "So excited for you!"},
    )
    assert reserve_resp.status_code == 200
    reserved = reserve_resp.json()
    assert reserved["is_reserved"] is True
    assert reserved["reserved_by"] == "Aunt Clara"

    # Second guest cannot double-reserve
    conflict_resp = client.post(
        f"/api/b/{share_id}/items/{created['id']}/reserve",
        json={"reserved_by": "Uncle Sam"},
    )
    assert conflict_resp.status_code == 409

    # Parent unreserves item
    unreserve_resp = client.post(
        f"/api/items/{created['id']}/unreserve",
        headers=headers,
    )
    assert unreserve_resp.status_code == 200
    assert unreserve_resp.json()["is_reserved"] is False
    assert unreserve_resp.json()["reserved_by"] is None

    # Parent deletes item and stored file is cleaned up
    delete_resp = client.delete(f"/api/items/{created['id']}", headers=headers)
    assert delete_resp.status_code == 204
    assert not saved_file.exists()


def test_storage_service_s3_upload_and_delete(tmp_path: Path, monkeypatch):
    calls = {"put": [], "delete": []}

    class FakeS3Client:
        def put_object(self, **kwargs):
            calls["put"].append(kwargs)

        def delete_object(self, **kwargs):
            calls["delete"].append(kwargs)

    monkeypatch.setattr("app.services.storage.boto3.client", lambda *a, **kw: FakeS3Client())

    s3_settings = Settings(
        aws_access_key_id="AKIA_TEST",
        aws_secret_access_key="SECRET_TEST",
        aws_region="us-east-1",
        s3_bucket_name="my-baby-bucket",
    )
    storage = StorageService(settings=s3_settings, uploads_dir=tmp_path)
    assert storage.mode == "s3"

    stored = storage.save_image(b"abc", "image/jpeg", ".jpg")
    assert stored.backend == "s3"
    assert stored.key.startswith("babylist/items/")
    assert stored.url == f"https://my-baby-bucket.s3.us-east-1.amazonaws.com/{stored.key}"
    assert len(calls["put"]) == 1
    assert calls["put"][0]["Bucket"] == "my-baby-bucket"
    assert calls["put"][0]["ContentType"] == "image/jpeg"

    storage.delete_image(stored.key, stored.backend)
    assert len(calls["delete"]) == 1
    assert calls["delete"][0]["Key"] == stored.key


def test_update_baby_settings_language_and_backward_compatibility(test_env):
    client = test_env["client"]
    family = _register_family(client, "parent@example.com")
    headers = family["headers"]
    share_id = family["share_id"]

    # Switch to Spanish
    es_resp = client.put(
        "/api/settings",
        headers=headers,
        json={
            "baby_name": "Sofía",
            "baby_sex": "girl",
            "theme": "blossom",
            "language": "es",
            "due_date": "2027-06-15",
            "welcome_message": "¡Estamos muy felices!",
        },
    )
    assert es_resp.status_code == 200
    assert es_resp.json()["language"] == "es"

    # Authenticated GET /api/settings and public GET /api/b/{share_id} persist Spanish
    auth_get = client.get("/api/settings", headers=headers)
    assert auth_get.status_code == 200
    assert auth_get.json()["language"] == "es"
    assert auth_get.json()["baby_name"] == "Sofía"

    public_get = client.get(f"/api/b/{share_id}")
    assert public_get.status_code == 200
    assert public_get.json()["settings"]["language"] == "es"
    assert public_get.json()["settings"]["baby_name"] == "Sofía"

    # Omitting language preserves existing language ("es")
    omitted_resp = client.put(
        "/api/settings",
        headers=headers,
        json={
            "baby_name": "Sofía Elena",
            "baby_sex": "girl",
            "theme": "sage",
            "welcome_message": "¡Bienvenidos!",
        },
    )
    assert omitted_resp.status_code == 200
    assert omitted_resp.json()["language"] == "es"

    # Switch back to English
    en_resp = client.put(
        "/api/settings",
        headers=headers,
        json={
            "baby_name": "Sofía Elena",
            "baby_sex": "girl",
            "theme": "sage",
            "language": "en",
            "welcome_message": "Welcome!",
        },
    )
    assert en_resp.status_code == 200
    assert en_resp.json()["language"] == "en"

    # Unsupported language fails validation with 422
    invalid_lang = client.put(
        "/api/settings",
        headers=headers,
        json={
            "baby_name": "Sofía",
            "baby_sex": "girl",
            "theme": "sage",
            "language": "fr",
            "welcome_message": "Bonjour!",
        },
    )
    assert invalid_lang.status_code == 422


def test_health_check_returns_503_on_db_failure(test_env):
    client = test_env["client"]
    previous_override = app.dependency_overrides.get(get_db)

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise SQLAlchemyError("Database unreachable")

    def broken_get_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_get_db
    try:
        resp = client.get("/api/health")
        assert resp.status_code == 503
        assert "Database" in resp.json()["detail"]
    finally:
        if previous_override is not None:
            app.dependency_overrides[get_db] = previous_override
        else:
            app.dependency_overrides.pop(get_db, None)


def test_items_crud_upload_and_error_paths(test_env, monkeypatch):
    client = test_env["client"]
    uploads_dir: Path = test_env["uploads_dir"]
    family = _register_family(client, "parent@example.com")
    headers = family["headers"]
    share_id = family["share_id"]

    # Empty list initially
    assert client.get("/api/items", headers=headers).json() == []

    # Invalid upload content type, empty file, oversized file
    bad_type = client.post(
        "/api/items/upload-image",
        headers=headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_type.status_code == 400

    empty_file = client.post(
        "/api/items/upload-image",
        headers=headers,
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_file.status_code == 400

    oversized = client.post(
        "/api/items/upload-image",
        headers=headers,
        files={"file": ("huge.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")},
    )
    assert oversized.status_code == 400

    # Valid upload
    upload_resp = client.post(
        "/api/items/upload-image",
        headers=headers,
        files={"file": ("stroller.png", b"\x89PNG\r\n\x1a\nstroller", "image/png")},
    )
    assert upload_resp.status_code == 200
    uploaded = upload_resp.json()
    assert uploaded["storage_backend"] == "local"
    first_file = uploads_dir / uploaded["image_storage_key"]
    assert first_file.exists()

    # Create item with invalid URL -> 400
    bad_url = client.post(
        "/api/items",
        headers=headers,
        json={"title": "Bad", "url": "http://127.0.0.1/bad"},
    )
    assert bad_url.status_code == 400

    monkeypatch.setattr(scraper, "_assert_public_host", lambda _host: None)

    # Create item reusing pre-uploaded image
    create_resp = client.post(
        "/api/items",
        headers=headers,
        json={
            "title": "Compact Stroller",
            "url": "https://shop.example.com/stroller",
            "image_url": uploaded["image_url"],
            "image_storage_key": uploaded["image_storage_key"],
            "storage_backend": uploaded["storage_backend"],
            "price": "$199",
            "category": "Travel & Gear",
            "priority": "must_have",
            "notes": "Lightweight fold",
        },
    )
    assert create_resp.status_code == 201
    item_id = create_resp.json()["id"]

    # Create item without image_url -> scrapes metadata and tolerates ImageDownloadError
    async def fake_fetch_meta(_url: str):
        return {"image_url": "https://cdn.example.com/blocked.jpg"}

    async def failing_download(_url: str):
        raise scraper.ImageDownloadError("403 forbidden")

    monkeypatch.setattr("app.routers.items.fetch_article_metadata", fake_fetch_meta)
    monkeypatch.setattr("app.routers.items.download_image", failing_download)

    fallback_item = client.post(
        "/api/items",
        headers=headers,
        json={
            "title": "Baby Monitor",
            "url": "https://shop.example.com/monitor",
        },
    )
    assert fallback_item.status_code == 201
    assert fallback_item.json()["storage_backend"] == "none"
    assert fallback_item.json()["image_url"] is None

    # List returns both items
    items_list = client.get("/api/items", headers=headers).json()
    assert len(items_list) == 2

    # Update item fields + replace image
    upload_resp2 = client.post(
        "/api/items/upload-image",
        headers=headers,
        files={"file": ("stroller2.jpg", b"\xff\xd8\xffstroller2", "image/jpeg")},
    )
    assert upload_resp2.status_code == 200
    uploaded2 = upload_resp2.json()
    second_file = uploads_dir / uploaded2["image_storage_key"]
    assert second_file.exists()

    update_resp = client.put(
        f"/api/items/{item_id}",
        headers=headers,
        json={
            "title": "Updated Stroller",
            "url": "https://shop.example.com/stroller-v2",
            "category": "Essentials",
            "priority": "nice_to_have",
            "price": "",
            "notes": None,
            "image_url": uploaded2["image_url"],
            "image_storage_key": uploaded2["image_storage_key"],
            "storage_backend": uploaded2["storage_backend"],
            "replace_image": True,
        },
    )
    assert update_resp.status_code == 200
    updated_item = update_resp.json()
    assert updated_item["title"] == "Updated Stroller"
    assert updated_item["price"] is None
    assert updated_item["notes"] is None
    assert not first_file.exists()
    assert second_file.exists()

    # Update validation / 404 checks
    assert client.put("/api/items/99999", headers=headers, json={"title": "Nope"}).status_code == 404
    assert client.put(
        f"/api/items/{item_id}",
        headers=headers,
        json={"url": "ftp://shop.example.com/invalid-scheme"},
    ).status_code == 400
    assert client.put(f"/api/items/{item_id}", headers=headers, json={"title": "   "}).status_code == 400
    assert client.put(f"/api/items/{item_id}", headers=headers, json={"category": "   "}).status_code == 400

    # 404 checks on delete, reserve, unreserve
    assert client.delete("/api/items/99999", headers=headers).status_code == 404
    assert client.post(f"/api/b/{share_id}/items/99999/reserve", json={"reserved_by": "Sam"}).status_code == 404
    assert client.post("/api/items/99999/unreserve", headers=headers).status_code == 404


def test_auth_error_paths(test_env, monkeypatch):
    client = test_env["client"]
    session_factory = test_env["session_factory"]

    # Invalid bearer token
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401

    # Valid JWT with empty subject or invalid baby_id claim
    with session_factory() as db:
        secret = db.get(AppState, "jwt_secret").value
    bad_sub_token = jwt.encode(
        {"sub": "", "baby_id": 1, "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        secret,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad_sub_token}"}).status_code == 401

    bool_baby_token = jwt.encode(
        {"sub": "owner@example.com", "baby_id": True, "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        secret,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bool_baby_token}"}).status_code == 401

    # Expired JWT
    expired_token = create_access_token("owner@example.com", 1, secret, expire_hours=-1)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401

    # Verify with no OTP code
    assert client.post(
        "/api/auth/verify-code",
        json={"email": "owner@example.com", "code": "123456"},
    ).status_code == 400

    # Register owner
    owner_headers, _ = _authenticate_via_otp(client, email="owner@example.com", mode="register")

    # Delete nonexistent parent -> 404
    assert client.delete("/api/auth/parents/99999", headers=owner_headers).status_code == 404

    # Expired OTP
    with session_factory() as db:
        db.add(
            EmailOtpCode(
                email="owner@example.com",
                code_hash="deadbeef",
                purpose="login",
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                attempts=0,
            )
        )
        db.commit()

    expired_otp_resp = client.post(
        "/api/auth/verify-code",
        json={"email": "owner@example.com", "code": "123456"},
    )
    assert expired_otp_resp.status_code == 400
    assert "expired" in expired_otp_resp.json()["detail"].lower()

    # SES failure returns 502
    class FailingEmailService:
        mode = "ses"

        def send_otp_code(self, **_kwargs):
            raise ClientError({"Error": {"Code": "MessageRejected", "Message": "Rejected"}}, "SendEmail")

    previous_email_override = app.dependency_overrides.get(get_email_service)
    app.dependency_overrides[get_email_service] = lambda: FailingEmailService()
    try:
        ses_fail = client.post(
            "/api/auth/request-code",
            json={"email": "owner@example.com", "mode": "login"},
        )
        assert ses_fail.status_code == 502
    finally:
        if previous_email_override is not None:
            app.dependency_overrides[get_email_service] = previous_email_override


def test_smtp_mode_health_status_request_code_and_failure_rollback(test_env, monkeypatch):
    client = test_env["client"]
    session_factory = test_env["session_factory"]

    smtp_settings = Settings(
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="sender@gmail.com",
        smtp_password="abcd efgh ijkl mnop",
        smtp_use_tls=True,
    )
    smtp_service = EmailService(settings=smtp_settings)
    assert smtp_service.mode == "smtp"

    sent_records = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            self.record = {
                "host": host,
                "port": port,
                "timeout": timeout,
                "starttls": False,
                "login": None,
                "message": None,
            }
            sent_records.append(self.record)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            self.record["starttls"] = True
            self.record["context"] = context

        def login(self, username, password):
            self.record["login"] = (username, password)

        def send_message(self, msg):
            self.record["message"] = msg

    monkeypatch.setattr("app.services.email.smtplib.SMTP", FakeSMTP)

    previous_override = app.dependency_overrides.get(get_email_service)
    app.dependency_overrides[get_email_service] = lambda: smtp_service
    try:
        health_resp = client.get("/api/health")
        assert health_resp.status_code == 200
        assert health_resp.json() == {
            "status": "ok",
            "storage_mode": "local",
            "email_mode": "smtp",
        }

        status_resp = client.get("/api/auth/status")
        assert status_resp.status_code == 200
        assert status_resp.json() == {
            "registration_open": True,
            "email_mode": "smtp",
        }

        req_resp = client.post(
            "/api/auth/request-code",
            json={"email": "smtpparent@example.com", "mode": "register"},
        )
        assert req_resp.status_code == 200
        req_data = req_resp.json()
        assert req_data["email_mode"] == "smtp"
        assert req_data["dev_code"] is None

        assert len(sent_records) == 1
        assert sent_records[0]["starttls"] is True
        assert sent_records[0]["login"] == ("sender@gmail.com", "abcdefghijklmnop")
        msg = sent_records[0]["message"]
        assert isinstance(msg, EmailMessage)
        assert msg["To"] == "smtpparent@example.com"
        plain_body = msg.get_body(preferencelist=("plain",)).get_content()
        html_body = msg.get_body(preferencelist=("html",)).get_content()
        match = re.search(r"\b(\d{6})\b", plain_body)
        assert match is not None
        otp_code = match.group(1)
        assert otp_code in html_body

        verify_resp = client.post(
            "/api/auth/verify-code",
            json={"email": "smtpparent@example.com", "code": otp_code},
        )
        assert verify_resp.status_code == 200
        assert verify_resp.json()["email"] == "smtpparent@example.com"

        # SMTP authentication error -> 502 and pending OTP is rolled back
        monkeypatch.setattr("app.routers.auth.generate_otp_code", lambda: "654321")

        class AuthErrorSMTP(FakeSMTP):
            def login(self, _username, _password):
                raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

        monkeypatch.setattr("app.services.email.smtplib.SMTP", AuthErrorSMTP)
        auth_fail = client.post(
            "/api/auth/request-code",
            json={"email": "smtpparent@example.com", "mode": "login"},
        )
        assert auth_fail.status_code == 502
        assert "SMTP" in auth_fail.json()["detail"]

        with session_factory() as db:
            pending = (
                db.query(EmailOtpCode)
                .filter(
                    EmailOtpCode.email == "smtpparent@example.com",
                    EmailOtpCode.consumed_at.is_(None),
                )
                .all()
            )
            assert pending == []

        verify_after_auth_fail = client.post(
            "/api/auth/verify-code",
            json={"email": "smtpparent@example.com", "code": "654321"},
        )
        assert verify_after_auth_fail.status_code == 400

        # OSError during SMTP connection -> 502 and pending OTP is rolled back
        class NetworkErrorSMTP:
            def __init__(self, *_args, **_kwargs):
                raise OSError("Connection timed out")

        monkeypatch.setattr("app.services.email.smtplib.SMTP", NetworkErrorSMTP)
        net_fail = client.post(
            "/api/auth/request-code",
            json={"email": "newsmtp@example.com", "mode": "register"},
        )
        assert net_fail.status_code == 502
        assert "SMTP" in net_fail.json()["detail"]

        with session_factory() as db:
            pending_new = (
                db.query(EmailOtpCode)
                .filter(
                    EmailOtpCode.email == "newsmtp@example.com",
                    EmailOtpCode.consumed_at.is_(None),
                )
                .all()
            )
            assert pending_new == []

        verify_after_net_fail = client.post(
            "/api/auth/verify-code",
            json={"email": "newsmtp@example.com", "code": "654321"},
        )
        assert verify_after_net_fail.status_code == 400
    finally:
        if previous_override is not None:
            app.dependency_overrides[get_email_service] = previous_override
        else:
            app.dependency_overrides.pop(get_email_service, None)

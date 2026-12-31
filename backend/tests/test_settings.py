from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient

from app.core.config import settings

pytestmark = pytest.mark.asyncio


async def register_and_get(client: AsyncClient, email: str, password: str = "StrongPass123!"):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Settings Student"},
    )
    assert res.status_code == 201
    return {"user": res.json(), "cookies": res.cookies}


async def test_settings_overview_and_preference_persistence(async_client: AsyncClient):
    auth = await register_and_get(async_client, "settings_prefs@example.com")
    cookies = auth["cookies"]

    ov_res = await async_client.get("/api/v1/settings", cookies=cookies)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert ov["account"]["email"] == "settings_prefs@example.com"
    assert "notification_delivery" in ov
    assert ov["appearance"]["theme_preference"] == "system"
    assert ov["privacy"]["profile_visibility"] == "private"
    assert len(ov["sessions"]) == 1
    assert ov["sessions"][0]["is_current"] is True

    # Update account name
    acc_res = await async_client.put(
        "/api/v1/settings/account",
        json={"full_name": "Updated Student Name"},
        cookies=cookies,
    )
    assert acc_res.status_code == 200

    # Update notification preferences
    notif_res = await async_client.put(
        "/api/v1/settings/notifications",
        json={"notify_coding_reminders": False, "notify_product_announcements": True},
        cookies=cookies,
    )
    assert notif_res.status_code == 200
    assert notif_res.json()["notify_coding_reminders"] is False
    assert notif_res.json()["notify_product_announcements"] is True

    # Update appearance & accessibility
    app_res = await async_client.put(
        "/api/v1/settings/appearance",
        json={"theme_preference": "dark", "reduced_motion": True, "high_contrast": True, "compact_mode": True},
        cookies=cookies,
    )
    assert app_res.status_code == 200
    assert app_res.json()["theme_preference"] == "dark"
    assert app_res.json()["reduced_motion"] is True

    # Confirm persisted in fresh settings fetch
    fresh = (await async_client.get("/api/v1/settings", cookies=cookies)).json()
    assert fresh["account"]["full_name"] == "Updated Student Name"
    assert fresh["notifications"]["notify_coding_reminders"] is False
    assert fresh["notifications"]["notify_product_announcements"] is True
    assert fresh["appearance"]["theme_preference"] == "dark"
    assert fresh["appearance"]["reduced_motion"] is True
    assert fresh["appearance"]["high_contrast"] is True


async def test_settings_password_change_and_session_revocation(async_client: AsyncClient):
    auth = await register_and_get(async_client, "sessions_user@example.com", "OldPassword123!")
    session1_cookies = auth["cookies"]

    # Create a second independent session via login
    login2 = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "sessions_user@example.com", "password": "OldPassword123!"},
        headers={"User-Agent": "Mozilla/5.0 Chrome/124.0"},
    )
    assert login2.status_code == 200
    session2_cookies = login2.cookies

    # List active sessions from session2
    sess_list_res = await async_client.get("/api/v1/settings/sessions", cookies=session2_cookies)
    assert sess_list_res.status_code == 200
    sessions = sess_list_res.json()
    assert len(sessions) == 2

    # Another user cannot revoke this user's session (BOLA protection)
    other = await register_and_get(async_client, "intruder_sess@example.com")
    bola_res = await async_client.delete(
        f"/api/v1/settings/sessions/{sessions[0]['id']}",
        cookies=other["cookies"],
    )
    assert bola_res.status_code == 404

    # Revoke session1 from session2 -> session1 is rejected immediately
    other_sess_id = next(s["id"] for s in sessions if not s["is_current"])
    rev_res = await async_client.delete(
        f"/api/v1/settings/sessions/{other_sess_id}",
        cookies=session2_cookies,
    )
    assert rev_res.status_code == 200
    assert (await async_client.get("/api/v1/auth/me", cookies=session1_cookies)).status_code == 401
    assert (await async_client.get("/api/v1/auth/me", cookies=session2_cookies)).status_code == 200

    # Wrong current password rejected
    bad_pw = await async_client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "WrongPassword!",
            "new_password": "NewPassword123!",
            "confirm_password": "NewPassword123!",
        },
        cookies=session2_cookies,
    )
    assert bad_pw.status_code == 400

    # Mismatched confirmation rejected
    mismatch_pw = await async_client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "OldPassword123!",
            "new_password": "NewPassword123!",
            "confirm_password": "DifferentPassword123!",
        },
        cookies=session2_cookies,
    )
    assert mismatch_pw.status_code == 400

    # Successful password change rotates current cookie and revokes prior token
    old_token_cookie = {settings.COOKIE_NAME: session2_cookies[settings.COOKIE_NAME]}
    ok_pw = await async_client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "OldPassword123!",
            "new_password": "NewPassword123!",
            "confirm_password": "NewPassword123!",
        },
        cookies=session2_cookies,
    )
    assert ok_pw.status_code == 200
    rotated_cookies = ok_pw.cookies

    assert (await async_client.get("/api/v1/auth/me", cookies=old_token_cookie)).status_code == 401
    assert (await async_client.get("/api/v1/auth/me", cookies=rotated_cookies)).status_code == 200

    # Log out all sessions revokes even the rotated cookie
    logout_all = await async_client.post("/api/v1/settings/sessions/logout-all", cookies=rotated_cookies)
    assert logout_all.status_code == 200
    assert (await async_client.get("/api/v1/auth/me", cookies=rotated_cookies)).status_code == 401


async def test_email_change_verification_flows(async_client: AsyncClient):
    auth = await register_and_get(async_client, "email_orig@example.com", "EmailPass123!")
    cookies = auth["cookies"]

    # Mock SMTP configured & email dispatch
    with patch("app.modules.settings.services.settings_service.is_email_configured", return_value=True), patch(
        "app.modules.settings.services.settings_service.send_email_change_verification_email",
        new_callable=AsyncMock,
    ) as mock_send:
        req_res = await async_client.post(
            "/api/v1/settings/email-change/request",
            json={"new_email": "email_verified@example.com", "current_password": "EmailPass123!"},
            cookies=cookies,
        )
        assert req_res.status_code == 200
        assert req_res.json()["pending_email"] == "email_verified@example.com"
        assert mock_send.await_count == 1
        verify_link = mock_send.call_args.kwargs["verify_link"]
        raw_token = verify_link.split("verify_email=")[1]

    confirm_res = await async_client.post(
        "/api/v1/settings/email-change/confirm",
        json={"token": raw_token},
        cookies=cookies,
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["email"] == "email_verified@example.com"

    # Token reuse fails
    reuse_res = await async_client.post(
        "/api/v1/settings/email-change/confirm",
        json={"token": raw_token},
        cookies=cookies,
    )
    assert reuse_res.status_code == 400

    # Guarded local-dev confirmation rejects bad key, accepts configured key
    bad_dev = await async_client.post(
        "/api/v1/settings/email-change/dev-confirm",
        json={
            "new_email": "email_dev@example.com",
            "current_password": "EmailPass123!",
            "dev_recovery_key": "wrong-key",
        },
        cookies=cookies,
    )
    assert bad_dev.status_code == 401

    ok_dev = await async_client.post(
        "/api/v1/settings/email-change/dev-confirm",
        json={
            "new_email": "email_dev@example.com",
            "current_password": "EmailPass123!",
            "dev_recovery_key": settings.DEV_RECOVERY_KEY,
        },
        cookies=cookies,
    )
    assert ok_dev.status_code == 200
    assert ok_dev.json()["email"] == "email_dev@example.com"


async def test_settings_data_export_and_protected_account_deletion(async_client: AsyncClient):
    auth = await register_and_get(async_client, "delete_me@example.com", "DeletePass123!")
    cookies = auth["cookies"]

    # Data export must never include password hashes or secrets
    export_res = await async_client.get("/api/v1/settings/export", cookies=cookies)
    assert export_res.status_code == 200
    raw_text = export_res.text
    assert "password_hash" not in raw_text
    assert "token_hash" not in raw_text
    assert export_res.json()["account"]["email"] == "delete_me@example.com"

    # Reject wrong confirmation phrase
    bad_phrase = await async_client.post(
        "/api/v1/settings/delete-account",
        json={"current_password": "DeletePass123!", "confirmation_text": "delete"},
        cookies=cookies,
    )
    assert bad_phrase.status_code == 400

    # Reject wrong password
    bad_pw = await async_client.post(
        "/api/v1/settings/delete-account",
        json={"current_password": "WrongPassword", "confirmation_text": "DELETE MY ACCOUNT"},
        cookies=cookies,
    )
    assert bad_pw.status_code == 400

    # Valid deletion succeeds and invalidates future requests/logins
    ok_del = await async_client.post(
        "/api/v1/settings/delete-account",
        json={"current_password": "DeletePass123!", "confirmation_text": "DELETE MY ACCOUNT"},
        cookies=cookies,
    )
    assert ok_del.status_code == 200

    assert (await async_client.get("/api/v1/auth/me", cookies=cookies)).status_code == 401
    relogin = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "delete_me@example.com", "password": "DeletePass123!"},
    )
    assert relogin.status_code == 401

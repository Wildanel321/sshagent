import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_login_me_refresh_and_logout_flow(client: AsyncClient) -> None:
    register_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Admin@Example.com",
            "full_name": "Platform Operator",
            "password": "StrongPassword!2026",
        },
    )
    assert register_res.status_code == 201
    reg_data = register_res.json()
    assert reg_data["user"]["email"] == "admin@example.com"
    assert reg_data["access_token"]
    assert reg_data["refresh_token"]

    # Duplicate email rejected
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@example.com",
            "full_name": "Duplicate",
            "password": "StrongPassword!2026",
        },
    )
    assert dup_res.status_code == 409

    # Protected /me requires valid bearer token
    unauth_res = await client.get("/api/v1/auth/me")
    assert unauth_res.status_code == 401

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg_data['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "admin@example.com"

    # Refresh rotates token; replaying old refresh token fails
    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": reg_data["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    new_tokens = refresh_res.json()
    assert new_tokens["refresh_token"] != reg_data["refresh_token"]

    replay_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": reg_data["refresh_token"]},
    )
    assert replay_res.status_code == 401

    # Logout revokes current refresh token
    logout_res = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert logout_res.status_code == 204

    post_logout_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert post_logout_refresh.status_code == 401


@pytest.mark.asyncio
async def test_login_invalid_password_rejected(client: AsyncClient) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ops@example.com",
            "full_name": "Ops User",
            "password": "ValidPassword!123",
        },
    )
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "ops@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401


@pytest.mark.asyncio
async def test_preferences_update_strips_secret_fields(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "prefs@example.com",
            "full_name": "Prefs User",
            "password": "ValidPassword!123",
        },
    )
    token = reg.json()["access_token"]
    res = await client.patch(
        "/api/v1/auth/me/preferences",
        headers={"Authorization": f"Bearer {token}"},
        json={"preferences": {"theme": "dark", "api_key": "should-never-persist"}},
    )
    assert res.status_code == 200
    prefs = res.json()["preferences"]
    assert prefs["theme"] == "dark"
    assert "api_key" not in prefs

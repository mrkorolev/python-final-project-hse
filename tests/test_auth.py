"""Тесты регистрации, входа, токенов и смены пароля."""

from tests.helpers import API, PASSWORD, login_tokens, register


async def test_register_success(client):
    r = await register(client)
    assert r.status_code == 201
    body = r.json()
    assert body["login"] == "alice" and body["first_name"] == "Test"
    assert "password" not in body and "password_hash" not in body


async def test_register_login_is_case_insensitive(client):
    assert (await register(client, "Alice")).json()["login"] == "alice"
    assert (await register(client, "ALICE")).status_code == 409


async def test_register_duplicate_login(client):
    await register(client)
    assert (await register(client)).status_code == 409


async def test_register_validation(client):
    assert (await register(client, password="short")).status_code == 422
    assert (await register(client, login="a b")).status_code == 422
    assert (await register(client, login="ab")).status_code == 422
    # слишком длинный пароль (лимит - 128 символов)
    assert (await register(client, password="a" * 129)).status_code == 422
    r = await client.post(
        f"{API}/auth/register", json={"login": "x1234", "password": PASSWORD}
    )
    assert r.status_code == 422


async def test_login_returns_token_pair(client):
    tokens = await login_tokens(client)
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]
    assert tokens["expires_in"] == 15 * 60


async def test_login_wrong_password_and_unknown_user(client):
    await register(client)
    r = await client.post(
        f"{API}/auth/login", json={"login": "alice", "password": "wrong-pass"}
    )
    assert r.status_code == 401
    r = await client.post(
        f"{API}/auth/login", json={"login": "ghost", "password": PASSWORD}
    )
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


async def test_me_requires_valid_token(client, auth):
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    bad = {"Authorization": "Bearer garbage"}
    assert (await client.get(f"{API}/auth/me", headers=bad)).status_code == 401
    r = await client.get(f"{API}/auth/me", headers=auth)
    assert r.status_code == 200 and r.json()["login"] == "alice"


async def test_refresh_rotates_tokens(client):
    tokens = await login_tokens(client)
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != tokens["refresh_token"]
    headers = {"Authorization": f"Bearer {new['access_token']}"}
    assert (
        await client.get(f"{API}/auth/me", headers=headers)
    ).status_code == 200


async def test_refresh_reuse_revokes_all_sessions(client):
    tokens = await login_tokens(client)
    first = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    new_refresh = first.json()["refresh_token"]
    # повторное предъявление старого токена = признак кражи
    reuse = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert reuse.status_code == 401
    # поэтому новый токен тоже отозван
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": new_refresh}
    )
    assert r.status_code == 401


async def test_refresh_rejects_invalid_and_wrong_type(client):
    tokens = await login_tokens(client)
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": "nope"}
    )
    assert r.status_code == 401
    # access-токен нельзя использовать как refresh
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["access_token"]}
    )
    assert r.status_code == 401
    # refresh-токен нельзя использовать как access
    h = {"Authorization": f"Bearer {tokens['refresh_token']}"}
    assert (await client.get(f"{API}/auth/me", headers=h)).status_code == 401


async def test_logout_revokes_refresh_token(client):
    tokens = await login_tokens(client)
    r = await client.post(
        f"{API}/auth/logout", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 204
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 401
    r = await client.post(f"{API}/auth/logout", json={"refresh_token": "bad"})
    assert r.status_code == 401


async def test_change_password_flow(client):
    tokens = await login_tokens(client)
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    new_password = "AnotherPass456"
    r = await client.post(
        f"{API}/auth/change-password",
        headers=h,
        json={"old_password": PASSWORD, "new_password": new_password},
    )
    assert r.status_code == 204
    # старые access и refresh токены больше не работают
    assert (await client.get(f"{API}/auth/me", headers=h)).status_code == 401
    r = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 401
    # старый пароль не подходит, новый подходит
    r = await client.post(
        f"{API}/auth/login", json={"login": "alice", "password": PASSWORD}
    )
    assert r.status_code == 401
    r = await client.post(
        f"{API}/auth/login", json={"login": "alice", "password": new_password}
    )
    assert r.status_code == 200


async def test_change_password_errors(client, auth):
    url = f"{API}/auth/change-password"
    r = await client.post(
        url,
        headers=auth,
        json={
            "old_password": "wrong-old-pass",
            "new_password": "NewPass12345",
        },
    )
    assert r.status_code == 400
    r = await client.post(
        url,
        headers=auth,
        json={"old_password": PASSWORD, "new_password": PASSWORD},
    )
    assert r.status_code == 400
    r = await client.post(
        url,
        headers=auth,
        json={"old_password": PASSWORD, "new_password": "short"},
    )
    assert r.status_code == 422
    r = await client.post(
        url, json={"old_password": PASSWORD, "new_password": "NewPass12345"}
    )
    assert r.status_code == 401


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}

"""Вспомогательные функции для тестов."""

API = "/api/v1"
PASSWORD = "StrongPass123"


async def register(client, login="alice", password=PASSWORD):
    return await client.post(
        f"{API}/auth/register",
        json={
            "first_name": "Test",
            "last_name": "User",
            "login": login,
            "password": password,
        },
    )


async def login_tokens(client, login="alice", password=PASSWORD) -> dict:
    """Регистрирует пользователя, входит и возвращает пару токенов."""
    await register(client, login, password)
    response = await client.post(
        f"{API}/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def headers_for(client, login: str) -> dict:
    tokens = await login_tokens(client, login)
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def make_task(client, headers, **payload) -> dict:
    payload.setdefault("title", "Task")
    response = await client.post(f"{API}/tasks", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def make_category(client, headers, name) -> int:
    response = await client.post(
        f"{API}/categories", headers=headers, json={"name": name}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def task_titles(client, headers, **params) -> list[str]:
    """Названия задач из списка с заданными query-параметрами."""
    response = await client.get(f"{API}/tasks", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return [task["title"] for task in response.json()["items"]]

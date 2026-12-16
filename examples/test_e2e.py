"""E2E-тест: полный пользовательский сценарий через HTTP.

Два режима:
  * по умолчанию приложение запускается в памяти (SQLite) - ничего
    поднимать не нужно: `pytest examples`;
  * если задана E2E_BASE_URL, тест идёт по сети к уже запущенному сервису
    (например, к Docker Compose):
        E2E_BASE_URL=http://localhost:8000 pytest examples
"""

import os
import uuid

import httpx
import pytest_asyncio

API = "/api/v1"
PASSWORD = "StrongPass123"


@pytest_asyncio.fixture
async def e2e_client(client):
    base_url = os.getenv("E2E_BASE_URL")
    if base_url:
        async with httpx.AsyncClient(base_url=base_url, timeout=15) as live:
            yield live
    else:
        # in-process клиент из корневого conftest.py
        yield client


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_full_user_journey(e2e_client):
    c = e2e_client
    login = f"e2e_{uuid.uuid4().hex[:10]}"  # уникальный логин для live-режима

    # 1. Регистрация и вход
    r = await c.post(
        f"{API}/auth/register",
        json={
            "first_name": "Ivan",
            "last_name": "Petrov",
            "login": login,
            "password": PASSWORD,
        },
    )
    assert r.status_code == 201
    r = await c.post(
        f"{API}/auth/login", json={"login": login, "password": PASSWORD}
    )
    assert r.status_code == 200
    tokens = r.json()
    h = _bearer(tokens["access_token"])
    assert (await c.get(f"{API}/auth/me", headers=h)).json()["login"] == login

    # 2. Категории
    work = (
        await c.post(f"{API}/categories", headers=h, json={"name": "Work"})
    ).json()
    home = (
        await c.post(f"{API}/categories", headers=h, json={"name": "Home"})
    ).json()

    # 3. Задачи с разными приоритетами, сроками и категориями
    specs = [
        ("Report", "high", "2030-03-01T09:00:00Z", work["id"]),
        ("Groceries", "low", None, home["id"]),
        ("Call boss", "medium", "2029-12-01T09:00:00Z", work["id"]),
        ("Laundry", "low", "2030-01-15T09:00:00Z", home["id"]),
    ]
    ids = {}
    for title, priority, due, cat in specs:
        r = await c.post(
            f"{API}/tasks",
            headers=h,
            json={
                "title": title,
                "priority": priority,
                "due_date": due,
                "category_id": cat,
            },
        )
        assert r.status_code == 201, r.text
        ids[title] = r.json()["id"]

    # 4. Фильтры, сортировка, пагинация
    r = await c.get(
        f"{API}/tasks", headers=h, params={"category_id": work["id"]}
    )
    assert {t["title"] for t in r.json()["items"]} == {"Report", "Call boss"}

    r = await c.get(
        f"{API}/tasks",
        headers=h,
        params={"sort_by": "priority", "order": "desc"},
    )
    assert r.json()["items"][0]["title"] == "Report"

    r = await c.get(
        f"{API}/tasks",
        headers=h,
        params={"sort_by": "due_date", "order": "asc"},
    )
    assert [t["title"] for t in r.json()["items"]] == [
        "Call boss",
        "Laundry",
        "Report",
        "Groceries",
    ]

    r = await c.get(f"{API}/tasks", headers=h, params={"page": 2, "size": 3})
    page = r.json()
    assert (
        page["total"] == 4 and page["pages"] == 2 and len(page["items"]) == 1
    )

    # 5. Отметка выполнения и фильтр по статусу
    r = await c.patch(
        f"{API}/tasks/{ids['Report']}/status",
        headers=h,
        json={"status": "completed"},
    )
    assert r.json()["completed_at"] is not None
    r = await c.get(f"{API}/tasks", headers=h, params={"status": "completed"})
    assert [t["title"] for t in r.json()["items"]] == ["Report"]
    r = await c.get(f"{API}/tasks", headers=h, params={"status": "pending"})
    assert r.json()["total"] == 3

    # 6. Редактирование и удаление
    r = await c.patch(
        f"{API}/tasks/{ids['Laundry']}",
        headers=h,
        json={"title": "Do laundry"},
    )
    assert r.json()["title"] == "Do laundry"
    assert (
        await c.delete(f"{API}/tasks/{ids['Groceries']}", headers=h)
    ).status_code == 204
    assert (
        await c.get(f"{API}/tasks/{ids['Groceries']}", headers=h)
    ).status_code == 404

    # 7. Удаление категории не удаляет задачи
    assert (
        await c.delete(f"{API}/categories/{home['id']}", headers=h)
    ).status_code == 204
    r = await c.get(f"{API}/tasks/{ids['Laundry']}", headers=h)
    assert r.status_code == 200 and r.json()["category"] is None

    # 8. Обновление токена (ротация)
    r = await c.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 200
    new_tokens = r.json()
    r = await c.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert r.status_code == 401  # старый refresh больше не действует

    # 9. Смена пароля отзывает токены; вход с новым паролем
    # (после reuse-обнаружения сессии отозваны, поэтому входим заново)
    r = await c.post(
        f"{API}/auth/login", json={"login": login, "password": PASSWORD}
    )
    h = _bearer(r.json()["access_token"])
    new_password = "NewStrongPass456"
    r = await c.post(
        f"{API}/auth/change-password",
        headers=h,
        json={"old_password": PASSWORD, "new_password": new_password},
    )
    assert r.status_code == 204
    assert (await c.get(f"{API}/auth/me", headers=h)).status_code == 401
    assert (
        await c.get(
            f"{API}/auth/me", headers=_bearer(new_tokens["access_token"])
        )
    ).status_code == 401
    r = await c.post(
        f"{API}/auth/login", json={"login": login, "password": new_password}
    )
    assert r.status_code == 200

    # 10. Выход
    final = r.json()
    r = await c.post(
        f"{API}/auth/logout", json={"refresh_token": final["refresh_token"]}
    )
    assert r.status_code == 204
    r = await c.post(
        f"{API}/auth/refresh", json={"refresh_token": final["refresh_token"]}
    )
    assert r.status_code == 401

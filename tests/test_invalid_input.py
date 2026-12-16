"""Невалидные данные и защита от SQL-инъекций."""

from sqlalchemy import inspect

from tests.helpers import API, PASSWORD, make_task, register, task_titles

# Типичные строки для SQL-инъекций
INJECTIONS = (
    "' OR '1'='1",
    "'; DROP TABLE tasks; --",
    '" OR ""="',
    "admin'--",
    "1; DELETE FROM users",
)


async def _tables(engine) -> set[str]:
    async with engine.connect() as conn:
        return await conn.run_sync(lambda c: set(inspect(c).get_table_names()))


async def test_sql_injection_in_login_does_not_authenticate(client, engine):
    await register(client, "alice")
    for payload in INJECTIONS:
        r = await client.post(
            f"{API}/auth/login", json={"login": payload, "password": payload}
        )
        assert r.status_code == 401, payload
        r = await client.post(
            f"{API}/auth/login", json={"login": "alice", "password": payload}
        )
        assert r.status_code == 401, payload
    assert {"users", "tasks"} <= await _tables(engine)


async def test_sql_injection_in_register_is_rejected_by_validation(client):
    for payload in INJECTIONS:
        r = await register(client, login=payload)
        assert r.status_code == 422, payload


async def test_sql_injection_in_task_fields_is_stored_as_plain_text(
    client, auth, engine
):
    for payload in INJECTIONS:
        task = await make_task(
            client, auth, title=payload, description=payload
        )
        assert task["title"] == payload
    # служебные таблицы целы, данные на месте
    assert {"users", "tasks", "categories"} <= await _tables(engine)
    r = await client.get(f"{API}/tasks", headers=auth, params={"size": 100})
    assert r.json()["total"] == len(INJECTIONS)


async def test_sql_injection_in_search_filter(client, auth, engine):
    await make_task(client, auth, title="normal task")
    for payload in INJECTIONS:
        assert await task_titles(client, auth, search=payload) == []
    # поиск по тексту инъекции находит только задачу с этим текстом
    await make_task(client, auth, title="' OR '1'='1")
    assert await task_titles(client, auth, search="' OR '1'='1") == [
        "' OR '1'='1"
    ]
    assert "tasks" in await _tables(engine)


async def test_malformed_requests_return_422(client, auth):
    # тело не JSON
    r = await client.post(
        f"{API}/tasks",
        headers={**auth, "Content-Type": "application/json"},
        content="{not json",
    )
    assert r.status_code == 422
    # неверные типы параметров пути и запроса
    assert (
        await client.get(f"{API}/tasks/1.5", headers=auth)
    ).status_code == 422
    r = await client.get(
        f"{API}/tasks", headers=auth, params={"category_id": "x"}
    )
    assert r.status_code == 422
    # слишком длинные значения
    r = await client.post(
        f"{API}/tasks",
        headers=auth,
        json={"title": "ok", "description": "x" * 10_001},
    )
    assert r.status_code == 422
    r = await client.get(f"{API}/tasks", headers=auth, params={"search": ""})
    assert r.status_code == 422


async def test_unicode_and_emoji_are_supported(client, auth):
    task = await make_task(
        client, auth, title="Сдать проект ✅", description="日本語"
    )
    assert task["title"] == "Сдать проект ✅"
    assert await task_titles(client, auth, search="проект") == [
        "Сдать проект ✅"
    ]


async def test_login_with_invalid_credentials_format(client):
    await register(client)
    r = await client.post(f"{API}/auth/login", json={"login": "alice"})
    assert r.status_code == 422
    r = await client.post(
        f"{API}/auth/login", json={"login": "alice", "password": "x" * 500}
    )
    assert r.status_code == 422
    r = await client.post(
        f"{API}/auth/login", json={"login": " ALICE ", "password": PASSWORD}
    )
    assert r.status_code == 200  # логин нормализуется

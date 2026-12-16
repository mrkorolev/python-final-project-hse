"""Тесты категорий."""

from tests.helpers import API, make_category


async def create(client, headers, name):
    return await client.post(
        f"{API}/categories", headers=headers, json={"name": name}
    )


async def test_requires_auth(client):
    assert (await client.get(f"{API}/categories")).status_code == 401
    r = await client.post(f"{API}/categories", json={"name": "x"})
    assert r.status_code == 401


async def test_create_list_get(client, auth):
    r = await create(client, auth, "Work")
    assert r.status_code == 201
    cid = r.json()["id"]
    await create(client, auth, "Home")
    listing = await client.get(f"{API}/categories", headers=auth)
    assert [c["name"] for c in listing.json()] == ["Home", "Work"]
    one = await client.get(f"{API}/categories/{cid}", headers=auth)
    assert one.json()["name"] == "Work"


async def test_validation_and_duplicates(client, auth, auth2):
    assert (await create(client, auth, "")).status_code == 422
    assert (await create(client, auth, "   ")).status_code == 422
    assert (await create(client, auth, "x" * 101)).status_code == 422
    assert (await create(client, auth, "Work")).status_code == 201
    assert (await create(client, auth, "Work")).status_code == 409
    # у другого пользователя то же имя допустимо
    assert (await create(client, auth2, "Work")).status_code == 201


async def test_update(client, auth):
    cid = await make_category(client, auth, "Work")
    await create(client, auth, "Home")
    url = f"{API}/categories/{cid}"
    r = await client.put(url, headers=auth, json={"name": "Office"})
    assert r.status_code == 200 and r.json()["name"] == "Office"
    # то же имя для той же категории - не конфликт
    r = await client.put(url, headers=auth, json={"name": "Office"})
    assert r.status_code == 200
    # имя другой категории - конфликт
    r = await client.put(url, headers=auth, json={"name": "Home"})
    assert r.status_code == 409
    r = await client.put(
        f"{API}/categories/9999", headers=auth, json={"name": "X"}
    )
    assert r.status_code == 404


async def test_delete_keeps_tasks_without_category(client, auth):
    cid = await make_category(client, auth, "Work")
    created = await client.post(
        f"{API}/tasks", headers=auth, json={"title": "T", "category_id": cid}
    )
    tid = created.json()["id"]
    r = await client.delete(f"{API}/categories/{cid}", headers=auth)
    assert r.status_code == 204
    r = await client.get(f"{API}/categories/{cid}", headers=auth)
    assert r.status_code == 404
    task = (await client.get(f"{API}/tasks/{tid}", headers=auth)).json()
    assert task["category_id"] is None and task["category"] is None
    r = await client.delete(f"{API}/categories/{cid}", headers=auth)
    assert r.status_code == 404


async def test_isolation_between_users(client, auth, auth2):
    cid = await make_category(client, auth, "Private")
    url = f"{API}/categories/{cid}"
    assert (await client.get(url, headers=auth2)).status_code == 404
    r = await client.put(url, headers=auth2, json={"name": "Hack"})
    assert r.status_code == 404
    assert (await client.delete(url, headers=auth2)).status_code == 404
    assert (await client.get(f"{API}/categories", headers=auth2)).json() == []

"""Тесты задач: CRUD, статусы, пагинация, фильтры, сортировка."""

from tests.helpers import API, make_category, make_task, task_titles


async def test_all_endpoints_require_auth(client):
    assert (await client.get(f"{API}/tasks")).status_code == 401
    r = await client.post(f"{API}/tasks", json={"title": "x"})
    assert r.status_code == 401
    assert (await client.get(f"{API}/tasks/1")).status_code == 401
    r = await client.put(f"{API}/tasks/1", json={"title": "x"})
    assert r.status_code == 401
    r = await client.patch(f"{API}/tasks/1", json={"title": "x"})
    assert r.status_code == 401
    r = await client.patch(
        f"{API}/tasks/1/status", json={"status": "completed"}
    )
    assert r.status_code == 401
    assert (await client.delete(f"{API}/tasks/1")).status_code == 401


# ---------- создание и чтение ----------
async def test_create_minimal_uses_defaults(client, auth):
    task = await make_task(client, auth, title="Buy milk")
    assert task["status"] == "pending"
    assert task["priority"] == "medium"
    assert task["category"] is None and task["due_date"] is None
    assert task["completed_at"] is None


async def test_create_full(client, auth):
    cid = await make_category(client, auth, "Work")
    task = await make_task(
        client,
        auth,
        title="  Report  ",
        description="Quarterly",
        category_id=cid,
        priority="high",
        due_date="2030-01-01T10:00:00Z",
    )
    assert task["title"] == "Report"  # пробелы обрезаны
    assert task["category"] == {"id": cid, "name": "Work"}
    assert task["priority"] == "high"
    assert task["due_date"].startswith("2030-01-01T10:00:00")


async def test_create_completed_sets_completed_at(client, auth):
    task = await make_task(client, auth, status="completed")
    assert task["status"] == "completed" and task["completed_at"] is not None


async def test_create_validation(client, auth):
    invalid_bodies = (
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "ok", "priority": "urgent"},
        {"title": "ok", "status": "done"},
        {"title": "ok", "due_date": "not-a-date"},
        {"title": 123},
        {"title": None},
        {},
    )
    for body in invalid_bodies:
        r = await client.post(f"{API}/tasks", headers=auth, json=body)
        assert r.status_code == 422, body


async def test_create_with_foreign_or_missing_category(client, auth, auth2):
    foreign = await make_category(client, auth2, "Bob's")
    for cid in (foreign, 9999):
        r = await client.post(
            f"{API}/tasks",
            headers=auth,
            json={"title": "x", "category_id": cid},
        )
        assert r.status_code == 404


async def test_get_task_404_and_bad_id(client, auth):
    task = await make_task(client, auth)
    r = await client.get(f"{API}/tasks/{task['id']}", headers=auth)
    assert r.json()["id"] == task["id"]
    assert (
        await client.get(f"{API}/tasks/9999", headers=auth)
    ).status_code == 404
    assert (
        await client.get(f"{API}/tasks/abc", headers=auth)
    ).status_code == 422


async def test_users_cannot_access_foreign_tasks(client, auth, auth2):
    tid = (await make_task(client, auth, title="secret"))["id"]
    url = f"{API}/tasks/{tid}"
    assert (await client.get(url, headers=auth2)).status_code == 404
    r = await client.put(url, headers=auth2, json={"title": "x"})
    assert r.status_code == 404
    r = await client.patch(url, headers=auth2, json={"title": "x"})
    assert r.status_code == 404
    r = await client.patch(
        f"{url}/status", headers=auth2, json={"status": "completed"}
    )
    assert r.status_code == 404
    assert (await client.delete(url, headers=auth2)).status_code == 404
    assert (await client.get(f"{API}/tasks", headers=auth2)).json()[
        "total"
    ] == 0
    assert (await client.get(url, headers=auth)).json()["title"] == "secret"


# ---------- изменение ----------
async def test_put_replaces_task(client, auth):
    cid = await make_category(client, auth, "Work")
    tid = (
        await make_task(
            client,
            auth,
            title="Old",
            description="d",
            category_id=cid,
            priority="high",
        )
    )["id"]
    r = await client.put(
        f"{API}/tasks/{tid}",
        headers=auth,
        json={"title": "New", "priority": "low"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "New" and body["priority"] == "low"
    # не переданные поля сброшены
    assert body["description"] is None and body["category_id"] is None


async def test_put_validation_and_category_check(client, auth, auth2):
    tid = (await make_task(client, auth))["id"]
    url = f"{API}/tasks/{tid}"
    assert (
        await client.put(url, headers=auth, json={"title": ""})
    ).status_code == 422
    foreign = await make_category(client, auth2, "x")
    r = await client.put(
        url, headers=auth, json={"title": "ok", "category_id": foreign}
    )
    assert r.status_code == 404


async def test_patch_updates_only_given_fields(client, auth):
    cid = await make_category(client, auth, "Work")
    tid = (
        await make_task(
            client, auth, title="Keep", category_id=cid, priority="high"
        )
    )["id"]
    url = f"{API}/tasks/{tid}"
    r = await client.patch(url, headers=auth, json={"description": "added"})
    body = r.json()
    assert r.status_code == 200
    assert body["title"] == "Keep" and body["priority"] == "high"
    assert body["category_id"] == cid and body["description"] == "added"
    # category_id можно обнулить явно
    r = await client.patch(url, headers=auth, json={"category_id": None})
    assert r.json()["category"] is None


async def test_patch_rejects_null_for_required_fields(client, auth):
    tid = (await make_task(client, auth))["id"]
    for field in ("title", "status", "priority"):
        r = await client.patch(
            f"{API}/tasks/{tid}", headers=auth, json={field: None}
        )
        assert r.status_code == 422, field


async def test_patch_status_and_category_check(client, auth):
    tid = (await make_task(client, auth))["id"]
    url = f"{API}/tasks/{tid}"
    r = await client.patch(url, headers=auth, json={"status": "completed"})
    assert r.json()["completed_at"] is not None
    r = await client.patch(url, headers=auth, json={"category_id": 9999})
    assert r.status_code == 404


async def test_change_status_toggle(client, auth):
    tid = (await make_task(client, auth))["id"]
    url = f"{API}/tasks/{tid}/status"
    done = (
        await client.patch(url, headers=auth, json={"status": "completed"})
    ).json()
    assert done["status"] == "completed" and done["completed_at"] is not None
    # повторная отметка не сдвигает время выполнения
    again = (
        await client.patch(url, headers=auth, json={"status": "completed"})
    ).json()
    assert again["completed_at"] == done["completed_at"]
    undone = (
        await client.patch(url, headers=auth, json={"status": "pending"})
    ).json()
    assert undone["status"] == "pending" and undone["completed_at"] is None
    r = await client.patch(url, headers=auth, json={"status": "bogus"})
    assert r.status_code == 422
    r = await client.patch(
        f"{API}/tasks/9999/status", headers=auth, json={"status": "pending"}
    )
    assert r.status_code == 404


async def test_delete_task(client, auth):
    tid = (await make_task(client, auth))["id"]
    url = f"{API}/tasks/{tid}"
    assert (await client.delete(url, headers=auth)).status_code == 204
    assert (await client.get(url, headers=auth)).status_code == 404
    assert (await client.delete(url, headers=auth)).status_code == 404


# ---------- список: пагинация ----------
async def test_pagination(client, auth):
    for i in range(5):
        await make_task(client, auth, title=f"t{i}")
    r = await client.get(
        f"{API}/tasks", headers=auth, params={"page": 1, "size": 2}
    )
    data = r.json()
    assert (data["total"], data["pages"], data["page"], data["size"]) == (
        5,
        3,
        1,
        2,
    )
    assert len(data["items"]) == 2
    last = await client.get(
        f"{API}/tasks", headers=auth, params={"page": 3, "size": 2}
    )
    assert len(last.json()["items"]) == 1
    beyond = await client.get(
        f"{API}/tasks", headers=auth, params={"page": 9, "size": 2}
    )
    assert beyond.json()["items"] == [] and beyond.json()["total"] == 5
    # страницы не пересекаются и покрывают все задачи
    seen = []
    for page in (1, 2, 3):
        seen += await task_titles(client, auth, page=page, size=2)
    assert sorted(seen) == [f"t{i}" for i in range(5)]


async def test_pagination_validation_and_empty(client, auth):
    for params in ({"page": 0}, {"size": 0}, {"size": 101}, {"page": "x"}):
        r = await client.get(f"{API}/tasks", headers=auth, params=params)
        assert r.status_code == 422
    r = await client.get(f"{API}/tasks", headers=auth)
    assert r.json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "size": 10,
        "pages": 0,
    }


# ---------- список: фильтры ----------
async def test_filter_by_status(client, auth):
    await make_task(client, auth, title="open")
    await make_task(client, auth, title="done", status="completed")
    assert await task_titles(client, auth, status="completed") == ["done"]
    assert await task_titles(client, auth, status="pending") == ["open"]
    r = await client.get(
        f"{API}/tasks", headers=auth, params={"status": "zzz"}
    )
    assert r.status_code == 422


async def test_filter_by_category(client, auth):
    work = await make_category(client, auth, "Work")
    home = await make_category(client, auth, "Home")
    await make_task(client, auth, title="w", category_id=work)
    await make_task(client, auth, title="h", category_id=home)
    await make_task(client, auth, title="none")
    assert await task_titles(client, auth, category_id=work) == ["w"]
    assert await task_titles(client, auth, category_id=home) == ["h"]


async def test_filter_by_priority_and_search(client, auth):
    await make_task(client, auth, title="Pay rent", priority="high")
    await make_task(
        client,
        auth,
        title="Walk dog",
        description="in the PARK",
        priority="low",
    )
    await make_task(client, auth, title="100% done", priority="low")
    assert await task_titles(client, auth, priority="high") == ["Pay rent"]
    assert await task_titles(client, auth, search="park") == ["Walk dog"]
    assert await task_titles(client, auth, search="RENT") == ["Pay rent"]
    # спецсимволы LIKE экранируются
    assert await task_titles(client, auth, search="%") == ["100% done"]


async def test_combined_filters_and_total(client, auth):
    work = await make_category(client, auth, "Work")
    await make_task(
        client, auth, title="a", category_id=work, status="completed"
    )
    await make_task(client, auth, title="b", category_id=work)
    await make_task(client, auth, title="c", status="completed")
    r = await client.get(
        f"{API}/tasks",
        headers=auth,
        params={"category_id": work, "status": "completed"},
    )
    data = r.json()
    assert [t["title"] for t in data["items"]] == ["a"] and data["total"] == 1


# ---------- список: сортировка ----------
async def test_sort_by_priority(client, auth):
    await make_task(client, auth, title="low", priority="low")
    await make_task(client, auth, title="high", priority="high")
    await make_task(client, auth, title="mid", priority="medium")
    desc = await task_titles(client, auth, sort_by="priority", order="desc")
    asc = await task_titles(client, auth, sort_by="priority", order="asc")
    assert desc == ["high", "mid", "low"]
    assert asc == ["low", "mid", "high"]


async def test_sort_by_due_date_nulls_last(client, auth):
    await make_task(client, auth, title="no-date")
    await make_task(
        client, auth, title="late", due_date="2031-01-01T00:00:00Z"
    )
    await make_task(
        client, auth, title="soon", due_date="2029-01-01T00:00:00Z"
    )
    asc = await task_titles(client, auth, sort_by="due_date", order="asc")
    desc = await task_titles(client, auth, sort_by="due_date", order="desc")
    assert asc == ["soon", "late", "no-date"]
    assert desc == ["late", "soon", "no-date"]


async def test_sort_by_title_and_invalid_sort(client, auth):
    for name in ("b", "c", "a"):
        await make_task(client, auth, title=name)
    ordered = await task_titles(client, auth, sort_by="title", order="asc")
    assert ordered == ["a", "b", "c"]
    # по умолчанию новые задачи идут первыми
    assert (await task_titles(client, auth))[0] == "a"
    for bad in ({"sort_by": "id"}, {"order": "sideways"}):
        r = await client.get(f"{API}/tasks", headers=auth, params=bad)
        assert r.status_code == 422

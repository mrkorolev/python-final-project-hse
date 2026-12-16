"""Бизнес-логика задач: CRUD, статусы, фильтры, сортировка, пагинация."""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, UnprocessableError
from app.core.utils import utcnow
from app.models import Category, Task, TaskStatus
from app.schemas.task import TaskCreate, TaskPatch

SortBy = Literal["created_at", "due_date", "priority", "title"]
Order = Literal["asc", "desc"]

# Приоритет хранится строкой, поэтому для сортировки переводим его в число
PRIORITY_RANK = case(
    {"low": 1, "medium": 2, "high": 3}, value=Task.priority, else_=0
)
SORT_COLUMNS = {
    "created_at": Task.created_at,
    "due_date": Task.due_date,
    "priority": PRIORITY_RANK,
    "title": Task.title,
}


@dataclass
class TaskFilters:
    """Параметры фильтрации и сортировки списка задач."""

    status: str | None = None
    category_id: int | None = None
    priority: str | None = None
    search: str | None = None
    sort_by: SortBy = "created_at"
    order: Order = "desc"


async def get_task(
    db: AsyncSession, user_id: int, task_id: int, reload: bool = False
) -> Task:
    """Возвращает задачу пользователя или 404.

    reload=True принудительно перечитывает объект из БД (вместе с
    категорией) - нужно после изменений.
    """
    stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
    if reload:
        stmt = stmt.execution_options(populate_existing=True)
    task = await db.scalar(stmt)
    if task is None:
        raise NotFoundError("Task not found")
    return task


async def _ensure_category(
    db: AsyncSession, user_id: int, category_id: int | None
) -> None:
    """Проверяет, что категория существует и принадлежит пользователю."""
    if category_id is None:
        return
    found = await db.scalar(
        select(Category.id).where(
            Category.id == category_id, Category.user_id == user_id
        )
    )
    if found is None:
        raise NotFoundError("Category not found")


def _apply_status(task: Task, new_status: str) -> None:
    """Меняет статус и ведёт учёт времени выполнения."""
    if new_status == TaskStatus.completed.value:
        if task.status != new_status or task.completed_at is None:
            task.completed_at = utcnow()
    else:
        task.completed_at = None
    task.status = new_status


async def list_tasks(
    db: AsyncSession,
    user_id: int,
    page: int,
    size: int,
    filters: TaskFilters,
) -> tuple[list[Task], int]:
    """Возвращает (задачи страницы, общее число подходящих задач)."""
    conditions = [Task.user_id == user_id]
    if filters.status is not None:
        conditions.append(Task.status == filters.status)
    if filters.category_id is not None:
        conditions.append(Task.category_id == filters.category_id)
    if filters.priority is not None:
        conditions.append(Task.priority == filters.priority)
    if filters.search:
        # autoescape экранирует % и _, значения всегда передаются
        # параметрами (защита от SQL-инъекций)
        conditions.append(
            Task.title.icontains(filters.search, autoescape=True)
            | Task.description.icontains(filters.search, autoescape=True)
        )

    total = await db.scalar(select(func.count(Task.id)).where(*conditions))

    column = SORT_COLUMNS[filters.sort_by]
    ordering = column.asc() if filters.order == "asc" else column.desc()
    if filters.sort_by == "due_date":
        ordering = ordering.nulls_last()  # без срока - всегда в конце

    result = await db.scalars(
        select(Task)
        .where(*conditions)
        .order_by(ordering, Task.id.asc())  # id - для стабильных страниц
        .limit(size)
        .offset((page - 1) * size)
    )
    return list(result.unique()), total or 0


async def create_task(
    db: AsyncSession, user_id: int, data: TaskCreate
) -> Task:
    await _ensure_category(db, user_id, data.category_id)
    task = Task(
        user_id=user_id,
        title=data.title,
        description=data.description,
        category_id=data.category_id,
        priority=data.priority,
        due_date=data.due_date,
    )
    _apply_status(task, data.status)
    db.add(task)
    await db.commit()
    return await get_task(db, user_id, task.id, reload=True)


async def replace_task(
    db: AsyncSession, user_id: int, task_id: int, data: TaskCreate
) -> Task:
    """PUT: полная замена полей задачи."""
    task = await get_task(db, user_id, task_id)
    await _ensure_category(db, user_id, data.category_id)
    task.title = data.title
    task.description = data.description
    task.category_id = data.category_id
    task.priority = data.priority
    task.due_date = data.due_date
    _apply_status(task, data.status)
    await db.commit()
    return await get_task(db, user_id, task_id, reload=True)


async def patch_task(
    db: AsyncSession, user_id: int, task_id: int, data: TaskPatch
) -> Task:
    """PATCH: меняются только поля, присутствующие в запросе."""
    task = await get_task(db, user_id, task_id)
    changes = data.model_dump(exclude_unset=True)
    for field in ("title", "status", "priority"):
        if field in changes and changes[field] is None:
            raise UnprocessableError(f"{field} cannot be null")
    if "category_id" in changes:
        await _ensure_category(db, user_id, changes["category_id"])
    new_status = changes.pop("status", None)
    for field, value in changes.items():
        setattr(task, field, value)
    if new_status is not None:
        _apply_status(task, new_status)
    await db.commit()
    return await get_task(db, user_id, task_id, reload=True)


async def change_status(
    db: AsyncSession, user_id: int, task_id: int, new_status: str
) -> Task:
    """Отметка выполнения: pending <-> completed."""
    task = await get_task(db, user_id, task_id)
    _apply_status(task, new_status)
    await db.commit()
    return await get_task(db, user_id, task_id, reload=True)


async def delete_task(db: AsyncSession, user_id: int, task_id: int) -> None:
    task = await get_task(db, user_id, task_id)
    await db.delete(task)
    await db.commit()

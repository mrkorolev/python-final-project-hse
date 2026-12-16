"""Эндпойнты задач."""

import math

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models import TaskPriority, TaskStatus
from app.schemas.task import (
    Page,
    TaskCreate,
    TaskOut,
    TaskPatch,
    TaskStatusUpdate,
)
from app.services import tasks as task_service
from app.services.tasks import Order, SortBy, TaskFilters

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskOut])
async def list_tasks(
    db: DbSession,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    status_filter: TaskStatus | None = Query(None, alias="status"),
    category_id: int | None = None,
    priority: TaskPriority | None = None,
    search: str | None = Query(None, min_length=1, max_length=100),
    sort_by: SortBy = "created_at",
    order: Order = "desc",
):
    """Список задач: пагинация, фильтры по статусу/категории/приоритету,
    поиск по тексту, сортировка по приоритету и сроку."""
    filters = TaskFilters(
        status=status_filter.value if status_filter else None,
        category_id=category_id,
        priority=priority.value if priority else None,
        search=search,
        sort_by=sort_by,
        order=order,
    )
    items, total = await task_service.list_tasks(
        db, user.id, page, size, filters
    )
    return Page[TaskOut](
        items=[TaskOut.model_validate(task) for task in items],
        total=total,
        page=page,
        size=size,
        pages=math.ceil(total / size),
    )


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, db: DbSession, user: CurrentUser):
    return await task_service.create_task(db, user.id, payload)


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db: DbSession, user: CurrentUser):
    return await task_service.get_task(db, user.id, task_id)


@router.put("/{task_id}", response_model=TaskOut)
async def replace_task(
    task_id: int, payload: TaskCreate, db: DbSession, user: CurrentUser
):
    """Полная замена задачи: пропущенные необязательные поля сбрасываются."""
    return await task_service.replace_task(db, user.id, task_id, payload)


@router.patch("/{task_id}", response_model=TaskOut)
async def patch_task(
    task_id: int, payload: TaskPatch, db: DbSession, user: CurrentUser
):
    """Частичное изменение: обновляются только переданные поля."""
    return await task_service.patch_task(db, user.id, task_id, payload)


@router.patch("/{task_id}/status", response_model=TaskOut)
async def change_status(
    task_id: int, payload: TaskStatusUpdate, db: DbSession, user: CurrentUser
):
    """Отметка выполнения задачи."""
    return await task_service.change_status(
        db, user.id, task_id, payload.status
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: int, db: DbSession, user: CurrentUser):
    await task_service.delete_task(db, user.id, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

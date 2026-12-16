"""Схемы задач и постраничного ответа."""

from datetime import datetime
from typing import Annotated, Generic, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.core.utils import as_utc
from app.models.task import TaskPriority, TaskStatus
from app.schemas.category import CategoryOut

T = TypeVar("T")

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class TaskCreate(BaseModel):
    """Тело POST и PUT (PUT - полная замена, пропущенное сбрасывается)."""

    model_config = ConfigDict(use_enum_values=True)

    title: Title
    description: str | None = Field(None, max_length=10_000)
    category_id: int | None = None
    status: TaskStatus = TaskStatus.pending
    priority: TaskPriority = TaskPriority.medium
    due_date: datetime | None = None

    _utc = field_validator("due_date")(as_utc)


class TaskPatch(BaseModel):
    """Тело PATCH: меняются только переданные поля."""

    model_config = ConfigDict(use_enum_values=True)

    title: Title | None = None
    description: str | None = Field(None, max_length=10_000)
    category_id: int | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: datetime | None = None

    _utc = field_validator("due_date")(as_utc)


class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    status: TaskStatus


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    category_id: int | None
    category: CategoryOut | None
    status: TaskStatus
    priority: TaskPriority
    due_date: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class Page(BaseModel, Generic[T]):
    """Универсальный постраничный ответ."""

    items: list[T]
    total: int
    page: int
    size: int
    pages: int

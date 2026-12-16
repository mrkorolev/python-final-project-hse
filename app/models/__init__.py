"""Импорт всех моделей нужен, чтобы они попали в Base.metadata."""

from app.models.category import Category
from app.models.task import Task, TaskPriority, TaskStatus
from app.models.token import RefreshToken
from app.models.user import User

__all__ = [
    "Category",
    "RefreshToken",
    "Task",
    "TaskPriority",
    "TaskStatus",
    "User",
]

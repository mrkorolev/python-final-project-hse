"""Бизнес-логика категорий."""

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import Category, Task


async def get_category(
    db: AsyncSession, user_id: int, category_id: int
) -> Category:
    """Возвращает категорию пользователя или 404 (чужие не видны)."""
    category = await db.scalar(
        select(Category).where(
            Category.id == category_id, Category.user_id == user_id
        )
    )
    if category is None:
        raise NotFoundError("Category not found")
    return category


async def _ensure_unique(
    db: AsyncSession, user_id: int, name: str, exclude_id: int | None = None
) -> None:
    stmt = select(Category.id).where(
        Category.user_id == user_id, Category.name == name
    )
    if exclude_id is not None:
        stmt = stmt.where(Category.id != exclude_id)
    if await db.scalar(stmt) is not None:
        raise ConflictError("Category with this name already exists")


async def list_categories(db: AsyncSession, user_id: int) -> list[Category]:
    result = await db.scalars(
        select(Category)
        .where(Category.user_id == user_id)
        .order_by(Category.name)
    )
    return list(result)


async def create_category(
    db: AsyncSession, user_id: int, name: str
) -> Category:
    await _ensure_unique(db, user_id, name)
    category = Category(name=name, user_id=user_id)
    db.add(category)
    await db.commit()
    return category


async def rename_category(
    db: AsyncSession, user_id: int, category_id: int, name: str
) -> Category:
    category = await get_category(db, user_id, category_id)
    await _ensure_unique(db, user_id, name, exclude_id=category.id)
    category.name = name
    await db.commit()
    return category


async def delete_category(
    db: AsyncSession, user_id: int, category_id: int
) -> None:
    """Удаляет категорию; её задачи остаются, но без категории."""
    category = await get_category(db, user_id, category_id)
    await db.execute(
        update(Task)
        .where(Task.category_id == category.id)
        .values(category_id=None)
    )
    await db.execute(delete(Category).where(Category.id == category.id))
    await db.commit()

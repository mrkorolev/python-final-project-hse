"""Эндпойнты категорий (CRUD)."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.category import CategoryIn, CategoryOut
from app.services import categories as category_service

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
async def list_categories(db: DbSession, user: CurrentUser):
    return await category_service.list_categories(db, user.id)


@router.post(
    "", response_model=CategoryOut, status_code=status.HTTP_201_CREATED
)
async def create_category(
    payload: CategoryIn, db: DbSession, user: CurrentUser
):
    return await category_service.create_category(db, user.id, payload.name)


@router.get("/{category_id}", response_model=CategoryOut)
async def get_category(category_id: int, db: DbSession, user: CurrentUser):
    return await category_service.get_category(db, user.id, category_id)


@router.put("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int, payload: CategoryIn, db: DbSession, user: CurrentUser
):
    return await category_service.rename_category(
        db, user.id, category_id, payload.name
    )


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: int, db: DbSession, user: CurrentUser):
    """Удаляет категорию; её задачи остаются без категории."""
    await category_service.delete_category(db, user.id, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

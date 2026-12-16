"""Эндпойнты регистрации, входа и управления токенами."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.auth import (
    LoginRequest,
    PasswordChange,
    RefreshRequest,
    TokenPair,
    UserCreate,
    UserOut,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register", response_model=UserOut, status_code=status.HTTP_201_CREATED
)
async def register(payload: UserCreate, db: DbSession):
    """Регистрация. Логин нечувствителен к регистру."""
    return await auth_service.register_user(db, payload)


@router.post("/login", response_model=TokenPair)
async def login(payload: LoginRequest, db: DbSession):
    """Аутентификация: возвращает пару access + refresh токенов."""
    return await auth_service.authenticate(db, payload.login, payload.password)


@router.post("/refresh", response_model=TokenPair)
async def refresh(payload: RefreshRequest, db: DbSession):
    """Обновление токена (с ротацией refresh-токена)."""
    return await auth_service.refresh_tokens(db, payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshRequest, db: DbSession):
    """Выход: отзыв refresh-токена."""
    await auth_service.logout(db, payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: PasswordChange, db: DbSession, user: CurrentUser
):
    """Смена пароля; все выданные токены перестают действовать."""
    await auth_service.change_password(
        db, user, payload.old_password, payload.new_password
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    """Данные текущего пользователя."""
    return user

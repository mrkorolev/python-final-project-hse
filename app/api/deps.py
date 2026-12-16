"""Общие зависимости эндпойнтов: сессия БД и текущий пользователь."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.core.security import TokenError, decode_token
from app.db.session import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    db: DbSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> User:
    """Определяет пользователя по access-токену из заголовка."""
    if credentials is None:
        raise UnauthorizedError()
    try:
        payload = decode_token(credentials.credentials, "access")
        user_id = int(payload["sub"])
    except TokenError, ValueError:
        raise UnauthorizedError("Invalid or expired token") from None
    user = await db.get(User, user_id)
    # Версия токена не совпала - пароль был изменён после выдачи токена
    if user is None or user.token_version != payload.get("tv"):
        raise UnauthorizedError("Invalid or expired token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

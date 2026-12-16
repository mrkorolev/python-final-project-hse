"""Бизнес-логика регистрации, входа и управления токенами."""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    UnauthorizedError,
)
from app.core.security import (
    DUMMY_HASH,
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password_async,
    verify_password_async,
)
from app.models import RefreshToken, User
from app.schemas.auth import TokenPair, UserCreate

INVALID_REFRESH = "Invalid or expired refresh token"


def _as_utc(value: datetime) -> datetime:
    # SQLite возвращает даты без часового пояса
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


async def _issue_tokens(db: AsyncSession, user: User) -> TokenPair:
    """Создаёт пару токенов и сохраняет refresh в БД."""
    settings = get_settings()
    access = create_access_token(user.id, user.token_version)
    refresh, jti, expires = create_refresh_token(user.id)
    db.add(RefreshToken(jti=jti, user_id=user.id, expires_at=expires))
    await db.commit()
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


async def _revoke_all(db: AsyncSession, user_id: int) -> None:
    """Отзывает все действующие refresh-токены пользователя."""
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked.is_(False),
        )
        .values(revoked=True)
    )


async def _get_refresh_record(
    db: AsyncSession, token: str
) -> RefreshToken | None:
    """Декодирует refresh-токен и ищет его запись в БД."""
    try:
        payload = decode_token(token, "refresh")
    except TokenError:
        raise UnauthorizedError(INVALID_REFRESH) from None
    return await db.scalar(
        select(RefreshToken).where(RefreshToken.jti == payload.get("jti"))
    )


async def register_user(db: AsyncSession, data: UserCreate) -> User:
    """Регистрирует пользователя; логин должен быть уникален."""
    taken = await db.scalar(select(User.id).where(User.login == data.login))
    if taken is not None:
        raise ConflictError("Login is already taken")
    user = User(
        first_name=data.first_name,
        last_name=data.last_name,
        login=data.login,
        password_hash=await hash_password_async(data.password),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # одновременная регистрация одного логина
        await db.rollback()
        raise ConflictError("Login is already taken") from None
    return user


async def authenticate(
    db: AsyncSession, login: str, password: str
) -> TokenPair:
    """Проверяет логин и пароль, выдаёт пару токенов."""
    user = await db.scalar(
        select(User).where(User.login == login.strip().lower())
    )
    if user is None:
        # Делаем проверку впустую, чтобы время ответа не выдавало,
        # существует ли такой логин
        await verify_password_async(password, DUMMY_HASH)
        raise UnauthorizedError("Incorrect login or password")
    if not await verify_password_async(password, user.password_hash):
        raise UnauthorizedError("Incorrect login or password")
    return await _issue_tokens(db, user)


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenPair:
    """Обновление с ротацией: старый refresh отзывается, выдаётся новый.

    Повторное предъявление уже использованного refresh-токена считается
    признаком кражи, поэтому все сессии пользователя отзываются.
    """
    record = await _get_refresh_record(db, refresh_token)
    if record is None:
        raise UnauthorizedError(INVALID_REFRESH)
    if record.revoked:
        await _revoke_all(db, record.user_id)
        await db.commit()
        raise UnauthorizedError("Refresh token has been revoked")
    if _as_utc(record.expires_at) <= datetime.now(UTC):
        raise UnauthorizedError(INVALID_REFRESH)
    user = await db.get(User, record.user_id)
    if user is None:
        raise UnauthorizedError(INVALID_REFRESH)
    record.revoked = True
    return await _issue_tokens(db, user)


async def logout(db: AsyncSession, refresh_token: str) -> None:
    """Выход: отзывает переданный refresh-токен."""
    record = await _get_refresh_record(db, refresh_token)
    if record is not None and not record.revoked:
        record.revoked = True
        await db.commit()


async def change_password(
    db: AsyncSession, user: User, old_password: str, new_password: str
) -> None:
    """Смена пароля; все ранее выданные токены перестают действовать."""
    if not await verify_password_async(old_password, user.password_hash):
        raise BadRequestError("Old password is incorrect")
    if old_password == new_password:
        raise BadRequestError("New password must differ from the old one")
    user.password_hash = await hash_password_async(new_password)
    user.token_version += 1  # обнуляет все access-токены
    await _revoke_all(db, user.id)  # и все refresh-токены
    await db.commit()

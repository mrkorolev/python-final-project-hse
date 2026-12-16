"""Хеширование паролей (Argon2) и работа с JWT-токенами."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import get_settings


class TokenError(Exception):
    """Токен повреждён, просрочен или имеет не тот тип."""


# Argon2id с рекомендуемыми параметрами библиотеки pwdlib
password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Возвращает Argon2-хеш пароля (соль входит в строку хеша)."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Проверяет пароль по хешу."""
    try:
        return password_hasher.verify(password, password_hash)
    except UnknownHashError:
        return False


async def hash_password_async(password: str) -> str:
    """Argon2 - тяжёлая CPU-операция, поэтому уводим её в поток,
    чтобы не блокировать цикл событий."""
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, password_hash: str) -> bool:
    """Асинхронная обёртка над verify_password."""
    return await asyncio.to_thread(verify_password, password, password_hash)


# Хеш для выравнивания времени ответа, если логин не найден
DUMMY_HASH = hash_password("dummy-password-for-timing")


def _encode(payload: dict) -> str:
    settings = get_settings()
    return jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )


def create_access_token(user_id: int, token_version: int) -> str:
    """Короткоживущий access-токен. Поле tv позволяет отозвать все
    выданные токены пользователя (например, при смене пароля)."""
    settings = get_settings()
    now = datetime.now(UTC)
    return _encode(
        {
            "sub": str(user_id),
            "type": "access",
            "tv": token_version,
            "iat": now,
            "exp": now
            + timedelta(minutes=settings.access_token_expire_minutes),
        }
    )


def create_refresh_token(user_id: int) -> tuple[str, str, datetime]:
    """Долгоживущий refresh-токен. Возвращает (токен, jti, срок действия)."""
    settings = get_settings()
    now = datetime.now(UTC)
    jti = str(uuid.uuid4())
    expires = now + timedelta(days=settings.refresh_token_expire_days)
    token = _encode(
        {
            "sub": str(user_id),
            "type": "refresh",
            "jti": jti,
            "iat": now,
            "exp": expires,
        }
    )
    return token, jti, expires


def decode_token(token: str, expected_type: str) -> dict:
    """Проверяет подпись, срок и тип токена; возвращает его payload."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    if payload.get("type") != expected_type:
        raise TokenError("Wrong token type")
    return payload

"""Настройки приложения (читаются из переменных окружения и файла .env)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация сервиса."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Асинхронный URL БД. По умолчанию - локальный файл SQLite,
    # в Docker Compose подставляется PostgreSQL.
    database_url: str = "sqlite+aiosqlite:///./todo.db"
    jwt_secret_key: str = "dev-only-secret-change-me-in-production-0000"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7


@lru_cache
def get_settings() -> Settings:
    """Возвращает единственный экземпляр настроек."""
    return Settings()

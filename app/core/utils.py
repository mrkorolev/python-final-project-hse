"""Мелкие общие функции."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Текущее время в UTC (с часовым поясом)."""
    return datetime.now(UTC)


def as_utc(value: datetime | None) -> datetime | None:
    """Приводит дату к UTC; "наивная" дата считается UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)

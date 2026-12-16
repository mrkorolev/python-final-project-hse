"""Точка входа: создание приложения FastAPI."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import DbSession
from app.api.v1.router import api_router
from app.core.exceptions import AppError

app = FastAPI(
    title="To-Do API",
    version="1.0.0",
    description=(
        "Бэкенд приложения для управления задачами: JWT-авторизация, "
        "задачи, категории, фильтры, сортировка и пагинация."
    ),
)
app.include_router(api_router)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Превращает доменные исключения в HTTP-ответы."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )


@app.get("/health", tags=["system"])
async def health(db: DbSession) -> dict[str, str]:
    """Проверка работоспособности сервиса и подключения к БД."""
    await db.execute(text("SELECT 1"))
    return {"status": "ok"}

"""Доменные исключения.

Сервисы не знают про HTTP: они выбрасывают эти исключения, а обработчик
в main.py превращает их в ответы с нужным статус-кодом.
"""


class AppError(Exception):
    """Базовая ошибка приложения."""

    status_code = 400
    detail = "Bad request"
    headers: dict[str, str] | None = None

    def __init__(self, detail: str | None = None) -> None:
        if detail:
            self.detail = detail
        super().__init__(self.detail)


class BadRequestError(AppError):
    status_code = 400


class UnauthorizedError(AppError):
    status_code = 401
    detail = "Not authenticated"
    headers = {"WWW-Authenticate": "Bearer"}


class NotFoundError(AppError):
    status_code = 404
    detail = "Not found"


class ConflictError(AppError):
    status_code = 409
    detail = "Conflict"


class UnprocessableError(AppError):
    status_code = 422
    detail = "Unprocessable entity"

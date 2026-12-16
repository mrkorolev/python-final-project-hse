"""Схемы категорий."""

from pydantic import BaseModel, ConfigDict

from app.schemas.auth import Name


class CategoryIn(BaseModel):
    name: Name


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str

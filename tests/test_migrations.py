"""Проверка миграций Alembic."""

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command


def test_migrations_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "migr.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(cfg, "head")
    inspector = inspect(create_engine(f"sqlite:///{db_file}"))
    tables = set(inspector.get_table_names())
    assert {"users", "refresh_tokens", "categories", "tasks"} <= tables
    task_columns = {c["name"] for c in inspector.get_columns("tasks")}
    assert {
        "id",
        "title",
        "description",
        "category_id",
        "status",
        "priority",
        "due_date",
    } <= task_columns
    user_columns = {c["name"] for c in inspector.get_columns("users")}
    assert {
        "id",
        "first_name",
        "last_name",
        "login",
        "password_hash",
    } <= user_columns

    command.check(cfg)  # модели и миграции не расходятся

    command.downgrade(cfg, "base")
    after = set(
        inspect(create_engine(f"sqlite:///{db_file}")).get_table_names()
    )
    assert not {"users", "tasks"} & after

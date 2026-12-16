import pytest_asyncio

from tests.helpers import headers_for


@pytest_asyncio.fixture
async def auth(client):
    """Заголовки авторизации пользователя alice."""
    return await headers_for(client, "alice")


@pytest_asyncio.fixture
async def auth2(client):
    """Заголовки авторизации пользователя bob."""
    return await headers_for(client, "bob")

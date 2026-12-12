import secrets

import httpx
import pytest
from sqlalchemy.orm import Session

from app.main import create_app
from app.seed import DEMO_ACCOUNTS, seed


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def access(tmp_path, monkeypatch):
    app = create_app(tmp_path / "test.sqlite3")
    passwords = {}
    for key, (_, _, variable) in DEMO_ACCOUNTS.items():
        passwords[key] = secrets.token_urlsafe()
        monkeypatch.setenv(variable, passwords[key])
    async with app.router.lifespan_context(app):
        engine = app.state.engine
        with Session(engine) as db:
            seed(db)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="https://test") as client:
            yield client, engine, passwords

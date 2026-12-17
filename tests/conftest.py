import secrets

import httpx
import pytest
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app import database

from app.main import create_app
from app.models import Account, Role
from app.security.access import PASSWORDS
from app.seeds.demo import DEMO_ACCOUNTS, seed_base

TEST_ACCOUNTS = {
    **DEMO_ACCOUNTS,
    "OP-02": {"role": Role.SUPPORT, "password_env": "COPILOT_SECOND_SUPPORT_PASSWORD"},
}


@pytest.fixture(autouse=True)
def close_fixture_connections(monkeypatch):
    # A worker can return a connection after the test app disposes its pool.
    # Close on return so no idle connection survives the temporary database.
    create_engine = database.create_engine

    def test_engine(*args, **kwargs):
        return create_engine(*args, poolclass=NullPool, **kwargs)

    monkeypatch.setattr(database, "create_engine", test_engine)


@pytest.fixture(autouse=True)
def default_backend_settings(monkeypatch):
    # Keep fixture expectations stable when a developer tunes their local demo.
    from app.services import generation
    from app.services.evidence import pinecone, search
    from app.settings import Settings

    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
    options = Settings(_env_file=None)
    monkeypatch.setattr(search, "settings", options)
    monkeypatch.setattr(pinecone, "settings", options)
    monkeypatch.setattr(generation, "generator", generation.Generator(options))


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def seed_database():
    """Seed a fresh database without leaving credentials in the process environment."""
    def provision(engine):
        passwords = {}
        with pytest.MonkeyPatch.context() as env, Session(engine) as db, db.begin():
            for key, account in TEST_ACCOUNTS.items():
                passwords[key] = secrets.token_urlsafe()
                env.setenv(account["password_env"], passwords[key])
            seed_base(db)
            # Exercise narrow access with additional identities in the test database only.
            db.get(Account, "ADM-01").grants = ["safety_team"]
            db.add(Account(id="OP-02", role=Role.SUPPORT, grants=[],
                           password_hash=PASSWORDS.hash(passwords["OP-02"])))
        return passwords

    return provision


@pytest.fixture
async def access(tmp_path, seed_database):
    app = create_app(tmp_path / "test.sqlite3")
    async with app.router.lifespan_context(app):
        engine = app.state.engine
        passwords = seed_database(engine)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="https://test") as client:
            yield client, engine, passwords


@pytest.fixture
def request_headers():
    return {"X-Copilot-Request": "1"}


@pytest.fixture
def sign_in(access, request_headers):
    """Use the real login route and verify session protection for every test."""
    async def login(key="OP-01"):
        client, _, passwords = access
        response = await client.post("/auth/login", headers=request_headers,
                                     json={"account_id": key, "password": passwords[key]})
        assert response.status_code == 200
        assert response.json() == {"account_id": key, "role": TEST_ACCOUNTS[key]["role"]}
        cookie = response.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("secure", "httponly", "samesite=strict"))
        assert response.headers["cache-control"] == "no-store"

    return login

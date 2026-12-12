import secrets

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, Case, LoginSession, Role
from app.security.access import COOKIE, digest, permissions
from app.seed import DEMO_ACCOUNTS, seed

pytestmark = pytest.mark.anyio
HEADERS = {"X-Copilot-Request": "1"}


async def sign_in(access, key):
    client, _, passwords = access
    response = await client.post("/auth/login", headers=HEADERS,
                                 json={"account_id": key, "password": passwords[key]})
    assert response.status_code == 200
    assert response.json() == {"account_id": key, "role": DEMO_ACCOUNTS[key][0]}
    cookie = response.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ("secure", "httponly", "samesite=strict"))
    assert response.headers["cache-control"] == "no-store"


async def test_case_visibility_and_role_boundaries(access):
    client, engine, _ = access
    assert (await client.get("/cases/C-101")).status_code == 401
    await sign_in(access, "OP-01")
    response = await client.get("/cases/C-101")
    assert response.json() == {"case_id": "C-101", "type": "fare_dispute"}
    assert response.headers["cache-control"] == "no-store"
    with Session(engine) as db:
        db.get(Case, "C-101").access_label = "safety"
        db.commit()
    assert (await client.get("/cases/C-101")).status_code == 404
    with Session(engine) as db:
        db.get(Case, "C-101").access_label = "support"
        db.commit()
    await sign_in(access, "OP-02")
    other = await client.get("/cases/C-101")
    missing = await client.get("/cases/unknown")
    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()
    for key in ("D-100", "ADM-01"):
        await sign_in(access, key)
        assert (await client.get("/cases/C-101")).status_code == 403


async def test_admin_grants_and_revocation(access):
    client, engine, _ = access
    await sign_in(access, "ADM-01")
    assert (await client.get("/auth/me")).json()["permissions"] == ["safety_team"]
    with Session(engine) as db:
        account = db.get(Account, "ADM-01")
        account.grants = ["support", "refund_approval", "phone_unmask"]
        db.get(Case, "C-101").assigned_to = account.id
        db.commit()
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in(access, "ADM-01")
    assert (await client.get("/auth/me")).json()["permissions"] == ["refund_approval", "support"]
    assert (await client.get("/cases/C-101")).status_code == 200
    with Session(engine) as db:
        admin = db.get(Account, "ADM-01")
        admin.grants.remove("support")
        db.commit()
    assert (await client.get("/cases/C-101")).status_code == 401
    await sign_in(access, "ADM-01")
    assert (await client.get("/cases/C-101")).status_code == 403


@pytest.mark.parametrize("field,value", [("active", False), ("role", Role.DRIVER)])
async def test_access_change_revokes_every_session(access, field, value):
    client, engine, _ = access
    tokens = []
    for _ in range(2):
        client.cookies.clear()
        await sign_in(access, "OP-01")
        tokens.append(client.cookies[COOKIE])
    with Session(engine) as db:
        assert len(db.scalars(select(LoginSession)).all()) == 2
        setattr(db.get(Account, "OP-01"), field, value)
        db.commit()
    for token in tokens:
        client.cookies.clear()
        client.cookies.set(COOKIE, token)
        assert (await client.get("/cases/C-101")).status_code == 401


async def test_credentials_and_request_validation(access):
    client, engine, passwords = access
    data = {"account_id": "OP-01", "password": passwords["OP-01"]}
    for headers in ({}, {**HEADERS, "Origin": "https://other.invalid"}):
        assert (await client.post("/auth/login", json=data, headers=headers)).status_code == 403
    assert (await client.post("http://test/auth/login", json=data, headers=HEADERS)).status_code == 403
    invalid = await client.post("/auth/login", json={**data, "role": "Admin"}, headers=HEADERS)
    assert invalid.status_code == 422
    assert invalid.json() == {"detail": "Invalid input"}
    for key in ("OP-02", "unknown"):
        response = await client.post("/auth/login", json={**data, "account_id": key}, headers=HEADERS)
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid credentials"}
    with Session(engine) as db:
        assert db.scalar(select(LoginSession)) is None
        assert db.get(Account, "OP-01").password_hash.startswith("$argon2id$")
        with pytest.raises(SystemExit, match="already exist"):
            seed(db)


async def test_expiry_logout_and_replay(access):
    client, engine, _ = access
    await sign_in(access, "OP-01")
    with Session(engine) as db:
        login = db.get(LoginSession, digest(client.cookies[COOKIE]))
        login.expires_at = 0
        db.commit()
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in(access, "OP-01")
    token = client.cookies[COOKIE]
    assert (await client.post("/auth/logout")).status_code == 403
    assert (await client.post("/auth/logout", headers=HEADERS)).status_code == 204
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, token)
    assert (await client.get("/cases/C-101")).status_code == 401


async def test_permissions_fail_closed():
    admin = Account(role=Role.ADMIN, active=True, grants=["licence_unmask", "unknown"])
    assert permissions(admin) == set()
    admin.grants.append("compliance")
    assert permissions(admin) == {"compliance", "licence_unmask"}
    admin.grants.clear()
    assert permissions(admin) == set()
    admin.role = Role.DRIVER
    admin.grants.append("refund_approval")
    assert permissions(admin) == {"own_trips", "own_earnings"}


def test_interactive_seed_prompts_only_for_missing_passwords(tmp_path, monkeypatch):
    for _, _, variable in DEMO_ACCOUNTS.values():
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("COPILOT_SUPPORT_PASSWORD", secrets.token_urlsafe())
    prompts = []

    def reply(prompt):
        prompts.append(prompt)
        return secrets.token_urlsafe()

    monkeypatch.setattr("app.seed.getpass", reply)
    engine = open_database(tmp_path / "setup.sqlite3")
    try:
        with Session(engine) as db:
            seed(db, interactive=True)
            assert len(prompts) == 3
            assert db.get(Case, "C-101").assigned_to == "OP-01"
            with pytest.raises(SystemExit, match="already exist"):
                seed(db, interactive=True)
            assert len(prompts) == 3
    finally:
        engine.dispose()

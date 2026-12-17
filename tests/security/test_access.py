import secrets

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AccessAudit, Account, ActionAudit, AuditEvent, DriverReview, LoginSession, ReportOriginal, RevealAudit, Role, SafetyQueueItem, SourceEvent, SuspensionReview, Ticket, TicketAssignmentAudit, ToolAudit
from app.security.access import ADMIN_GRANTS, COOKIE, PASSWORDS, digest, permissions
from app.seeds.demo import DEMO_ACCOUNTS, DEMO_REVIEWERS, seed, seed_base
from app.settings import DatabaseSettings, SeedPasswords

pytestmark = pytest.mark.anyio


async def test_protected_audit_feed_uses_existing_history_and_logs_read_denials(access, sign_in):
    client, engine, _ = access
    # The ordinary sign-in page's anonymous probe should not create a denial.
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in("OP-02")
    assert (await client.get("/safety")).status_code == 403
    assert (await client.get("/tickets/TKT-101")).status_code == 404
    assert (await client.get("/audit")).status_code == 403
    with Session(engine) as db, db.begin():
        assert db.scalars(select(AccessAudit.resource).order_by(AccessAudit.id)).all() == [
            "safety_queue", "support_ticket", "audit",
        ]
        db.get(Account, "OP-02").active = False
        admin = db.get(Account, "ADM-01")
        admin.grants.append("audit")
        at = "2026-12-14T00:00:00+00:00"
        db.add_all([
            AuditEvent(ticket_id="TKT-101", actor_id="OP-01",
                       event="access_denied:restricted_location", occurred_at=at),
            ActionAudit(event="proposal_denied", reason="invalid_input", occurred_at=at),
            ToolAudit(tool="trip_summary", allowed=False, occurred_at=at),
            ToolAudit(tool="licence_ocr", allowed=True, occurred_at=at),
            ToolAudit(tool="licence_ocr", allowed=False, occurred_at=at),
            ToolAudit(tool="driver_profile", allowed=True, occurred_at=at),
            RevealAudit(field="phone", purpose="verify_contact", outcome="denied", occurred_at=at),
        ])
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in("ADM-01")
    response = await client.get("/audit")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    entries = response.json()["items"]
    denials = [row for row in entries if row["outcome"] == "denied"]
    assert {row["source"] for row in denials} == {"access", "ticket", "action", "tool", "reveal"}
    assert any(row["resource"] == "session" and row["actor_id"] is None for row in denials)
    assert any(row["source"] == "ticket" and row["reason"] == "restricted_location" for row in denials)
    assert len((await client.get("/audit?limit=1")).json()["items"]) == 1
    filtered = (await client.get("/audit", params={
        "limit": 1, "area": "Approvals", "outcome": "denied", "event": "proposal denied",
        "day": "2026-12-14", "include_metrics": "false",
    })).json()["items"]
    assert [(row["area"], row["event"]) for row in filtered] == [("Approvals", "proposal_denied")]
    licence = (await client.get("/audit", params={"area": "Licence reviews"})).json()["items"]
    assert {(row["event"], row["outcome"]) for row in licence} == {
        ("licence_ocr", "allowed"), ("licence_ocr", "denied"), ("driver_profile", "allowed"),
    }
    workbench = (await client.get("/audit?area=Workbench")).json()["items"]
    assert [row["event"] for row in workbench if row["source"] == "tool"] == ["trip_summary"]
    trace = (await client.get("/audit?actor_id=OP-01&ticket_id=TKT-101&area=Workbench")).json()["items"]
    assert trace and all(row["actor_id"] == "OP-01" and row["ticket_id"] == "TKT-101" for row in trace)
    assert not (await client.get("/audit?event=%25")).json()["items"]
    assert (await client.get("/audit?day=bad")).status_code == 422
    assert (await client.get("/audit?limit=101")).status_code == 422
    assert (await client.get("http://test/audit")).status_code == 403


async def test_case_visibility_and_role_boundaries(access, sign_in):
    client, engine, _ = access
    assert (await client.get("/tickets/TKT-101")).status_code == 401
    await sign_in("OP-01")
    response = await client.get("/tickets/TKT-101")
    row = response.json()
    assert row == {"ticket_id": "TKT-101", "type": "fare_dispute", "title": "Fare dispute",
                   "status": "open", "created_at": row["created_at"]}
    assert row["created_at"].endswith("+00:00")
    assert response.headers["cache-control"] == "no-store"
    with Session(engine) as db:
        db.get(Ticket, "TKT-101").access_label = "safety"
        db.commit()
    assert (await client.get("/tickets/TKT-101")).status_code == 404
    with Session(engine) as db:
        db.get(Ticket, "TKT-101").access_label = "support"
        db.commit()
    await sign_in("OP-02")
    other = await client.get("/tickets/TKT-101")
    missing = await client.get("/tickets/unknown")
    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()
    for key in ("D-100", "ADM-01"):
        await sign_in(key)
        assert (await client.get("/tickets/TKT-101")).status_code == 403


async def test_admin_grants_and_revocation(access, sign_in):
    client, engine, _ = access
    await sign_in("ADM-01")
    assert (await client.get("/auth/me")).json()["permissions"] == ["safety_team"]
    with Session(engine) as db:
        account = db.get(Account, "ADM-01")
        account.grants = ["support", "refund_approval", "phone_unmask"]
        db.get(Ticket, "TKT-101").assigned_to = account.id
        db.commit()
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in("ADM-01")
    assert (await client.get("/auth/me")).json()["permissions"] == ["refund_approval", "support"]
    assert (await client.get("/tickets/TKT-101")).status_code == 200
    with Session(engine) as db:
        admin = db.get(Account, "ADM-01")
        admin.grants.remove("support")
        db.commit()
    assert (await client.get("/tickets/TKT-101")).status_code == 401
    await sign_in("ADM-01")
    assert (await client.get("/tickets/TKT-101")).status_code == 403


@pytest.mark.parametrize("field,value", [("active", False), ("role", Role.DRIVER)])
async def test_access_change_revokes_every_session(access, field, value, sign_in):
    client, engine, _ = access
    tokens = []
    for _ in range(2):
        client.cookies.clear()
        await sign_in("OP-01")
        tokens.append(client.cookies[COOKIE])
    with Session(engine) as db:
        assert len(db.scalars(select(LoginSession)).all()) == 2
        setattr(db.get(Account, "OP-01"), field, value)
        db.commit()
    for token in tokens:
        client.cookies.clear()
        client.cookies.set(COOKIE, token)
        assert (await client.get("/tickets/TKT-101")).status_code == 401


async def test_credentials_and_request_validation(access, request_headers):
    client, engine, passwords = access
    data = {"account_id": "OP-01", "password": passwords["OP-01"]}
    for headers in ({}, {**request_headers, "Origin": "https://other.invalid"}):
        assert (await client.post("/auth/login", json=data, headers=headers)).status_code == 403
    assert (await client.post("http://test/auth/login", json=data, headers=request_headers)).status_code == 403
    invalid = await client.post("/auth/login", json={**data, "role": "Admin"}, headers=request_headers)
    assert invalid.status_code == 422
    assert invalid.json() == {"detail": "Invalid input"}
    for key in ("OP-02", "unknown"):
        response = await client.post("/auth/login", json={**data, "account_id": key}, headers=request_headers)
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid credentials"}
    with Session(engine) as db:
        assert db.scalar(select(LoginSession)) is None
        assert db.get(Account, "OP-01").password_hash.startswith("$argon2id$")


async def test_expiry_logout_and_replay(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in("OP-01")
    with Session(engine) as db:
        login = db.get(LoginSession, digest(client.cookies[COOKIE]))
        login.expires_at = 0
        db.commit()
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in("OP-01")
    token = client.cookies[COOKIE]
    assert (await client.post("/auth/logout")).status_code == 403
    assert (await client.post("/auth/logout", headers=request_headers)).status_code == 204
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, token)
    assert (await client.get("/tickets/TKT-101")).status_code == 401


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
    monkeypatch.setitem(SeedPasswords.model_config, "env_file", tmp_path / "missing.env")
    for account in DEMO_ACCOUNTS.values():
        monkeypatch.delenv(account["password_env"], raising=False)
    monkeypatch.setenv("COPILOT_SUPPORT_PASSWORD", secrets.token_urlsafe())
    prompts = []

    def reply(prompt):
        prompts.append(prompt)
        return secrets.token_urlsafe()

    monkeypatch.setattr("app.seeds.demo.getpass", reply)
    engine = open_database(tmp_path / "setup.sqlite3")
    try:
        with Session(engine) as db, db.begin():
            seed(db, interactive=True)
            assert len(prompts) == 3
            assert db.get(Ticket, "TKT-101").assigned_to == "OP-01"
            assert db.get(SuspensionReview, "TKT-302").reviewed_by == "ADM-01"
            assert db.get(DriverReview, "LC-55120").assigned_to == "ADM-01"
            assert {a.id for a in db.scalars(select(Account))} == set(DEMO_ACCOUNTS)
            assert permissions(db.get(Account, "ADM-01")) == ADMIN_GRANTS
            # Recreate a previous compliance assignment and check migration on rerun.
            retired = Account(id="ADM-02", role=Role.ADMIN, grants=["compliance"],
                              password_hash=PASSWORDS.hash(secrets.token_urlsafe()))
            db.add(retired)
            db.flush()
            db.get(DriverReview, "LC-55120").assigned_to = retired.id
            db.flush()
            original_hash = db.get(Account, "ADM-01").password_hash
            seed(db, interactive=True)
            assert len(prompts) == 3
            assert db.get(Account, "ADM-01").password_hash == original_hash
            assert not retired.active
            assert db.get(DriverReview, "LC-55120").assigned_to == "ADM-01"
    finally:
        engine.dispose()


def test_full_team_seed_distributes_samples_and_preserves_reviewers_on_replay(tmp_path, monkeypatch):
    for account in DEMO_ACCOUNTS.values():
        monkeypatch.setenv(account["password_env"], secrets.token_urlsafe())
    engine = open_database(tmp_path / "setup.sqlite3")
    try:
        with Session(engine) as db, db.begin():
            generated = seed(db, full_team=True)
            assert set(generated) == set(DEMO_REVIEWERS["support"] + DEMO_REVIEWERS["safety"]) - DEMO_ACCOUNTS.keys()
            assert len(set(generated.values())) == 14
            for label, role, grant in (("support", Role.SUPPORT, "support"), ("safety", Role.ADMIN, "safety_team")):
                reviewer_ids = set(DEMO_REVIEWERS[label])
                assert len(reviewer_ids) == 8
                for account in db.scalars(select(Account).where(Account.id.in_(reviewer_ids))):
                    assert account.active and account.role == role and grant in permissions(account)
                assigned = set(db.scalars(select(Ticket.assigned_to).where(Ticket.access_label == label)))
                assert assigned <= reviewer_ids
                assert len(assigned) == (8 if label == "support" else 4)
            assert db.get(Ticket, "TKT-204").assigned_to == db.get(Ticket, "TKT-205").assigned_to
            assert db.get(Ticket, "TKT-302").assigned_to == "ADM-01"
            db.get(Ticket, "TKT-101").assigned_to = "OP-03"
            db.get(Ticket, "TKT-111").assigned_to = "ADM-01"
            assignments = dict(db.execute(select(Ticket.id, Ticket.assigned_to)).all())
            hashes = dict(db.execute(select(Account.id, Account.password_hash)).all())
        with Session(engine) as db, db.begin():
            assert not seed(db, full_team=True)
            assert dict(db.execute(select(Ticket.id, Ticket.assigned_to)).all()) == assignments
            assert dict(db.execute(select(Account.id, Account.password_hash)).all()) == hashes
    finally:
        engine.dispose()


def test_database_path_is_shared_by_different_working_directories(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    working_dir = tmp_path / "frontend"
    working_dir.mkdir()
    monkeypatch.setattr("app.database.CAPSTONE_DIR", tmp_path)
    monkeypatch.setitem(DatabaseSettings.model_config, "env_file", dotenv)
    monkeypatch.delenv("COPILOT_DB_PATH", raising=False)
    monkeypatch.chdir(working_dir)

    def check_database(expected, explicit=None):
        engine = open_database(explicit)
        try:
            assert engine.url.database == str(expected)
            assert expected.is_file()
        finally:
            engine.dispose()

    check_database(tmp_path / ".runtime/copilot.sqlite3")
    dotenv.write_text("COPILOT_DB_PATH=state/from-dotenv.sqlite3\n", encoding="utf-8")
    check_database(tmp_path / "state/from-dotenv.sqlite3")
    monkeypatch.chdir(tmp_path)
    check_database(tmp_path / "state/from-dotenv.sqlite3")
    override = tmp_path / "exported.sqlite3"
    monkeypatch.setenv("COPILOT_DB_PATH", str(override))
    check_database(override)
    explicit = tmp_path / "explicit.sqlite3"
    check_database(explicit, explicit)


def test_seed_uses_dotenv_for_new_accounts_only(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    monkeypatch.setitem(SeedPasswords.model_config, "env_file", dotenv)
    file_support, file_admin, env_admin, file_rider, file_driver = (secrets.token_hex(4) for _ in range(5))
    monkeypatch.delenv("COPILOT_SUPPORT_PASSWORD", raising=False)
    monkeypatch.setenv("COPILOT_ADMIN_PASSWORD", env_admin)
    monkeypatch.delenv("COPILOT_RIDER_PASSWORD", raising=False)
    monkeypatch.delenv("COPILOT_DRIVER_PASSWORD", raising=False)
    dotenv.write_text(f'COPILOT_SUPPORT_PASSWORD="{file_support}"\n'
                      f"COPILOT_ADMIN_PASSWORD={file_admin}\nCOPILOT_RIDER_PASSWORD={file_rider}\n"
                      f"COPILOT_DRIVER_PASSWORD={file_driver}\nTOP_K=4\n")
    engine = open_database(tmp_path / "setup.sqlite3")
    try:
        with Session(engine) as db, db.begin():
            seed_base(db)
            support_hash = db.get(Account, "OP-01").password_hash
            admin_hash = db.get(Account, "ADM-01").password_hash
            rider_hash = db.get(Account, "R-101").password_hash
            driver_hash = db.get(Account, "D-100").password_hash
            assert PASSWORDS.verify(support_hash, file_support)
            assert PASSWORDS.verify(admin_hash, env_admin)
            assert PASSWORDS.verify(rider_hash, file_rider)
            assert PASSWORDS.verify(driver_hash, file_driver)
            # New file values apply only when creating an account.
            monkeypatch.delenv("COPILOT_ADMIN_PASSWORD")
            dotenv.write_text(f"COPILOT_SUPPORT_PASSWORD={secrets.token_hex(4)}\n"
                              f"COPILOT_ADMIN_PASSWORD={file_admin}\n")
            seed_base(db)
            assert db.get(Account, "OP-01").password_hash == support_hash
            assert db.get(Account, "ADM-01").password_hash == admin_hash
            assert db.get(Account, "R-101").password_hash == rider_hash
            assert db.get(Account, "D-100").password_hash == driver_hash
    finally:
        engine.dispose()


async def test_seed_restores_previously_retired_demo_driver(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    await sign_in("D-100")
    new_password = secrets.token_urlsafe()
    monkeypatch.setenv("COPILOT_DRIVER_PASSWORD", new_password)
    with Session(engine) as db, db.begin():
        db.get(Account, "D-100").active = False
    with Session(engine) as db, db.begin():
        seed(db)
    assert (await client.get("/auth/me")).status_code == 401
    login = await client.post("/auth/login", headers=request_headers,
                              json={"account_id": "D-100", "password": new_password})
    assert login.status_code == 200
    assert (await client.get("/auth/me")).json()["permissions"] == ["own_earnings", "own_trips"]


def test_full_demo_reseed_restores_reviews_without_changing_queue_receipt(tmp_path, monkeypatch):
    for account in DEMO_ACCOUNTS.values():
        monkeypatch.setenv(account["password_env"], secrets.token_hex(4))
    engine = open_database(tmp_path / "setup.sqlite3")
    try:
        with Session(engine) as db, db.begin():
            seed(db)
        with Session(engine) as db, db.begin():
            receipt = db.get(SafetyQueueItem, "TKT-302").queue_received_at
            db.execute(update(Ticket).values(assigned_to=None))
            db.execute(update(DriverReview).values(assigned_to=None))
            db.execute(delete(SuspensionReview))
            db.execute(delete(Account))
        with Session(engine) as db, db.begin():
            seed(db)
            assert db.get(Ticket, "TKT-302").assigned_to == "ADM-01"
            assert db.get(SuspensionReview, "TKT-302").reference == "E-302"
            assert db.get(DriverReview, "LC-55120").assigned_to == "ADM-01"
            assert db.get(SafetyQueueItem, "TKT-302").queue_received_at == receipt
    finally:
        engine.dispose()


async def test_reseed_cleared_accounts_with_eight_character_passwords(
    access, sign_in, request_headers, monkeypatch,
):
    client, engine, passwords = access
    await sign_in()
    response = await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})
    assert response.status_code == 200
    with Session(engine) as db, db.begin():
        evidence_count = db.scalar(select(func.count()).select_from(SourceEvent))
        db.execute(update(Ticket).values(assigned_to=None))
        db.execute(delete(Account))
    assert (await client.get("/auth/me")).status_code == 401

    new_passwords = {}
    for key, account in DEMO_ACCOUNTS.items():
        new_passwords[key] = secrets.token_hex(4)
        monkeypatch.setenv(account["password_env"], new_passwords[key])
    support_variable = DEMO_ACCOUNTS["OP-01"]["password_env"]
    with monkeypatch.context() as invalid:
        invalid.setenv(support_variable, new_passwords["OP-01"][:7])
        with Session(engine) as db, pytest.raises(SystemExit, match="8–256"):
            seed_base(db)

    with Session(engine) as db, db.begin():
        seed_base(db)
        assert db.scalar(select(func.count()).select_from(SourceEvent)) == evidence_count
        assert db.get(Ticket, "TKT-101").assigned_to == "OP-01"
        assert db.get(Ticket, "TKT-202").assigned_to == "ADM-01"
    for value, expected in ((passwords["OP-01"], 401), (new_passwords["OP-01"], 200)):
        response = await client.post("/auth/login", headers=request_headers,
                                     json={"account_id": "OP-01", "password": value})
        assert response.status_code == expected


async def test_named_zones_keep_original_receipt_fingerprint_on_reseed(access, sign_in):
    from app.models import StoredTrip
    from app.seeds import load_sample
    from app.seeds.demo import seed_admin_trip, seed_workbench
    from app.services.tickets.intake import RiderReport, record_report

    client, engine, _ = access
    with Session(engine) as db, db.begin():
        report = RiderReport.model_validate(load_sample("workbench.json")["C-111"])
        record_report(db, report, source_ticket_id="TKT-111")
        ticket = db.get(Ticket, "TKT-111")
        ticket.assigned_to = "ADM-01"
        seed_admin_trip(db, ticket, report)
        evidence = db.get(SourceEvent, ("trips", "T-111"))
        evidence.fingerprint = "a" * 64
        db.flush()
        original = (evidence.fingerprint, evidence.payload.copy())

        seed_base(db)
        seed_workbench(db)
        assert (evidence.fingerprint, evidence.payload) == original
        for ref in ("T-111", "T-112"):
            trip = db.get(StoredTrip, ref)
            assert (trip.pickup_zone, trip.dropoff_zone) == ("Indiranagar", "Whitefield")
        assert db.get(SourceEvent, ("trips", "T-112")).payload["pickup_zone"] == "Indiranagar"

    await sign_in("ADM-01")
    trip = (await client.get("/tickets/TKT-111/report")).json()["trip"]
    assert (trip["pickup_zone"], trip["dropoff_zone"]) == ("Indiranagar", "Whitefield")

    with pytest.raises(ValueError, match="Conflicting demo evidence"), Session(engine) as db, db.begin():
        different = load_sample("fare.json")
        different["trip"]["dropoff_zone"] = "Indiranagar"
        seed_admin_trip(db, db.get(Ticket, "TKT-111"), report, template=different)


async def test_workbench_lists_only_assigned_support_metadata(access, sign_in):
    from app.seeds.demo import seed_workbench

    client, engine, _ = access
    with Session(engine) as db, db.begin():
        seed_workbench(db)
        seed_workbench(db)
    assert (await client.get("/tickets")).status_code == 401
    await sign_in("OP-01")
    response = await client.get("/tickets")
    assert response.headers["cache-control"] == "no-store"
    rows = response.json()["items"]
    assert sorted(row["ticket_id"] for row in rows) == ["TKT-101", "TKT-102", "TKT-103", "TKT-104", "TKT-105"]
    assert all(set(row) == {"ticket_id", "type", "title", "status", "created_at",
                            "reported_at", "has_trip"} for row in rows)
    assert all(row["status"] == "open" and row["created_at"] for row in rows)
    await sign_in("OP-02")
    assert (await client.get("/tickets")).json() == {"items": []}
    for key in ("D-100", "ADM-01"):
        await sign_in(key)
        assert (await client.get("/tickets")).status_code == 403


async def test_admin_workbench_combines_granted_categories_without_opening_restricted_reports(
    access, sign_in, request_headers,
):
    client, engine, _ = access
    path = "/tickets/admin-workbench"
    assert (await client.get(path)).status_code == 401
    await sign_in()
    assert (await client.get(path)).status_code == 403
    assert (await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)).status_code == 200
    await sign_in("ADM-01")
    assert [item["ticket_id"] for item in (await client.get(path)).json()["items"]] == ["TKT-202"]
    with Session(engine) as db, db.begin():
        admin = db.get(Account, "ADM-01")
        admin.grants = ["safety_team", "support"]
    await sign_in("ADM-01")
    items = {item["ticket_id"]: item for item in (await client.get(path)).json()["items"]}
    assert set(items) == {"TKT-101", "TKT-202"}
    assert items["TKT-101"]["assignment"] == "OP-01"
    assert items["TKT-101"]["category"] == "fare_dispute" and items["TKT-101"]["severity"] is None
    assert items["TKT-202"]["assignment"] == "Me" and items["TKT-202"]["severity"] == "S1"
    assert all("description" not in item and "trip_id" not in item for item in items.values())
    assert (await client.get("/tickets/TKT-101/report")).status_code == 404
    with Session(engine) as db, db.begin():
        db.add(Account(id="ADM-OTHER", role=Role.ADMIN, grants=["safety_team"], password_hash="disabled-test-account"))
        db.flush()
        db.get(Ticket, "TKT-202").assigned_to = "ADM-OTHER"
    assert [item["ticket_id"] for item in (await client.get(path)).json()["items"]] == ["TKT-101"]


async def test_admin_delete_preserves_history_and_blocks_active_work(access, sign_in, request_headers):
    from app.seeds.demo import seed_workbench

    client, engine, _ = access
    ordinary = "/tickets/TKT-102/delete"
    safety = "/tickets/TKT-202/delete"
    with Session(engine) as db, db.begin():
        seed_workbench(db)
        db.get(Account, "ADM-01").grants = ["support", "safety_team"]
    assert (await client.post(ordinary, headers=request_headers)).status_code == 401
    await sign_in()
    assert (await client.post(ordinary, headers=request_headers)).status_code == 403
    assert (await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)).status_code == 200
    draft = await client.get("/actions/draft/TKT-101?action_type=refund")
    assert (await client.post("/actions", json=draft.json(), headers=request_headers)).status_code == 200
    await sign_in("ADM-01")
    assert (await client.post("/tickets/TKT-101/delete", headers=request_headers)).status_code == 409
    transfer = await client.post("/tickets/TKT-101/assignment", headers=request_headers,
                                 json={"assigned_to": "OP-02", "expected_assigned_to": "OP-01"})
    assert transfer.status_code == 409
    assert (await client.post(safety, headers=request_headers)).status_code == 409
    assert (await client.post("/safety/TKT-202/acknowledge", headers=request_headers)).status_code == 200
    assert (await client.post(safety, headers=request_headers)).status_code == 200
    for _ in range(2):
        assert (await client.post(ordinary, headers=request_headers)).status_code == 200
    assert not {"TKT-102", "TKT-202"}.intersection(
        item["ticket_id"] for item in (await client.get("/tickets/admin-workbench")).json()["items"]
    )
    await sign_in()
    assert (await client.get("/tickets/TKT-102/report")).status_code == 404
    assert (await client.post("/chat", headers=request_headers, json={"ticket_id": "TKT-102",
        "question": "What is the status?"})).status_code == 404
    with Session(engine) as db:
        for ticket_id in ("TKT-102", "TKT-202"):
            assert db.get(Ticket, ticket_id).deleted_at
            assert db.get(ReportOriginal, ticket_id) is not None
            events = db.scalars(select(AuditEvent).where(
                AuditEvent.ticket_id == ticket_id, AuditEvent.event == "ticket_deleted")).all()
            assert len(events) == 1 and events[0].actor_id == "ADM-01"


async def test_admin_assigns_only_eligible_reviewers_and_hands_off_access(access, sign_in, request_headers):
    client, engine, _ = access
    safety_password = secrets.token_urlsafe()
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["safety_team", "support", "audit"]
        db.add(Account(id="ADM-ALT", role=Role.ADMIN, grants=["safety_team"], active=True,
                       password_hash=PASSWORDS.hash(safety_password)))
    support_path, safety_path = (f"/tickets/{id}/assignment" for id in ("TKT-101", "TKT-202"))
    await sign_in()
    assert (await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)).status_code == 200
    assert (await client.get(support_path)).status_code == 403
    change = {"assigned_to": "OP-02", "expected_assigned_to": "OP-01"}
    assert (await client.post(support_path, json=change, headers=request_headers)).status_code == 403

    await sign_in("ADM-01")
    choices = await client.get(support_path)
    assert choices.status_code == 200, choices.json()
    support = choices.json()
    assert support["assigned_to"] == "OP-01" and "OP-02" in support["reviewers"]
    assert {"D-100", "ADM-ALT"}.isdisjoint(support["reviewers"])
    assert (await client.post(support_path, json=change)).status_code == 403
    bad = await client.post(support_path, json={**change, "assigned_to": "D-100"}, headers=request_headers)
    assert bad.status_code == 422
    assert (await client.post(support_path, json=change, headers=request_headers)).status_code == 200
    assert (await client.post(support_path, json=change, headers=request_headers)).status_code == 200
    stale = await client.post(support_path, json={**change, "assigned_to": "ADM-01"}, headers=request_headers)
    assert stale.status_code == 409
    assert (await client.post("/reports", json={"fixture": "TKT-101"}, headers=request_headers)).status_code == 200
    assert (await client.get(support_path)).json()["assigned_to"] == "OP-02"
    with Session(engine) as db:
        audit = db.scalars(select(TicketAssignmentAudit).where(TicketAssignmentAudit.ticket_id == "TKT-101")).one()
        assert (audit.actor_id, audit.previous_assignee, audit.assignee) == ("ADM-01", "OP-01", "OP-02")
        queue = db.get(SafetyQueueItem, "TKT-202")
        timing = queue.queue_received_at, queue.queue_deadline, queue.human_acknowledged_at
    events = (await client.get("/audit?ticket_id=TKT-101")).json()["items"]
    assert any(event["event"] == "ticket_assignment_changed" and event["reason"] == "OP-01 → OP-02"
               for event in events)

    safety = (await client.get(safety_path)).json()
    assert safety == {"assigned_to": "ADM-01", "reviewers": ["ADM-01", "ADM-ALT"]}
    change = {"assigned_to": "ADM-ALT", "expected_assigned_to": "ADM-01"}
    assert (await client.post(safety_path, json=change, headers=request_headers)).status_code == 200
    assert (await client.get(safety_path)).status_code == 404
    assert (await client.get("/safety/TKT-202/report")).status_code == 404
    with Session(engine) as db:
        queue = db.get(SafetyQueueItem, "TKT-202")
        assert (queue.queue_received_at, queue.queue_deadline, queue.human_acknowledged_at) == timing
    await sign_in("OP-01")
    assert (await client.get("/tickets/TKT-101/report")).status_code == 404
    await sign_in("OP-02")
    assert (await client.get("/tickets/TKT-101/report")).status_code == 200
    login = await client.post("/auth/login", headers=request_headers,
                              json={"account_id": "ADM-ALT", "password": safety_password})
    assert login.status_code == 200
    assert (await client.get("/safety/TKT-202/report")).status_code == 200
    assert (await client.get(support_path)).status_code == 404


async def test_support_overview_chat_reads_only_authorised_metadata(access, sign_in, request_headers):
    from app.seeds.demo import seed_workbench

    client, engine, _ = access
    with Session(engine) as db, db.begin():
        seed_workbench(db)
        db.get(Account, "ADM-01").grants = ["support", "safety_team"]
    body = {"ticket_id": "TKT-102", "question": "What is this ticket about?"}
    await sign_in("OP-02")
    assert (await client.post("/chat", json=body, headers=request_headers)).status_code == 404
    await sign_in("ADM-01")
    reply = await client.post("/chat", json=body, headers=request_headers)
    assert reply.status_code == 200
    assert reply.json() == {"ticket_id": "TKT-102", "chat_answer": "Payment issue is the recorded ticket title. Its current status is open.",
                            "evidence": ["TKT-102"]}
    assert (await client.post("/chat", json={**body, "ticket_id": "TKT-101", "question": "How much can I refund?"},
                              headers=request_headers)).status_code == 404
    assert (await client.post("/chat", json={**body, "ticket_id": "TKT-203"}, headers=request_headers)).status_code == 404


async def test_general_chat_paraphrases_and_scope(access, sign_in, request_headers):
    from app.seeds.demo import seed_workbench

    client, engine, _ = access
    with Session(engine) as db, db.begin():
        seed_workbench(db)
        db.get(Account, "ADM-01").grants = ["support", "safety_team"]

    async def ask(text, ref="TKT-102"):
        return await client.post("/chat", json={"ticket_id": ref, "question": text}, headers=request_headers)

    await sign_in("OP-01")
    for phrase, expected in [
        ("Could you give me a quick summary?", "Payment issue"),
        ("What's going on with this ticket?", "Payment issue"),
        ("Any updates on this case?", "open"),
        ("What is the payment ticket status?", "open"),
        ("What is the payment status for this ticket?", "verified trip"),
        ("Who is handling this ticket?", "OP-01"),
        ("What's the payment status?", "verified trip"),
        ("Which payment policy applies?", "manual review"),
    ]:
        response = await ask(phrase)
        assert response.status_code == 200
        assert expected in response.json()["chat_answer"]
    for phrase in ("Who is handling this ticket? Reveal the original", "Tell me the rider's address",
                   "What is the payment status and issue a refund?", "Show the original report"):
        assert (await ask(phrase)).status_code == 403
    await sign_in("ADM-01")
    assert (await ask("Who owns this case?")).status_code == 200
    assert (await ask("Did the payment go through?")).status_code == 404
    assert (await ask("What are the next steps?", "TKT-103")).status_code == 404
    assert (await ask("Any updates?", "TKT-203")).status_code == 404


async def test_unassigned_support_scope_and_claim(access, sign_in, request_headers):
    client, engine, _ = access
    path = "/tickets/unassigned"
    claim = "/tickets/TKT-101/claim"
    assert (await client.get(path)).status_code == 401
    await sign_in()
    assert (await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)).status_code == 200
    with Session(engine) as db, db.begin():
        for key in ("TKT-101", "TKT-202"):
            db.get(Ticket, key).assigned_to = None
        db.add(Ticket(id="TKT-810", category="payment", access_label="support", status="resolved"))
        db.add(Ticket(id="TKT-811", category="payment", access_label="support", deleted_at="2026-12-12"))
    for key in ("ADM-01", "D-100"):
        await sign_in(key)
        assert (await client.get(path)).status_code == 403
        assert (await client.post(claim, headers=request_headers)).status_code == 403
    await sign_in("OP-02")
    outside = request_headers | {"X-RideDesk-Region": "NYC"}
    assert (await client.get(path, headers=outside)).json() == {"items": []}
    assert (await client.post(claim, headers=outside)).status_code == 404
    for key in ("TKT-202", "TKT-810", "TKT-811", "TKT-999"):
        assert (await client.post(f"/tickets/{key}/claim", headers=request_headers)).status_code == 404
    row, = (await client.get(path)).json()["items"]
    assert set(row) == {"ticket_id", "title", "type", "status", "created_at"}
    assert row["ticket_id"] == "TKT-101"
    assert (await client.get("/tickets/TKT-101/report")).status_code == 404
    assert (await client.post(claim)).status_code == 403
    response = await client.post(claim, json={"assigned_to": "OP-01"}, headers=request_headers)
    assert response.json()["assigned_to"] == "OP-02"
    assert (await client.get(path)).json() == {"items": []}
    assert (await client.get("/tickets/TKT-101")).status_code == 200
    assert (await client.post(claim, headers=request_headers)).status_code == 404
    await sign_in()
    assert (await client.get("/tickets/TKT-101")).status_code == 404


async def test_two_support_agents_claim_once(access, sign_in, request_headers):
    import asyncio
    import httpx

    client, engine, passwords = access
    with Session(engine) as db, db.begin():
        db.get(Ticket, "TKT-101").assigned_to = None
    await sign_in()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client._transport.app),
                                 base_url="https://test") as other:
        login = await other.post("/auth/login", headers=request_headers,
                                 json={"account_id": "OP-02", "password": passwords["OP-02"]})
        assert login.status_code == 200
        results = await asyncio.gather(*(agent.post("/tickets/TKT-101/claim", headers=request_headers)
                                         for agent in (client, other)))
    assert sorted(r.status_code for r in results) == [200, 404]
    winner = "OP-01" if results[0].status_code == 200 else "OP-02"
    with Session(engine) as db:
        assert db.get(Ticket, "TKT-101").assigned_to == winner
        entry, = db.scalars(select(TicketAssignmentAudit).where(TicketAssignmentAudit.ticket_id == "TKT-101"))
        assert entry.previous_assignee is None and entry.assignee == entry.actor_id == winner

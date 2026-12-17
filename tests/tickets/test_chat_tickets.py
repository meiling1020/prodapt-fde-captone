import pytest
from sqlalchemy.orm import Session

from app.models import Account, Ticket
from scripts.demo.seed_chat_tickets import add_cases


@pytest.mark.anyio
async def test_demo_chats(access, sign_in, request_headers):
    client, engine, _ = access
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["support", "safety_team"]
        assert add_cases(db) == 10
        assert add_cases(db) == 0
        assert db.get(Ticket, "TKT-101").assigned_to == "OP-01"

    async def ask(number, question, status=200):
        response = await client.post("/chat", headers=request_headers,
                                     json={"ticket_id": f"TKT-{number}", "question": question})
        assert response.status_code == status, (number, response.status_code)
        return response.json().get("chat_answer", "")

    for owner, base in (("ADM-01", 500), ("OP-01", 510)):
        await sign_in(owner)
        assert "100.00" in await ask(base + 1, "How much can I refund?")
        assert ("pending" if base == 500 else "settled") in await ask(base + 2, "What is the payment status?")
        assert "Lost item" in await ask(base + 3, "What is this ticket about?")
        assert "13" in await ask(base + 4, "Did the trip take a detour?")
        await ask(511 if base == 500 else 501, "How much can I refund?", 404)
        response = await client.post("/safety/TKT-506/chat", headers=request_headers,
                                     json={"question": "How urgent is this report?"})
        if base == 500:
            assert "S1" in response.json()["answer"]
            assert "failed" in await ask(505, "What is the payment status?")
        else:
            assert response.status_code == 403


@pytest.mark.anyio
async def test_collision_rolls_back_new_cases(access):
    _, engine, _ = access
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["support", "safety_team"]
        db.add(Ticket(id="TKT-502", category="payment", access_label="support", assigned_to="OP-01",
                      created_at="2026-12-15T10:00:00+00:00"))
    with pytest.raises(ValueError, match="not a chat fixture"), Session(engine) as db, db.begin():
        add_cases(db)
    with Session(engine) as db:
        assert db.get(Ticket, "TKT-501") is None
        assert db.get(Ticket, "TKT-502").assigned_to == "OP-01"

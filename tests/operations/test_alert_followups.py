"""Optional demo tickets preserve alert membership and existing payment evidence."""

from sqlalchemy.orm import Session

from app.services.operations.incident_analysis import snapshot
from app.services.operations.incidents import correlate
from scripts.demo.seed_alert_tickets import seed_alert_tickets
from scripts.demo.seed_incidents import seed_incidents


def test_incident_followups_replay(tmp_path, seed_database):
    from app.database import open_database

    engine = open_database(tmp_path / "demo.sqlite3")
    try:
        seed_database(engine)
        assert seed_alert_tickets(engine) == {}
        seed_incidents(engine)
        with Session(engine) as db:
            before = {item.incident_id: item for item in correlate(db, record=False)}
        assert seed_alert_tickets(engine) == {"accepted": 34}
        assert seed_alert_tickets(engine) == {"accepted": 0, "duplicate": 34}
        with Session(engine) as db:
            items = correlate(db, record=False)
            assert len(items) == len(before) == 5
            for item in items:
                original = before[item.incident_id]
                assert item.alert_count == original.alert_count
                assert item.payment_events == original.payment_events
                assert item.ticket_count == original.ticket_count + (0 if item.service == "payments" else 6)
                data = snapshot(db, {item.city}, item.incident_id, items=items)
                assert sum(data.unmatched.values()) == 2
                assert len({t.text for t in data.tickets if t.exact}) >= 4
    finally:
        engine.dispose()


def test_followup_cosine_rounding(monkeypatch):
    import httpx
    import pytest
    from app.services.evidence import pinecone

    monkeypatch.setattr(pinecone, "index_host", lambda _: "https://example.invalid")
    key = "a" * 64

    def query(score):
        def request(method, url, **kwargs):
            return httpx.Response(200, request=httpx.Request(method, url),
                                  json={"matches": [{"id": key, "score": score}]})
        monkeypatch.setattr(pinecone, "request", request)
        return pinecone.rank_tickets("NYC", "maps", 0, {key: "138"}, {key: [1.]}, [1.])

    assert query(1.00012875) == {key: 1.0}
    assert query(-1.00008035) == {key: -1.0}
    for invalid in (1.002, -1.002, "nan", "inf"):
        with pytest.raises(ValueError, match="invalid"):
            query(invalid)

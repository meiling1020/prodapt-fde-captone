"""The synthetic rehearsal publishes source records and exercises the refund workflow."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, ActionAudit, AuditEvent, Refund, SafetyAdvisory
from app.services.operations.metrics import collect_metrics
from app.ticket_ids import NUMBERED_TICKET_ID
from scripts.demo.seed_operations_rehearsal import MARKER, seed_rehearsal


def test_rehearsal_publishes_repeatable_audited_activity(tmp_path, seed_database):
    engine = open_database(tmp_path / "rehearsal.sqlite3")
    try:
        seed_database(engine)
        with Session(engine) as db, db.begin():
            db.get(Account, "ADM-01").grants = ["safety_team", "refund_approval"]
        end = datetime(2026, 12, 17, 8, tzinfo=timezone.utc)
        assert seed_rehearsal(engine, end)
        assert not seed_rehearsal(engine, end)
        with Session(engine) as db:
            refs = select(AuditEvent.ticket_id).where(AuditEvent.event == MARKER)
            assert db.scalar(select(func.count()).select_from(refs.subquery())) == 71
            assert len({NUMBERED_TICKET_ID.validate_python(ref) for ref in db.scalars(refs)}) == 71
            assert db.scalar(select(func.count()).where(SafetyAdvisory.ticket_id.in_(refs))) == 0
            assert db.scalar(select(func.count()).select_from(Refund)) == 2
            assert db.scalar(select(func.count()).where(ActionAudit.event == "verified")) == 2
            values = collect_metrics(db, end, ("24h",))
            assert values["board_incidents", (("city", "Bengaluru"), ("window", "24h"))] == 1
            assert values["board_incidents", (("city", "NYC"), ("window", "24h"))] == 1
            assert values["window_contacts", (("city", "Bengaluru"), ("window", "24h"))] == 32
            assert values["window_contacts", (("city", "NYC"), ("window", "24h"))] == 18
            assert values["window_refunded", (("city", "Unknown"), ("window", "24h"))] == 2
            assert values["s1_routing_24h", (("status", "late"),)] == 1
            assert values["s1_routing_24h", (("status", "met"),)] == 3
            assert values["safety_awaiting_classification", ()] == 1
    finally:
        engine.dispose()

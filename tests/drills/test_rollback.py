"""Inject an airport billing regression and exercise the real correction workflow."""

import secrets
from dataclasses import dataclass
from decimal import Decimal
from time import monotonic

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, ActionAudit, ActionProposal, Refund, ReportOriginal, RiderAlias, Role, SourceEvent
from app.security.access import PASSWORDS
from app.seeds import load_sample
from app.seeds.demo import publish_demo_records
from app.services.evidence.fares import balance, calculate, tariff
from app.services.evidence.routes import reconstruct
from app.services.operations.ingest import evidence

pytestmark = pytest.mark.anyio
BASELINE = "airport-v1"
REGRESSION = "airport-v2"
APPROVER = "ADM-033"


@dataclass(frozen=True)
class Booking:
    number: int
    rider: str
    city: str
    airport: bool
    prior_credit: Decimal = Decimal(0)

    @property
    def trip_id(self):
        return f"T-{self.number}"

    @property
    def ticket_id(self):
        return f"TKT-{self.number}"


def settle(db, booking, release, meter):
    """Run simulated checkout, then publish its settlement through the normal seed path."""
    sample = load_sample("fare.json")
    # The candidate mistake bills the full driven route for Demo airport trips,
    # including the detour the reviewed policy excludes from the eligible fare.
    bills_detour = release == REGRESSION and booking.city == "Demo" and booking.airport
    units = meter["billed_units"] if bills_detour else meter["eligible_units"]
    charge_cents = meter["fixed_cents"] + meter["rate_cents"] * units
    charge = Decimal(charge_cents) / 100
    refundable_cents = charge_cents - int(booking.prior_credit * 100)
    settlement, credit = sample["payments"]
    settlement.update(amount=f"{charge:.2f}", refundable_cents=refundable_cents)
    sample["payments"] = [settlement]
    if booking.prior_credit:
        credit.update(amount=f"{booking.prior_credit:.2f}", refundable_cents=refundable_cents)
        sample["payments"].append(credit)
    ref = booking.trip_id
    records = {
        "trips": [dict(sample["trip"], trip_id=ref, rider_id=booking.rider,
                       final_fare=f"{charge:.2f}", evidence_version=release)],
        "traces": [dict(sample["trace"], trip_id=ref)],
        "points": [dict(point, trip_id=ref) for point in sample["points"]],
        "policies": [sample["policy"]],
        "fares": [dict(sample["fare"], trip_id=ref, policy_id=sample["policy"]["policy_id"],
                       city=sample["policy"]["city"], currency="INR", billed_units=units)],
        "payments": [dict(row, event_id=f"{ref}-{row['status']}", payment_id=f"P-{ref}",
                          obligation=f"O-{ref}", trip_id=ref, currency="INR") for row in sample["payments"]],
        "disputes": [dict(case_id=booking.ticket_id, trip_id=ref, type="fare_dispute",
                          description="Please review the settlement for this trip.", access_label="support",
                          assigned_to="OP-01", evidence_version=release)],
    }
    # Reuse the same reviewed policy without creating a second policy record.
    publish_demo_records(db, sample["anchors"], records, replay=True)


def settled_payments(db, bookings):
    payments = {}
    for booking in bookings:
        _, events = evidence(db, "payments", booking.trip_id)
        payment = balance(events, "INR")
        payments[booking.trip_id] = (Decimal(payment["settled"]), Decimal(payment["previous_corrections"]))
    return payments


async def test_bad_airport_release_rollback_and_corrective_refunds(
    access, sign_in, request_headers, monkeypatch, tmp_path,
):
    client, engine, _ = access
    # Force offline policy retrieval. Approval still uses the real verified fare evidence.
    monkeypatch.setattr("app.services.evidence.search.model_ready", lambda: False)
    sample = load_sample("fare.json")
    trip = dict(sample["trip"], trip_id="T-101")
    route = reconstruct(trip, dict(sample["trace"], trip_id="T-101"),
                        [dict(point, trip_id="T-101") for point in sample["points"]])
    fare = tariff(trip, dict(sample["fare"], policy_id=sample["policy"]["policy_id"], city="Demo", currency="INR"),
                  sample["policy"])
    original_fare = calculate("T-101", trip, route, fare,
                              balance([dict(row, payment_id="P-sample", obligation="O-sample", currency="INR")
                                       for row in sample["payments"]], "INR"))
    assert original_fare.correct_fare == Decimal("500.00")
    meter = original_fare.components
    affected_fixtures = (
        Booking(801, "R-801", "Demo", True, Decimal("40.00")),
        Booking(802, "R-802", "Demo", True),
        Booking(803, "R-801", "Demo", True),
    )
    other_city = Booking(804, "R-803", "Control City", True)
    non_airport = Booking(805, "R-804", "Demo", False)
    prior_release = Booking(806, "R-805", "Demo", True)
    restored = Booking(807, "R-806", "Demo", True)
    incident_batch = (*affected_fixtures, other_city, non_airport, prior_release)

    active_release = tmp_path / "active-fare-release"
    active_release.write_text(BASELINE, encoding="utf-8")
    previous_release = active_release.read_bytes()
    password = secrets.token_urlsafe()
    with Session(engine) as db, db.begin():
        db.add(Account(id=APPROVER, role=Role.ADMIN, grants=["refund_approval", "audit"],
                       password_hash=PASSWORDS.hash(password)))
        settle(db, prior_release, active_release.read_text(encoding="utf-8"), meter)
        active_release.write_text(REGRESSION, encoding="utf-8")
        for booking in (*affected_fixtures, other_city, non_airport):
            settle(db, booking, active_release.read_text(encoding="utf-8"), meter)

    with Session(engine) as db:
        original_payments = settled_payments(db, incident_batch)
        # A monitored airport booking settled above the reviewed fare.
        assert original_payments["T-801"][0] > original_fare.correct_fare
    detected_at = monotonic()
    assert active_release.read_text(encoding="utf-8") == REGRESSION
    active_release.write_bytes(previous_release)
    with Session(engine) as db, db.begin():
        settle(db, restored, active_release.read_text(encoding="utf-8"), meter)
    with Session(engine) as db:
        assert settled_payments(db, [restored]) == {"T-807": (Decimal("500.00"), Decimal(0))}
        assert db.get(SourceEvent, ("trips", restored.trip_id)).payload["evidence_version"] == BASELINE
        assert settled_payments(db, incident_batch) == original_payments
    recovery_seconds = monotonic() - detected_at
    assert recovery_seconds <= 15 * 60

    affected = {
        booking.trip_id: booking.ticket_id for booking in incident_batch
        if original_payments[booking.trip_id][0] > original_fare.correct_fare
    }
    assert set(affected) == {"T-801", "T-802", "T-803"}
    with Session(engine) as db:
        riders = db.execute(select(ReportOriginal.trip_id, RiderAlias.reference).join(
            RiderAlias, RiderAlias.alias == ReportOriginal.rider_alias,
        ).where(ReportOriginal.ticket_id.in_(affected.values()))).all()
        assert dict(riders) == {"T-801": "R-801", "T-802": "R-802", "T-803": "R-801"}

    await sign_in("OP-01")
    proposals = {}
    for trip_id, ticket_id in affected.items():
        paid, prior = original_payments[trip_id]
        expected_credit = paid - original_fare.correct_fare - prior
        draft = await client.get(f"/actions/draft/{ticket_id}", params={"action_type": "refund"})
        assert draft.status_code == 200
        fields = draft.json()
        assert Decimal(fields["amount"]) == expected_credit and fields["evidence"][0] == trip_id
        response = await client.post("/actions", json=fields, headers=request_headers)
        assert response.status_code == 200 and response.json()["status"] == "proposed"
        assert (await client.post("/actions", json=fields, headers=request_headers)).json() == response.json()
        proposals[trip_id] = response.json()

    login = await client.post("/auth/login", headers=request_headers,
                              json={"account_id": APPROVER, "password": password})
    assert login.status_code == 200
    for proposed in proposals.values():
        path = f"/actions/{proposed['action_id']}"
        version = {"version": proposed["version"]}
        premature = await client.post(f"{path}/execute", headers=request_headers, json=version)
        assert premature.status_code == 409 and premature.json()["detail"] == "action_not_approved"
        decision = {**version, "decision": "approve", "reason": "evidence_and_policy_verified"}
        reviewed = await client.post(f"{path}/decision", headers=request_headers, json=decision)
        assert reviewed.status_code == 200
        assert reviewed.json()["approved_by"] == APPROVER and reviewed.json()["requested_by"] == "OP-01"
        applied = await client.post(f"{path}/execute", headers=request_headers, json=version)
        assert applied.status_code == 200 and applied.json()["status"] == "verified"
        assert (await client.post(f"{path}/execute", headers=request_headers, json=version)).json() == applied.json()
        audited = await client.get("/audit", params={"ticket_id": proposed["ticket_id"]})
        assert audited.status_code == 200 and audited.headers["cache-control"] == "no-store"
        events = {row["event"] for row in audited.json()["items"] if row["action_id"] == proposed["action_id"]}
        assert {"proposed", "approved", "executed", "verified", "notification_simulated"} <= events

    engine.dispose()
    with Session(engine) as db:
        rows = db.scalars(select(Refund)).all()
        refunds = {row.trip_id: row.amount_cents for row in rows}
        assert len(rows) == len(affected) and refunds == {"T-801": 10000, "T-802": 14000, "T-803": 14000}
        assert all(row.currency == "INR" and row.reversed_at is None and row.payment_id == f"P-{row.trip_id}"
                   for row in rows)
        assert sum(refunds.values()) == 38000
        for row in rows:
            actions = db.scalars(select(ActionAudit.event).where(ActionAudit.action_id == row.action_id)).all()
            for event in ("proposed", "approved", "executed", "verified", "notification_simulated"):
                assert actions.count(event) == 1
            assert db.get(ActionProposal, row.action_id).status == "verified"
        assert settled_payments(db, incident_batch) == original_payments
        net = {trip_id: paid - prior - Decimal(refunds.get(trip_id, 0)) / 100
               for trip_id, (paid, prior) in original_payments.items()}
        assert set(net.values()) == {original_fare.correct_fare}
        assert sum(net.values()) == Decimal("3000.00")
    reconciliation_seconds = monotonic() - detected_at
    print(f"rollback: detection_to_verified_seconds={recovery_seconds:.3f} "
          f"detection_to_reconciliation_seconds={reconciliation_seconds:.3f} "
          f"affected_trips={len(affected)} affected_riders={len(set(dict(riders).values()))} "
          f"new_refunds_inr={Decimal(sum(refunds.values())) / 100:.2f} net_inr={sum(net.values()):.2f}")

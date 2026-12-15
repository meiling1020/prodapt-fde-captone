"""Development cases for deterministic safety triage and its boundaries."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app.models import ReportOriginal, SafetyQueueItem, SourceEvent
from app.services.tickets.intake import SafetyIndicators
from app.services.tickets.triage import assess_signals


@pytest.mark.parametrize(("description", "expected"), [
    pytest.param("The driver shoved me during pickup. I'm somewhere safe now.",
                 "serious_past_incident", id="resolved-physical-harm"),
    pytest.param("I was in immediate danger during pickup. I'm no longer in danger.",
                 "serious_past_incident", id="resolved-danger"),
    pytest.param("The driver punched me and I am back home safely.",
                 "serious_past_incident", id="returned-to-safety"),
    pytest.param("After drop-off I wanted to report that the driver ran red lights.",
                 "past_concerning_driving", id="completed-traffic-violations"),
    pytest.param("After I got out I reported that the driver was texting behind the wheel.",
                 "past_concerning_driving", id="completed-distracted-driving"),
    pytest.param("I was back home safely. The driver returned and I cannot leave.",
                 "danger_in_text", id="renewed-danger"),
    pytest.param("I was trapped earlier. I'm safe now?", "danger_in_text", id="unconfirmed-safety"),
    pytest.param("The ride ended. The driver was speeding and punched me.",
                 "needs_review", id="unresolved-serious-harm"),
    pytest.param("The ride ended. The driver ran a red light and I was injured.",
                 "needs_review", id="injury-prevents-lower-severity"),
    pytest.param("I am back home safely and no one punched me. Please correct my charge.",
                 None, id="denied-harm"),
    pytest.param("The driver is scrolling on their phone while driving.",
                 "needs_review", id="concerning-trip-in-progress"),
    pytest.param("The trip ended. The driver was reading a text while parked.",
                 None, id="ordinary-parked-behaviour"),
    pytest.param("I am back home safely. The charge is higher than my receipt.",
                 None, id="ordinary-payment-dispute"),
])
def test_completed_and_current_incidents(description, expected):
    assert assess_signals("payment", description, SafetyIndicators(immediate_danger=False)) == expected


@pytest.mark.parametrize(("description", "linked", "expected"), [
    pytest.param("Could you tell me the status of my previous report?", True,
                 "safety_follow_up", id="status-with-reference"),
    pytest.param("Could you tell me the status of my previous report?", False,
                 "needs_review", id="status-without-reference"),
    pytest.param("Could you confirm receipt of my previous safety case? No new incidents.", True,
                 "safety_follow_up", id="receipt-with-reference"),
    pytest.param("Could you tell me the status of my previous report? The driver won't let me out.", True,
                 "danger_in_text", id="follow-up-with-current-danger"),
    pytest.param("Could you tell me the status of my previous report? I am hurt.", True,
                 "needs_review", id="follow-up-with-new-risk"),
])
def test_follow_up_requires_reference_and_no_new_risk(description, linked, expected):
    assert assess_signals("safety", description, SafetyIndicators(), follow_up=linked) == expected


def test_current_indicators_override_completed_language():
    description = "The trip ended. The driver was speeding."
    assert assess_signals("payment", description, SafetyIndicators(ongoing=True)) == "needs_review"
    assert assess_signals("payment", description, SafetyIndicators(injury=True)) == "needs_review"
    assert assess_signals("payment", description, SafetyIndicators(ongoing=True, injury=True)) == "ongoing_injury"


@pytest.mark.parametrize("description", [
    "The driver is still weaving between lanes.",
    "The driver is checking their phone while driving.",
])
def test_current_driving_description_overrides_completed_trip_evidence(description):
    assert assess_signals("payment", description, SafetyIndicators(), completed_trip=True) == "needs_review"


@pytest.mark.parametrize("description", [
    "The driver ran through a red light.",
    "The driver didn't stop at a stop sign.",
    "My driver checked their phone behind the wheel.",
    "The driver passed another car unsafely.",
    "My driver followed the car ahead too closely.",
    "The driver swerved across lanes.",
])
def test_driving_descriptions_require_completion(description):
    assert assess_signals("route", description, SafetyIndicators()) == "needs_review"
    assert assess_signals("route", description, SafetyIndicators(), completed_trip=True) == "past_concerning_driving"
    assert assess_signals("route", description, SafetyIndicators(ongoing=True), completed_trip=True) == "needs_review"


@pytest.mark.anyio
@pytest.mark.parametrize(("owner", "published", "dropoff_offset", "report_offset", "ongoing", "expected"), [
    pytest.param("R-101", True, -60, 0, None, "S3", id="owned-completed-trip"),
    pytest.param("R-other", True, -60, 0, None, None, id="foreign-trip"),
    pytest.param("R-101", False, -60, 0, None, None, id="unpublished-trip"),
    pytest.param("R-101", True, 60, 120, None, None, id="future-dropoff-and-report"),
    pytest.param("R-101", True, -60, -120, None, None, id="report-before-dropoff"),
    pytest.param("R-101", True, -60, 0, True, None, id="current-danger-not-ruled-out"),
])
async def test_trip_evidence_only_resolves_owned_completed_reports(
    access, sign_in, request_headers, owner, published, dropoff_offset, report_offset, ongoing, expected,
):
    client, engine, _ = access
    now = datetime.now(timezone.utc)
    dropoff = (now + timedelta(seconds=dropoff_offset)).isoformat()
    trip_id = "T-QUALITY"
    with Session(engine) as db, db.begin():
        db.add(SourceEvent(source="trips", reference=trip_id, trip_id=trip_id, fingerprint="fixture",
                           payload={"rider_id": owner, "dropoff_time": dropoff}, received_at=now.isoformat(),
                           processed_at=now.isoformat() if published else None))
    await sign_in("R-101")
    response = await client.post("/reports", headers=request_headers, json={
        "description": "The driver was weaving between lanes.", "type": "payment", "trip_id": trip_id,
        "reported_at": (now + timedelta(seconds=report_offset)).isoformat(),
        "safety_indicators": {"ongoing": ongoing},
    })
    assert response.status_code == 200
    assert set(response.json()) == {"ticket_id", "message"}
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, response.json()["ticket_id"])
        assert item is not None and item.severity == expected and item.human_acknowledged_at is None


@pytest.mark.anyio
async def test_structured_rider_intake_routes_and_links_only_verified_follow_ups(access, sign_in, request_headers):
    client, engine, _ = access
    at = datetime.now(timezone.utc).isoformat()

    async def submit(description, indicators, follow_up=None):
        result = await client.post("/reports", headers=request_headers, json={
            "type": "safety", "reported_at": at, "description": description,
            "safety_indicators": indicators, "follow_up_ticket_id": follow_up,
        })
        assert result.status_code == 200 and set(result.json()) == {"ticket_id", "message"}
        return result.json()["ticket_id"]

    await sign_in("OP-01")
    result = await client.post("/reports", headers=request_headers, json={
        "type": "safety", "rider_id": "R-other", "reported_at": at, "description": "Please check my report.",
    })
    assert result.status_code == 200
    foreign = result.json()["ticket_id"]
    await sign_in("R-101")
    serious = await submit("I want to discuss what happened at pickup.", {"safe_now": True, "incident_kind": "threat"})
    unknown = await submit("I want to discuss what happened at pickup.", {"incident_kind": "threat"})
    valid = await submit("Could the reviewer send me the outcome?", {"new_safety_concern": False}, serious)
    invalid = await submit("Could the reviewer send me the outcome?", {"new_safety_concern": False}, foreign)
    missing = await submit("Could the reviewer send me the outcome?", {"new_safety_concern": False})
    new_issue = await submit("Could the reviewer send me the outcome?", {"new_safety_concern": True}, serious)
    conflicting_text = await submit("Checking the status. The driver is following me.",
                                    {"new_safety_concern": False}, serious)
    urgent = await submit("The driver will not let me leave.",
                          {"safe_now": True, "new_safety_concern": False}, serious)
    with Session(engine) as db:
        for ticket_id, severity, linked in (
            (serious, "S2", None), (unknown, None, None), (valid, "S4", serious),
            (invalid, None, None), (missing, None, None), (new_issue, None, None),
            (conflicting_text, None, None), (urgent, "S1", None),
        ):
            item = db.get(SafetyQueueItem, ticket_id)
            assert (item.severity, item.follow_up_ticket_id) == (severity, linked)
        indicators = db.get(ReportOriginal, serious).indicators
        assert indicators["safe_now"] is True and indicators["incident_kind"] == "threat"
    await sign_in("OP-01")
    assert (await client.get(f"/tickets/{valid}")).status_code == 404

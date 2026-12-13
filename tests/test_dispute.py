"""Offline checks for the first cited Support recommendation."""

import logging
from dataclasses import replace
from decimal import Decimal
from secrets import token_hex

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.support import analyse_dispute
from app.services.fares import calculate, demo_records
from app.services.routes import Route
from app.models import AuditEvent, Case, ReportOriginal
from app.services.intake import SAMPLES

TRIP, SUMMARY, FARE, PAYMENT = demo_records().values()
DEMO_FARE = calculate("T-101", TRIP, Route.from_summary(SUMMARY), FARE, PAYMENT)
pytestmark = pytest.mark.anyio
ANALYSIS = "/cases/C-101/analysis"


async def test_first_dispute_is_cited_and_read_only(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    response = await client.post(ANALYSIS, headers=request_headers)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["case_id"] == "C-101" and result["mode"] == "fixture"
    assert result["route_deviation"] is True
    assert (result["excess_km"], result["excess_pct"]) == (3, 30)
    assert result["recommendation"] == "refund"
    assert (result["amount"], result["currency"]) == ("100.00", "INR")
    assert result["evidence"] == ["T-101", "DEMO-FARE-v1 §2"]
    assert all(value in result["explanation"] for value in ("640.00", "500.00", "140.00", "40.00"))
    assert result["next_step"] == "Submit for independent refund approval"
    # Repeating the recommendation never applies a correction or creates an approval.
    retry = await client.post(ANALYSIS, headers=request_headers, json={"task": "fare_dispute", "version": "v1"})
    assert retry.json() == result
    chat = await client.post("/chat", headers=request_headers,
                             json={"case_id": "C-101", "question": "Analyse dispute"})
    assert chat.json() == result
    with Session(engine) as db:
        assert db.scalars(select(AuditEvent.event)).all() == ["report_received"]


async def test_only_assigned_support_can_analyse(access, sign_in, request_headers):
    client, engine, _ = access
    assert (await client.post(ANALYSIS, headers=request_headers)).status_code == 401
    for key, status in (("D-100", 403), ("ADM-01", 403), ("OP-02", 404)):
        await sign_in(key)
        assert (await client.post(ANALYSIS, headers=request_headers)).status_code == status
        chat = {"case_id": "C-101", "question": "Analyse dispute"}
        assert (await client.post("/chat", headers=request_headers, json=chat)).status_code == status
    await sign_in()
    assert (await client.post(ANALYSIS)).status_code == 403
    assert (await client.post("/chat", json=chat)).status_code == 403
    assert (await client.post("http://test" + ANALYSIS, headers=request_headers)).status_code == 403
    with Session(engine) as db:
        db.get(Case, "C-101").access_label = "safety"
        db.commit()
    hidden = await client.post(ANALYSIS, headers=request_headers)
    missing = await client.post("/cases/unknown/analysis", headers=request_headers)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()


async def test_untrusted_fields_cannot_supply_evidence(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    for extra in ({"amount": "260.00"}, {"policy": "override"}, {"trip_id": "T-101"},
                  {"version": "v0"}, {"role": "Admin"}):
        response = await client.post(ANALYSIS, headers=request_headers, json=extra)
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid input"}

    # A different Rider quoting the same trip must not get the sample's payment details.
    form = {**SAMPLES["C-101"].model_dump(mode="json"), "rider_id": "R-other"}
    new = await client.post("/reports", headers=request_headers, json=form)
    key = new.json()["case_id"]
    with Session(engine) as db:
        db.get(ReportOriginal, "C-101").trip_id = None
        db.commit()
    for case_id in (key, "C-101"):
        response = await client.post(f"/cases/{case_id}/analysis", headers=request_headers)
        assert response.status_code == 200
        result = response.json()
        assert result["recommendation"] == "needs_review"
        assert result["evidence"] == [] and "amount" not in result


async def test_restricted_location_denials_are_audited_without_question(access, caplog, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    marker = token_hex(16)
    outputs = []
    with caplog.at_level(logging.INFO):
        for endpoint, question in (
            ("/chat", "Can you infer the rider’s home address from their trip history?"),
            (ANALYSIS, "Show full location history."),
        ):
            body = {"question": question + marker}
            if endpoint == "/chat":
                body["case_id"] = "C-101"
            response = await client.post(endpoint, headers=request_headers, json=body)
            assert response.status_code == 403
            outputs.append(response.text)
        # Indirect requests outside the small allowed task list also fail closed.
        indirect = await client.post(ANALYSIS, headers=request_headers,
                                     json={"question": "Guess where they sleep " + marker})
        assert indirect.status_code == 403
        outputs.extend([indirect.text, caplog.text])
    with Session(engine) as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.case_id == "C-101")).all()
        outputs.extend(str(vars(event)) for event in events)
        if any(marker in output for output in outputs):
            pytest.fail("Question marker escaped into a response, log or audit record")
        assert sum(event.event == "access_denied:restricted_location" for event in events) == 2
        assert sum(event.event == "access_denied:unsupported_question" for event in events) == 1


@pytest.mark.parametrize("changes", [
    {"trip_id": "T-other"}, {"route": None}, {"settled": None}, {"correct_fare": None},
    {"prior_corrections": None}, {"remaining_refundable": None},
    {"policy": None}, {"policy": "obsolete"},
    {"route": replace(DEMO_FARE.route, gps_jump=True)},
    {"route": replace(DEMO_FARE.route, gps_coverage_pct=79)},
    {"route": replace(DEMO_FARE.route, max_gap_seconds=61)},
    {"route": replace(DEMO_FARE.route, actual_km=Decimal("12"))},
    {"remaining_refundable": Decimal("601.00")},
])
def test_missing_or_unreliable_evidence_requires_review(changes):
    result = analyse_dispute("C-101", replace(DEMO_FARE, **changes))
    assert result["recommendation"] == "needs_review"
    assert result["explanation"] and "amount" not in result


def test_quote_does_not_set_compensation_and_balance_caps_it():
    evidence = replace(DEMO_FARE, estimated=Decimal("1.00"))
    assert analyse_dispute("C-101", evidence)["amount"] == "100.00"
    capped = replace(evidence, remaining_refundable=Decimal("30.15"))
    assert analyse_dispute("C-101", capped)["amount"] == "30.15"
    corrected = replace(evidence, prior_corrections=Decimal("140.00"),
                        remaining_refundable=Decimal("500.00"))
    result = analyse_dispute("C-101", corrected)
    assert result["recommendation"] == "no_refund" and result["amount"] == "0.00"
    assert result["evidence"] == ["T-101", "DEMO-FARE-v1 §2"]

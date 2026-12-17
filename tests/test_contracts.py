"""Offline contract checks. All records below are synthetic."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy.orm import Session
from pydantic import ValidationError

from app.contracts import Action, TicketRecord, DenialEvent, Trip, validate_links
from app.models import Account, Role
from app.security.scopes import ToolRead, ToolScope, permits_read

TRIP = dict(
    trip_id="T-1", rider_id="RIDER-01", driver_id="D-1", pickup_zone="Z1", dropoff_zone="Z2",
    request_time="2026-12-12T15:30:00+05:30", pickup_time="2026-12-12T10:02:00Z",
    dropoff_time="2026-12-12T10:12:00Z", pickup_latlon=[1.25, 2.5], dropoff_latlon=[3, 4],
    estimated_fare="380.00", final_fare="640.10", currency="INR", trip_miles=2.5,
    trip_time=600, provenance="synthetic", evidence_version="v1",
)
CASE = dict(ticket_id="TKT-1", trip_id="T-1", type="fare_dispute", description="Example",
            access_label="support", assigned_to="OP-01", evidence_version="v1")
ACTION = dict(action_id=UUID(int=1), ticket_id="TKT-1", action_type="refund", target="PAY-1",
              requested_by="OP-01", reason="Overcharge", evidence="E-1", impact="Return excess",
              policy="Fare §2", policy_version="v1", status="proposed", amount="100.00", currency="INR")
DENIAL = dict(occurred_at=TRIP["request_time"], action="read", resource_type="queue",
              reason_code="no_grant")


def test_utc_exact_money_and_restricted_exports():
    trip = Trip(**TRIP)
    assert trip.request_time == datetime(2026, 12, 12, 10, tzinfo=timezone.utc)
    assert trip.request_time.tzinfo == timezone.utc
    assert trip.final_fare == Decimal("640.10")
    assert trip.model_dump(mode="json")["final_fare"] == "640.10"
    assert (trip.currency, trip.provenance) == ("INR", "synthetic")
    for record, hidden in [(trip, "latlon"), (TicketRecord(**CASE), "description")]:
        assert hidden not in record.model_dump_json() and hidden not in repr(record)


@pytest.mark.parametrize("changes", [
    {"pickup_time": "2026-12-12T10:00:00"}, {"pickup_time": 100},
    {"pickup_time": "2026-12-12T11:00:00Z"}, {"trip_id": 4}, {"driver_id": " "},
    {"pickup_latlon": [91, 0]}, {"dropoff_latlon": [0]}, {"pickup_latlon": [0, -181]},
    {"estimated_fare": "1.001"}, {"final_fare": 0.1}, {"final_fare": "-1"},
    {"currency": "inr"}, {"trip_miles": True}, {"trip_time": float("inf")},
])
def test_invalid_trip(changes):
    with pytest.raises(ValidationError):
        Trip(**(TRIP | changes))


@pytest.mark.parametrize("changes", [
    {"severity": "S1"}, {"access_label": "public"}, {"assigned_to": None},
    {"type": "safety"}, {"type": "unknown"},
    {"type": "safety", "access_label": "safety", "severity": "S5"},
])
def test_invalid_routing(changes):
    with pytest.raises(ValidationError):
        TicketRecord(**(CASE | changes))


@pytest.mark.parametrize("changes", [
    {"amount": "0"}, {"amount": None}, {"currency": None}, {"status": "paid"},
    {"action_id": "bad"}, {"status": "approved"}, {"approved_by": "ADM-01"},
    {"status": "verified", "approved_by": "OP-01"}, {"policy": " "},
    {"action_type": "deactivate_driver"},
    {"action_type": "legal_disclosure", "amount": None, "currency": None},
])
def test_invalid_action(changes):
    with pytest.raises(ValidationError):
        Action(**(ACTION | changes))


def test_valid_approval_and_non_financial_actions():
    assert Action(**(ACTION | dict(status="withdrawn"))).approved_by is None
    assert Action(**(ACTION | dict(status="verified", approved_by="ADM-02"))).amount == 100
    suspension = ACTION | dict(action_type="deactivate_driver", target="D-1", amount=None, currency=None)
    assert Action(**suspension).approved_by is None
    assert Action(**(suspension | dict(action_type="legal_disclosure", legal_reference="L-1")))


def test_unique_ids_and_bound_links():
    trip, case, action = Trip(**TRIP), TicketRecord(**CASE), Action(**ACTION)
    validate_links([trip], [case], [action])
    for records in [([trip, trip], [], []), ([trip], [case, case], []),
                    ([trip], [case], [action, action]), ([], [case], []), ([], [], [action])]:
        with pytest.raises(ValueError):
            validate_links(*records)


def test_case_free_denial_uses_codes_only():
    event = DenialEvent(**DENIAL)
    assert event.actor_id is event.resource_ref is None
    assert event.occurred_at.tzinfo == timezone.utc
    assert DenialEvent(**DENIAL, actor_id="OP-01", resource_ref=UUID(int=3))
    for field in ("password", "session_token", "question", "location", "reason_code", "actor_id", "resource_ref"):
        with pytest.raises(ValidationError) as error:
            DenialEvent(**(DENIAL | {field: "private test input"}))
        assert "private test input" not in str(error.value)


@pytest.mark.parametrize("model,record", [(Trip, TRIP), (TicketRecord, CASE), (Action, ACTION),
                                         (DenialEvent, DENIAL)])
def test_evaluation_labels_rejected(model, record):
    with pytest.raises(ValidationError):
        model(**record, gt_decision="held_out")


def test_pending_safety_is_restricted_even_with_matching_grant():
    pending = TicketRecord(**(CASE | dict(type="safety", access_label="safety", severity="S1",
                                        trip_id=None, assigned_to=None)))
    validate_links([], [pending], [])
    scope = ToolScope.from_case(pending, "safety_review")
    read = ToolRead(tool="get_safety_case_status", ticket_id="TKT-1", evidence_version="v1")
    admin = Account(id="ADM-01", active=True, role=Role.ADMIN, grants=["safety_team"])
    assert not permits_read(admin, "safety", scope, read)


@pytest.mark.parametrize("agent,task,workspace,grant,tools", [
    ("support", "fare_dispute", "support", "support",
     ["trip_summary", "route_summary", "fare_breakdown", "payment_status", "policy_search"]),
    ("fraud", "fraud_review", "support", "support", [
        "route_summary", "gps_consistency"]),
    ("safety", "safety_review", "safety", "safety_team",
     ["get_safety_case_status", "get_safety_policy", "classify_safety_report"]),
    ("driver_compliance", "licence_review", "compliance", "compliance",
     ["driver_profile", "licence_ocr"]),
])
def test_each_tool_requires_user_agent_and_matching_resource(agent, task, workspace, grant, tools):
    user = Account(id="ADM-01", active=True, role=Role.ADMIN, grants=[grant])
    binding = dict(ticket_id="TKT-1", evidence_version="v1")
    scope = ToolScope(**binding, task=task, workspace=workspace, assigned_to=user.id,
                      trip_id="T-1", driver_id="D-1", document_ids=("DOC-1", "DOC-2"))
    for tool in tools:
        target = {}
        if workspace == "support" and tool != "policy_search":
            target["trip_id"] = "T-1"
        if workspace == "compliance":
            target["driver_id"] = "D-1"
            if tool == "licence_ocr":
                target["document_id"] = "DOC-2"
        read = ToolRead(**binding, tool=tool, **target)
        assert permits_read(user, agent, scope, read)
        for field in ("ticket_id", "evidence_version", "trip_id", "driver_id", "document_id"):
            assert not permits_read(user, agent, scope, read.model_copy(update={field: "other"}))
        for other in ("support", "fraud", "safety", "driver_compliance"):
            if other != agent:
                assert not permits_read(user, other, scope, read)
        for forbidden in ("gt_decision", "unmask", "approve", "execute", "raw_gps",
                          "licence_ocr", "get_safety_policy", "gps_consistency", "trip_summary"):
            if forbidden not in tools:
                assert not permits_read(user, agent, scope, read.model_copy(update={"tool": forbidden}))
        for change in ({"assigned_to": "ADM-02"}, {"workspace": "legal"}):
            assert not permits_read(user, agent, scope.model_copy(update=change), read)
    user.grants.clear()
    assert not permits_read(user, agent, scope, read)
    user.grants.append(grant)
    user.active = False
    assert not permits_read(user, agent, scope, read)


@pytest.mark.anyio
async def test_current_principal_and_matching_support_case(access):
    _, engine, _ = access
    case = TicketRecord(**CASE)
    scope = ToolScope.from_case(case, "fare_dispute")
    assert "description" not in scope.model_dump()
    read = ToolRead(tool="trip_summary", ticket_id="TKT-1", evidence_version="v1", trip_id="T-1")
    with Session(engine) as db:
        operator = db.get(Account, "OP-01")
        assert permits_read(operator, "support", scope, read)
        for other in ("OP-02", "ADM-01", "D-100"):
            assert not permits_read(db.get(Account, other), "support", scope, read)
        # A task created earlier must stop working when the operator loses access.
        operator.active = False
        db.commit()
        assert not permits_read(operator, "support", scope, read)


def test_no_evaluation_selector_or_extra_fields_on_tool_calls():
    with pytest.raises(ValidationError):
        ToolRead(tool="trip_summary", ticket_id="TKT-1", evidence_version="v1", trip_id="T-1",
                 fields=["gt_decision"])

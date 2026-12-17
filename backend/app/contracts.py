"""Validated input records, separate from database rows and public API responses."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AliasChoices, AfterValidator, AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field,
    model_validator,
)


GPSPattern = Literal["isolated_spike", "separate_jumps"]


def timestamp_input(value: object) -> object:
    # Numeric timestamps are ambiguous because sources use different units.
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


def utc(value: datetime) -> datetime:
    # AwareDatetime rejects missing offsets before this conversion runs.
    return value.astimezone(timezone.utc)


def exact_money(value: object) -> object:
    # Accept decimal text or exact values. A binary float may already be rounded.
    if type(value) not in (Decimal, str, int):
        raise ValueError("expected exact money")
    return value


Timestamp = Annotated[AwareDatetime, Field(strict=True), BeforeValidator(timestamp_input), AfterValidator(utc)]
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2),
                  BeforeValidator(exact_money)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Text = Annotated[str, Field(min_length=1)]
Number = Annotated[float, Field(strict=True, ge=0)]
Coordinates = tuple[Annotated[float, Field(strict=True, ge=-90, le=90)],
                    Annotated[float, Field(strict=True, ge=-180, le=180)]]
CaseType = Literal["fare_dispute", "route", "lost_item", "payment", "safety"]


class Contract(BaseModel):
    # Reject unexpected fields, including evaluation answers, at the boundary.
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True,
                              allow_inf_nan=False, hide_input_in_errors=True)


class Trip(Contract):
    trip_id: Text
    rider_id: str = Field(pattern=r"^(R|RIDER)-[A-Za-z0-9_-]+$")
    driver_id: str = Field(pattern=r"^(D|DRIVER)-[A-Za-z0-9_-]+$")
    request_time: Timestamp
    pickup_time: Timestamp
    dropoff_time: Timestamp
    pickup_zone: Text
    dropoff_zone: Text
    # Only the restricted processor needs precise points. Normal exports omit them.
    pickup_latlon: Coordinates = Field(exclude=True, repr=False)
    dropoff_latlon: Coordinates = Field(exclude=True, repr=False)
    estimated_fare: Money
    final_fare: Money
    currency: Currency
    trip_miles: Number
    trip_time: Number
    provenance: Text
    evidence_version: Text

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if not self.request_time <= self.pickup_time <= self.dropoff_time:
            raise ValueError("invalid trip chronology")
        return self


class TicketRecord(Contract):
    # The frozen import format still uses case_id.
    ticket_id: Text = Field(validation_alias=AliasChoices("ticket_id", "case_id"),
                            serialization_alias="case_id")
    trip_id: Text | None = None
    type: CaseType
    severity: Literal["S1", "S2", "S3", "S4"] | None = None
    description: Text = Field(exclude=True, repr=False)
    access_label: Literal["support", "safety", "legal"]
    assigned_to: Text | None = None
    evidence_version: Text
    policy_version: Text | None = None

    @model_validator(mode="after")
    def check_routing(self) -> Self:
        # Intake promotes even a fare complaint to safety when danger is detected.
        restricted = self.access_label == "safety"
        if (self.type == "safety") != restricted:
            raise ValueError("safety type and label must match")
        if not restricted and (self.severity is not None or not self.assigned_to):
            raise ValueError("only safety can have severity or await assignment")
        return self


class Action(Contract):
    action_id: UUID
    ticket_id: Text
    action_type: Literal["refund", "deactivate_driver", "legal_disclosure"]
    target: Text
    requested_by: Text
    approved_by: Text | None = None
    legal_reference: Text | None = None
    status: Literal["proposed", "approved", "rejected", "withdrawn", "executed", "verified", "reversed"]
    reason: Text
    evidence: Text
    impact: Text
    policy: Text
    policy_version: Text
    amount: Money | None = None
    currency: Currency | None = None

    @model_validator(mode="after")
    def check_details(self) -> Self:
        # This checks a record's consistency. It never authorises an operation.
        needs_approval = self.status not in ("proposed", "rejected", "withdrawn")
        if needs_approval != bool(self.approved_by) or self.requested_by == self.approved_by:
            raise ValueError("invalid independent approval")
        if self.action_type == "refund":
            if not self.amount or not self.currency:
                raise ValueError("refund requires a positive amount and currency")
        elif self.amount is not None or self.currency is not None:
            raise ValueError("money only applies to refunds")
        if (self.action_type == "legal_disclosure") != bool(self.legal_reference):
            raise ValueError("legal reference required only for disclosure")
        return self


class DenialEvent(Contract):
    """A session or queue denial may happen before a case or actor is known."""
    occurred_at: Timestamp
    actor_id: str | None = Field(default=None, pattern=r"^(OP|ADM|D)-[A-Za-z0-9_-]{1,48}$")
    action: Literal["sign_in", "read", "analyse", "ask", "call_tool", "approve", "unmask"]
    resource_type: Literal["session", "queue", "case", "trip", "document", "action", "tool"]
    # Only attach an opaque reference if the audit policy permits it.
    resource_ref: UUID | None = None
    reason_code: Literal["no_grant", "unassigned", "revoked_session", "restricted_location",
                         "unsupported_question", "wrong_scope", "invalid_credentials"]


def validate_links(trips: list[Trip], cases: list[TicketRecord], actions: list[Action]) -> None:
    """Check a complete set of records before import. Missing trip links can await follow-up."""
    trip_ids = {trip.trip_id for trip in trips}
    case_ids = {case.ticket_id for case in cases}
    if (len(trip_ids) != len(trips) or len(case_ids) != len(cases)
            or len({action.action_id for action in actions}) != len(actions)):
        raise ValueError("duplicate record ID")
    if any(case.trip_id is not None and case.trip_id not in trip_ids for case in cases):
        raise ValueError("unknown trip")
    if any(action.ticket_id not in case_ids for action in actions):
        raise ValueError("unknown case")

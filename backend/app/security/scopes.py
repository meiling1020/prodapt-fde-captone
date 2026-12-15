"""Read-only tool permissions for server-selected tasks. No tool runs here."""

from typing import Literal

from ..contracts import TicketRecord, Contract, Text
from ..models import Account
from .access import permissions


# Each entry requires BOTH the operator's grant and the specialist's task.
# Compliance is a separate workspace, never a new label on a support case.
TASKS = {
    "ticket_overview": ("support", "support", frozenset({"ticket_summary"})),
    "fare_dispute": ("support", "support", frozenset({
        "trip_summary", "route_summary", "fare_breakdown", "payment_status", "policy_search",
    })),
    "route_complaint": ("support", "support", frozenset({"route_summary"})),
    # Fraud receives only the GPS evidence needed for the scoped handoff.
    "fraud_review": ("fraud", "support", frozenset({
        "route_summary", "gps_consistency",
    })),
    "safety_review": ("safety", "safety_team", frozenset({
        "classify_safety_report", "get_safety_policy", "get_safety_case_status",
    })),
    "licence_review": ("driver_compliance", "compliance", frozenset({
        "driver_profile", "licence_ocr",
    })),
}


CaseTask = Literal["fare_dispute", "route_complaint", "fraud_review",
                   "safety_review", "ticket_overview"]


class ToolScope(Contract):
    """Trusted task binding from the server, never from chat or a tool argument."""
    task: CaseTask | Literal["licence_review"]
    assigned_to: Text | None
    ticket_id: Text
    evidence_version: Text
    workspace: Literal["support", "safety", "legal", "compliance"]
    trip_id: Text | None = None
    driver_id: Text | None = None
    document_ids: tuple[Text, ...] = ()

    @classmethod
    def from_case(cls, case: TicketRecord, task: CaseTask) -> "ToolScope":
        # Copy only the binding. Never carry complaint text into an agent task.
        return cls(task=task, assigned_to=case.assigned_to, workspace=case.access_label,
                   ticket_id=case.ticket_id, evidence_version=case.evidence_version,
                   trip_id=case.trip_id if case.access_label == "support" else None)


class ToolRead(Contract):
    """The resource requested by a specialist. No generic field selector is allowed."""
    tool: Text
    ticket_id: Text
    evidence_version: Text
    trip_id: Text | None = None
    driver_id: Text | None = None
    document_id: Text | None = None


def permits_read(account: Account, agent: str, scope: ToolScope, request: ToolRead) -> bool:
    """Pass the current account and authoritative scope on every read."""
    specialist, grant, tools = TASKS[scope.task]
    if agent != specialist or request.tool not in tools or grant not in permissions(account):
        return False
    # A pending assignment never acts as a wildcard, even for a Safety Admin.
    if not scope.assigned_to or scope.assigned_to != account.id:
        return False
    if request.ticket_id != scope.ticket_id or request.evidence_version != scope.evidence_version:
        return False

    # Never let a specialist add another kind of resource to an allowed lookup.
    if agent == "driver_compliance":
        if (scope.workspace != "compliance" or request.trip_id is not None
                or not scope.driver_id or request.driver_id != scope.driver_id):
            return False
        if request.tool == "driver_profile":
            return request.document_id is None
        return request.document_id in scope.document_ids

    if request.driver_id is not None or request.document_id is not None:
        return False
    if agent == "safety":
        # Review uses only the case reference. Urgent intake never calls this code.
        return scope.workspace == "safety" and request.trip_id is None
    if scope.workspace != "support":
        return False
    if request.tool in ("policy_search", "ticket_summary"):
        return request.trip_id is None
    return scope.trip_id is not None and request.trip_id == scope.trip_id

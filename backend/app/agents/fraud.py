"""Fraud checks GPS reliability only. A jump cannot establish intent."""

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from typing_extensions import NotRequired, TypedDict

from ..contracts import Contract, Text


class GPSRequest(Contract):
    ticket_id: Text
    trip_id: Text
    evidence_version: Text
    reason: Literal["gps_jump"] = "gps_jump"


class GPSFinding(Contract):
    # Echo the full binding so Support can reject a valid result for another trip.
    request: GPSRequest
    reliability: Literal["uncertain"] = "uncertain"
    uncertainty: Literal["unexplained_jump", "inconclusive"]
    evidence: tuple[Literal["route_summary"], Literal["gps_consistency"]] = (
        "route_summary", "gps_consistency")
    next_step: Literal["needs_review"] = "needs_review"


class InvestigationState(TypedDict):
    request: GPSRequest
    confirmed: NotRequired[bool | None]
    finding: NotRequired[GPSFinding | None]


@dataclass
class InvestigationContext:
    tools: AbstractAsyncContextManager = field(repr=False)


async def read_gps_signals(state: InvestigationState, runtime: Runtime[InvestigationContext]) -> dict:
    async with runtime.context.tools as (client, args):
        # Only read the route bound to the Support handoff.
        if GPSRequest(**args) != state["request"]:
            return {"confirmed": None}
        summary = await client.call_tool("route_summary", args)
        check = await client.call_tool("gps_consistency", args)
        if (summary.isError or check.isError or not summary.structuredContent
                or not check.structuredContent):
            return {"confirmed": None}
        return {"confirmed": (summary.structuredContent.get("gps_jump") is True
                              and check.structuredContent.get("implausible_legs", 0) > 0)}


def assess_reliability(state: InvestigationState) -> dict:
    confirmed = state["confirmed"]
    if confirmed is None:
        return {"finding": None}
    # Disagreement still leaves the route uncertain.
    uncertainty = "unexplained_jump" if confirmed else "inconclusive"
    return {"finding": GPSFinding(request=state["request"], uncertainty=uncertainty)}


builder = StateGraph(InvestigationState, context_schema=InvestigationContext)
builder.add_node(read_gps_signals)
builder.add_node(assess_reliability)
builder.add_edge(START, "read_gps_signals")
builder.add_edge("read_gps_signals", "assess_reliability")
builder.add_edge("assess_reliability", END)
workflow = builder.compile()


async def investigate(tools, request: GPSRequest) -> GPSFinding | None:
    """Run the GPS investigation with the scoped MCP session supplied by Support."""
    with tracing_context(enabled=False):
        result = await workflow.ainvoke({"request": request}, context=InvestigationContext(tools))
    return result["finding"]

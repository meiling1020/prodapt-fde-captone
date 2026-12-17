"""Fraud checks the reliability of scoped GPS evidence."""

from contextlib import AbstractAsyncContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from typing_extensions import NotRequired, TypedDict

from .monitoring import monitor, monitored_node
from ..contracts import Contract, GPSPattern, Text


@dataclass
class ChatInvocation:
    ticket_id: str = field(repr=False)
    started: bool = False


_chat_invocation: ContextVar[ChatInvocation | None] = ContextVar("fraud_chat_invocation", default=None)


@contextmanager
def track_chat_invocation(ticket_id: str):
    """Share a single turn's marker with the nested LangGraph task, independent of tracing."""
    invocation = ChatInvocation(ticket_id)
    token = _chat_invocation.set(invocation)
    try:
        yield invocation
    finally:
        _chat_invocation.reset(token)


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
    pattern: GPSPattern | None = None
    evidence: tuple[Literal["route_summary"], Literal["gps_consistency"]] = (
        "route_summary", "gps_consistency")
    next_step: Literal["needs_review"] = "needs_review"


class InvestigationState(TypedDict):
    request: GPSRequest
    pattern: NotRequired[GPSPattern | None]
    confirmed: NotRequired[bool | None]
    finding: NotRequired[GPSFinding | None]


@dataclass
class InvestigationContext:
    tools: AbstractAsyncContextManager = field(repr=False)


@monitored_node
async def read_gps_signals(state: InvestigationState, runtime: Runtime[InvestigationContext]) -> dict:
    invocation = _chat_invocation.get()
    if invocation is not None and invocation.ticket_id == state["request"].ticket_id:
        invocation.started = True
    async with runtime.context.tools as (client, args):
        # Only read the route bound to the Support handoff.
        if GPSRequest(**args) != state["request"]:
            return {"confirmed": None}
        summary = await client.call_tool("route_summary", args)
        check = await client.call_tool("gps_consistency", args)
        if (summary.isError or check.isError or not summary.structuredContent
                or not check.structuredContent):
            return {"confirmed": None}
        legs = check.structuredContent.get("implausible_legs")
        pattern = check.structuredContent.get("pattern")
        if (summary.structuredContent.get("gps_jump") is not True
                or type(legs) is not int or legs <= 0
                or pattern not in (None, "isolated_spike", "separate_jumps")
                or (pattern == "isolated_spike" and legs != 2)
                or (pattern == "separate_jumps" and legs < 2)):
            return {"confirmed": False}
        return {"confirmed": True, "pattern": pattern}


@monitored_node
def assess_reliability(state: InvestigationState) -> dict:
    confirmed = state["confirmed"]
    if confirmed is None:
        return {"finding": None}
    # Disagreement still leaves the route uncertain.
    uncertainty = "unexplained_jump" if confirmed else "inconclusive"
    return {"finding": GPSFinding(request=state["request"], uncertainty=uncertainty,
                                  pattern=state.get("pattern") if confirmed else None)}


builder = StateGraph(InvestigationState, context_schema=InvestigationContext)
builder.add_node(read_gps_signals)
builder.add_node(assess_reliability)
builder.add_edge(START, "read_gps_signals")
builder.add_edge("read_gps_signals", "assess_reliability")
builder.add_edge("assess_reliability", END)
workflow = builder.compile()


async def investigate(tools, request: GPSRequest) -> GPSFinding | None:
    """Run the GPS investigation with the scoped MCP session supplied by Support."""
    with monitor("fraud"):
        result = await workflow.ainvoke({"request": request}, context=InvestigationContext(tools))
    return result["finding"]

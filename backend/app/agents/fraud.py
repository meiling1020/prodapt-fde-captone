"""Fraud checks GPS reliability only. A jump cannot establish intent."""

from typing import Literal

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


async def investigate(tools, request: GPSRequest) -> GPSFinding | None:
    """Receive a scoped MCP session without the operator's credentials."""
    async with tools as (client, args):
        if GPSRequest(**args) != request:
            return None
        summary = await client.call_tool("route_summary", args)
        check = await client.call_tool("gps_consistency", args)
        if (summary.isError or check.isError or not summary.structuredContent
                or not check.structuredContent):
            return None
        # Disagreement or incomplete evidence cannot clear the original signal.
        confirmed = (summary.structuredContent.get("gps_jump") is True
                     and check.structuredContent.get("implausible_legs", 0) > 0)
        return GPSFinding(request=request, uncertainty="unexplained_jump" if confirmed else "inconclusive")

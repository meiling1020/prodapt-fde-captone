"""Fraud checks GPS reliability only. A jump cannot establish intent."""

from typing import Literal

from ..contracts import Contract, Text
from ..tools.mcp_server import connect


class GPSRequest(Contract):
    case_id: Text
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


async def investigate(engine, token, request: GPSRequest) -> GPSFinding | None:
    """Use a separate MCP session. The operator's token stays in the backend."""
    async with connect(engine, token, agent="fraud", task="gps_investigation",
                       case_id=request.case_id) as (client, args):
        if GPSRequest(**args) != request:
            return None
        summary = await client.call_tool("route_summary", args)
        check = await client.call_tool("gps_consistency", args)
        if (summary.isError or check.isError or not summary.structuredContent
                or not check.structuredContent):
            return None
        # Disagreement or incomplete evidence cannot clear the original signal.
        confirmed = (summary.structuredContent.get("gps_jump") is True
                     and check.structuredContent.get("status") == "implausible_speed")
        return GPSFinding(request=request, uncertainty="unexplained_jump" if confirmed else "inconclusive")

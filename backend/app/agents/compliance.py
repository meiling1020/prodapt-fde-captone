"""Compare protected licence findings through the assigned read-only MCP tools."""

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from typing_extensions import NotRequired, TypedDict

from .monitoring import monitor, monitored_node
from ..security.access import digest, session_account
from ..tools.mcp_server import binding, connect

ISSUING_ZONE = ZoneInfo("Asia/Kolkata")


def compare(findings, *, review_date):
    """Use issue-local dates. Expiry is inclusive and does not establish authenticity."""
    current, prior = findings.get("current", {}), findings.get("prior", {})
    current_readable = current.get("status") == "readable"
    prior_readable = prior.get("status") == "readable"
    expired = (datetime.fromisoformat(current["expiry"]).date() < review_date
               if current_readable else None)
    changed = (current["licence_token"] != prior["licence_token"]
               if current_readable and prior_readable else None)
    issues = []
    if not current_readable or not prior_readable:
        issues.append("missing_or_unreadable_evidence")
    if expired:
        issues.append("expired")
    if changed:
        issues.append("identifier_changed")
    disposition = "needs_review" if issues else "checks_passed"
    return {
        "disposition": disposition, "expired": expired, "identifier_changed": changed,
        "current_expiry": current.get("expiry") if current_readable else None,
        "prior_expiry": prior.get("expiry") if prior_readable else None,
        "document_status": {"current": current.get("status", "unavailable"),
                            "prior": prior.get("status", "unavailable")},
        "issues": issues, "review_date": review_date.isoformat(),
        "next_step": ("Ask the compliance reviewer to verify the evidence." if issues else
                      "Expiry and identifier checks passed. Authenticity remains unverified."),
    }


def issuing_date():
    return datetime.now(ISSUING_ZONE).date()


class ReviewState(TypedDict):
    review_id: str
    evidence_version: NotRequired[str]
    comparison: NotRequired[dict]
    result: NotRequired[dict]


@dataclass
class ReviewContext:
    engine: Engine = field(repr=False)
    token: str = field(repr=False)


@monitored_node
async def compare_licences(state: ReviewState, runtime: Runtime[ReviewContext]) -> dict:
    context = runtime.context
    review_id = state["review_id"]
    async with connect(context.engine, context.token, agent="driver_compliance", task="licence_review",
                       ticket_id=review_id) as (tools, args):
        profile = await tools.call_tool("driver_profile", args)
        if profile.isError or not profile.structuredContent:
            raise PermissionError
        references = profile.structuredContent.get("documents", [])
        findings = {}
        for item in references:
            result = await tools.call_tool("licence_ocr", {**args, "document_id": item["document_id"]})
            if not result.isError and result.structuredContent:
                findings[item["slot"]] = result.structuredContent
    # Compare protected identifiers within this step. Graph state carries only the safe result.
    comparison = dict(compare(findings, review_date=issuing_date()), review_id=review_id, evidence=references)
    return {"comparison": comparison, "evidence_version": args["evidence_version"]}


@monitored_node
def verify_review_binding(state: ReviewState, runtime: Runtime[ReviewContext]) -> dict:
    context = runtime.context
    with Session(context.engine) as db:
        account = session_account(db, digest(context.token))
        current = binding(db, account, "driver_compliance", "licence_review", state["review_id"])
        # A reassignment or an evidence change invalidates the comparison before display.
        if current.evidence_version != state["evidence_version"]:
            raise PermissionError
    return {"result": dict(state["comparison"], evidence_version=current.evidence_version)}


builder = StateGraph(ReviewState, context_schema=ReviewContext)
builder.add_node(compare_licences)
builder.add_node(verify_review_binding)
builder.add_edge(START, "compare_licences")
builder.add_edge("compare_licences", "verify_review_binding")
builder.add_edge("verify_review_binding", END)
workflow = builder.compile()


async def review(engine, token, review_id):
    """Return a verified comparison for the assigned compliance reviewer."""
    try:
        with monitor("compliance"):
            result = await workflow.ainvoke({"review_id": review_id}, context=ReviewContext(engine, token))
        return result["result"]
    except (PermissionError, HTTPException, SQLAlchemyError):
        raise HTTPException(404, "Compliance review unavailable") from None


async def answer_question(engine, token, review_id):
    """Return only the authorised review summary to the Support conversation."""
    result = await review(engine, token, review_id)
    findings = ", ".join(result["issues"]) or "No discrepancies recorded"
    return f"{result['disposition']}. {findings}. {result['next_step']}".replace("_", " ")

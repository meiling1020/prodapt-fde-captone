"""Compare protected licence findings through the assigned read-only MCP tools."""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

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


async def review(engine, token, review_id):
    """Keep raw OCR, identity tokens and document bytes out of the response."""
    def current_scope(db):
        account = session_account(db, digest(token))
        return binding(db, account, "driver_compliance", "licence_review", review_id)

    try:
        async with connect(engine, token, agent="driver_compliance", task="licence_review",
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
        # Do not combine observations across a change of assignment or evidence.
        with Session(engine) as db:
            if current_scope(db).evidence_version != args["evidence_version"]:
                raise PermissionError
        return dict(compare(findings, review_date=issuing_date()),
                    review_id=review_id, evidence=references)
    except (PermissionError, HTTPException, SQLAlchemyError):
        raise HTTPException(404, "Compliance review unavailable") from None

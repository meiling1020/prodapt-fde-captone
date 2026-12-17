"""Authenticated lookup for the synthetic policy reference catalogue."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account
from ...security.access import COOKIE, current_account, digest, permissions, session_account
from ...services.audit import record_access_denial
from ...services.evidence import policy_pdfs
from ..auth import require_same_origin

router = APIRouter()


class PolicyLookup(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    city: policy_pdfs.City
    category: policy_pdfs.Category
    event_at: AwareDatetime
    query: str = Field(min_length=1, max_length=600, repr=False)


@router.post("/policies/search", dependencies=[Depends(require_same_origin)])
def lookup(body: PolicyLookup, request: Request, account: Account = Depends(current_account),
           db: Session = Depends(get_db)):
    grant = policy_pdfs.CATEGORY_GRANT.get(body.category, "support")
    if grant not in permissions(account):
        record_access_denial(db, "policy_pdf_search", "permission_required", account.id)
        raise HTTPException(403, "Access denied")

    if db.info.get("region") and body.city != db.info["region"]:
        raise HTTPException(404, "Record unavailable")

    def applicable():
        return policy_pdfs.applicable(policy_pdfs.CORPUS, body.city, body.category, body.event_at)

    try:
        doc = applicable()
        if doc is None:
            return {"status": "needs_review", "reason": "no_applicable_policy", "citations": []}
        bind = db.get_bind()
        result = policy_pdfs.lookup(policy_pdfs.index_path(bind.url.database), policy_pdfs.CORPUS, doc, body.query)
        # Recheck revocation and the applicable version before sending any excerpts.
        with Session(bind) as fresh:
            actor = session_account(fresh, digest(request.cookies[COOKIE]))
            if grant not in permissions(actor):
                raise HTTPException(403, "Access denied")
        if applicable() != doc:
            return {"status": "needs_review", "reason": "policy_changed", "citations": []}
        return result
    except policy_pdfs.CatalogueError:
        raise HTTPException(503, "Policy catalogue unavailable") from None

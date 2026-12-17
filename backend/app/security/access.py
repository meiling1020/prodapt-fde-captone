"""Resolve the current principal and its effective permissions on each request."""

import hashlib
import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account, Ticket, LoginSession, Role
from ..services.audit import record_access_denial

COOKIE = "__Host-copilot"
SESSION_SECONDS = 3600
# Argon2id spends memory and CPU on each password guess. The library handles salting.
PASSWORDS = PasswordHasher()
# Unknown IDs follow the same expensive verification path as known accounts.
_DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))

INCIDENT_GRANTS = {"Bengaluru": "incidents_bengaluru", "NYC": "incidents_nyc"}

ADMIN_GRANTS = {
    *INCIDENT_GRANTS.values(),
    "support", "safety_team", "trust_and_safety_lead", "refund_approval",
    "compliance", "phone_unmask", "licence_unmask", "audit",
}


def permissions(account: Account) -> set[str]:
    """Return the actions this account can perform with its current role and grants."""
    if not account.active:
        return set()
    if account.role == Role.SUPPORT:
        return {"support"}
    if account.role == Role.DRIVER:
        return {"own_trips", "own_earnings"}
    if account.role == Role.RIDER:
        return {"report_issue"}
    if account.role != Role.ADMIN:
        return set()
    # An Admin starts with no powers. Only recognised grants count.
    allowed = ADMIN_GRANTS.intersection(account.grants)
    # Revealing a number requires both the matching duty and an unmask grant.
    if "safety_team" not in allowed:
        allowed.discard("phone_unmask")
    if "compliance" not in allowed:
        allowed.discard("licence_unmask")
    return allowed


def authenticate(db: Session, account_id: str, password: str) -> Account:
    """Check the password and return the account only if it can still sign in."""
    account = db.get(Account, account_id)
    try:
        # Argon2id reuses the saved salt and settings to check the supplied password.
        # Generating a fresh hash here would use a different salt and fail to match.
        PASSWORDS.verify(account.password_hash if account else _DUMMY_HASH, password)
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid credentials") from None
    if not account or not account.active or account.role not in set(Role):
        raise HTTPException(401, "Invalid credentials")
    return account


def digest(token: str) -> str:
    """Hash a random session token for database lookup. Passwords use Argon2id."""
    return hashlib.sha256(token.encode()).hexdigest()


def current_account(request: Request, db: Session = Depends(get_db)) -> Account:
    """Resolve the cookie on every request so a revoked session stops working immediately."""
    token = request.cookies.get(COOKIE, "")
    try:
        return session_account(db, digest(token))
    except HTTPException:
        # The sign-in page probes /auth/me without a cookie on normal visits.
        if token or request.url.path != "/auth/me":
            record_access_denial(db, "session", "invalid_session")
        raise


def session_account(db: Session, token_hash: str) -> Account:
    """HTTP and in-process tools both check expiry and revocation on every read."""
    login = db.get(LoginSession, token_hash)
    if not login or login.expires_at <= time.time():
        raise HTTPException(401, "Authentication required")
    # Read roles and grants from the database. The cookie carries no permissions.
    account = db.get(Account, login.account_id)
    if not account or not account.active or account.role not in set(Role):
        raise HTTPException(401, "Authentication required")
    return account


def assigned_case(db: Session, account: Account, ticket_id: str) -> Ticket:
    """Require both support access and assignment to this specific support case."""
    if "support" not in permissions(account):
        record_access_denial(db, "support_ticket", "permission_required", account.id)
        raise HTTPException(403, "Access denied")
    case = db.scalar(select(Ticket).where(
        Ticket.id == ticket_id, Ticket.access_label == "support", Ticket.assigned_to == account.id,
        Ticket.deleted_at.is_(None),
    ))
    # Use the same 404 for missing and hidden cases so their existence stays private.
    if case is None:
        record_access_denial(db, "support_ticket", "assignment_check_failed", account.id)
        raise HTTPException(404, "Record unavailable")
    return case

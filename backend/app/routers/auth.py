import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account, LoginSession
from ..security.access import (
    COOKIE, SESSION_SECONDS, assigned_case, authenticate, current_account,
    digest, permissions,
)

router = APIRouter()


class Credentials(BaseModel):
    """Accept only the account ID and password. Extra fields such as role are rejected."""
    model_config = ConfigDict(extra="forbid")
    account_id: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


def require_same_origin(request: Request):
    """Guard sign-in, sign-out and report submission against unwanted requests from other sites."""
    # Browsers cannot send this custom header cross-origin without CORS approval.
    origin = request.headers.get("origin")
    if request.headers.get("x-copilot-request") != "1" or (
        origin is not None and origin != str(request.base_url).rstrip("/")
    ):
        raise HTTPException(403, "Access denied")


@router.post("/auth/login", dependencies=[Depends(require_same_origin)])
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    """Verify the credentials and give this browser a new one-hour session."""
    account = authenticate(db, body.account_id, body.password.get_secret_value())
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    # Replace this browser’s previous session while keeping other active devices signed in.
    old = request.cookies.get(COOKIE, "")
    db.execute(delete(LoginSession).where(
        (LoginSession.expires_at <= now) | (LoginSession.token_hash == digest(old))
    ))
    db.add(LoginSession(token_hash=digest(token), account_id=account.id,
                        expires_at=now + SESSION_SECONDS))
    db.commit()
    # The browser gets the random token. SQLite stores only its hash.
    response.set_cookie(COOKIE, token, secure=True, httponly=True,
                        samesite="strict", max_age=SESSION_SECONDS)
    return {"account_id": account.id, "role": account.role}


@router.get("/auth/me")
def identity(account: Account = Depends(current_account)):
    """Tell the UI which permissions are currently available to the signed-in user."""
    return {"account_id": account.id, "role": account.role,
            "permissions": sorted(permissions(account))}


@router.post("/auth/logout", dependencies=[Depends(require_same_origin)])
def logout(request: Request, account: Account = Depends(current_account),
           db: Session = Depends(get_db)):
    """Invalidate the server session before clearing the browser cookie."""
    db.execute(delete(LoginSession).where(
        LoginSession.token_hash == digest(request.cookies[COOKIE]),
        LoginSession.account_id == account.id,
    ))
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return response


@router.get("/cases/{case_id}")
def case_summary(case_id: str, account: Account = Depends(current_account),
                 db: Session = Depends(get_db)):
    """Return only the case reference and category after the access check."""
    case = assigned_case(db, account, case_id)
    return {"case_id": case.id, "type": case.category}

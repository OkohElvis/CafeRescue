"""Minimal guest ownership and single-café staff access; no account framework."""
import hashlib
import os
import secrets
from time import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import case, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.config import CAFE_ID
from app.database import get_db
from app.models import BrowserSession, RateLimit

COOKIE = "lastcall_session"
SESSION_SECONDS = 30 * 24 * 60 * 60


def find_session(request: Request, db: Session) -> BrowserSession | None:
    token = request.cookies.get(COOKIE, "")
    if not token or len(token) > 100:
        return None
    return db.scalar(select(BrowserSession).where(
        BrowserSession.token_hash == hashlib.sha256(token.encode()).hexdigest(),
        BrowserSession.expires_at > time(),
    ))


def set_cookie(response: Response, session: BrowserSession) -> None:
    token = secrets.token_urlsafe(32)
    session.token_hash = hashlib.sha256(token.encode()).hexdigest()
    session.expires_at = time() + SESSION_SECONDS
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
                        samesite="lax", path="/api")


def require_student(request: Request, db: Annotated[Session, Depends(get_db)]) -> BrowserSession:
    session = find_session(request, db)
    if session is None:
        raise HTTPException(401, "Your browser session has expired. Refresh this page to continue.")
    return session


def require_staff(session: Annotated[BrowserSession, Depends(require_student)]) -> BrowserSession:
    if session.staff_cafe_id != CAFE_ID or session.staff_expires_at <= time():
        raise HTTPException(403, "Sign in with the café access code to continue.")
    return session


def rate_limit(db: Session, key: str, limit: int, seconds: int) -> None:
    """Atomic, persistent limits shared by workers; do not trust proxy headers."""
    now = time()
    query = insert(RateLimit).values(key=key, count=1, resets_at=now + seconds)
    query = query.on_conflict_do_update(index_elements=[RateLimit.key], set_={
        "count": case((RateLimit.resets_at <= now, 1), else_=RateLimit.count + 1),
        "resets_at": case((RateLimit.resets_at <= now, now + seconds), else_=RateLimit.resets_at),
    }).returning(RateLimit.count)
    count = db.scalar(query)
    db.commit()
    if count > limit:
        raise HTTPException(429, "Too many attempts. Please wait a few minutes and try again.", headers={"Retry-After": str(seconds)})

import os
import secrets
from time import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import CAFE_ID, cafe_name
from app.database import get_db
from app.models import BrowserSession
from app.payment_schemas import SessionResponse, StaffLoginRequest
from app.services.access import find_session, rate_limit, require_student, set_cookie

router = APIRouter(tags=["access"])


def session_response(session: BrowserSession) -> SessionResponse:
    return SessionResponse(staff=session.staff_cafe_id == CAFE_ID and session.staff_expires_at > time(), cafe_name=cafe_name())


@router.post("/session", response_model=SessionResponse)
def browser_session(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    session = find_session(request, db)
    if session is None:
        session = BrowserSession(staff_expires_at=0)
        set_cookie(response, session)
        db.add(session)
        db.commit()
    response.headers["Cache-Control"] = "no-store"
    return session_response(session)


@router.post("/staff/login", response_model=SessionResponse)
def staff_login(body: StaffLoginRequest, request: Request, response: Response,
                session: Annotated[BrowserSession, Depends(require_student)], db: Annotated[Session, Depends(get_db)]):
    rate_limit(db, f"login:{request.client.host if request.client else 'unknown'}", 10, 300)
    expected = os.getenv("CAFE_STAFF_ACCESS_CODE", "")
    if len(expected) < 12:
        raise HTTPException(503, "Set CAFE_STAFF_ACCESS_CODE to at least 12 characters on the backend to enable staff access.")
    if not secrets.compare_digest(body.access_code.encode(), expected.encode()):
        raise HTTPException(403, "Incorrect café access code.")
    session.staff_cafe_id = CAFE_ID
    session.staff_expires_at = time() + 8 * 60 * 60
    set_cookie(response, session)  # Rotate the bearer token when elevating access.
    db.commit()
    return session_response(session)


@router.post("/staff/logout", response_model=SessionResponse)
def staff_logout(response: Response, session: Annotated[BrowserSession, Depends(require_student)],
                 db: Annotated[Session, Depends(get_db)]):
    session.staff_cafe_id = None
    session.staff_expires_at = 0
    set_cookie(response, session)
    db.commit()
    return session_response(session)

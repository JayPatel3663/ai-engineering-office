from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth import (
    SESSION_COOKIE,
    Principal,
    authenticate,
    current_principal,
    login_limiter,
    start_session,
)
from app.config import get_settings
from app.db import get_session
from app.errors import ApiError, trace_id
from app.events import append_event
from app.models import UserSession
from app.schemas import LoginIn, LoginOut, MeOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),  # noqa: B008
) -> LoginOut:
    client = request.client.host if request.client else "unknown"
    if login_limiter.blocked(client):
        raise ApiError(429, "too_many_attempts", "too many failed logins; try again later")
    user = authenticate(session, body.email, body.password)
    if user is None:
        login_limiter.fail(client)
        append_event(
            session, actor=f"client:{client}", type="auth.login_failed", trace_id=trace_id(request)
        )
        session.commit()
        raise ApiError(401, "invalid_credentials", "wrong email or password")
    login_limiter.reset(client)
    cookie, csrf = start_session(session, user)
    append_event(session, actor=f"user:{user.id}", type="auth.login", trace_id=trace_id(request))
    session.commit()
    s = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        cookie,
        max_age=s.session_ttl_hours * 3600,
        httponly=True,
        samesite="strict",
        secure=s.cookie_secure,
        path="/",
    )
    return LoginOut(csrf_token=csrf, role=user.role.value)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    p: Principal = Depends(current_principal),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
) -> None:
    if p.session_id_hash is None:
        raise ApiError(403, "forbidden", "logout ends a user session; tokens are revoked instead")
    sess = session.get(UserSession, p.session_id_hash)
    if sess is not None:
        session.delete(sess)
    append_event(session, actor=p.actor, type="auth.logout", trace_id=trace_id(request))
    session.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(p: Principal = Depends(current_principal)) -> MeOut:  # noqa: B008
    return MeOut(actor=p.actor, role=p.role.value if p.role else None, scopes=sorted(p.scopes))

"""Authentication and authorization (P1-04, THREAT_MODEL T2/T6).

Two ways in:
- CEO/viewer browser session: HttpOnly SameSite=Strict cookie. Every unsafe method also needs
  the `X-CSRF-Token` header returned at login.
- Service token (`Authorization: Bearer ...`) for workers and runs. Scoped. Never reaches
  CEO-only routes, whatever its scopes. No CSRF check: browsers do not attach it on their own.
"""

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.enums import UserRole
from app.errors import ApiError
from app.models import ApiToken, User, UserSession, utcnow

SESSION_COOKIE = "office_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

_hasher = PasswordHasher()  # argon2id with library defaults (RFC 9106 low-memory profile)
_DUMMY_HASH = _hasher.hash("timing-equalizer-not-a-password")


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; everything we store is UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class LoginRateLimiter:
    """Failed logins per client in a sliding window.

    shortcut: in-process memory; correct for the single API process bound to 127.0.0.1.
    Multiple processes or remote access (Phase 5) need a shared store.
    """

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _window(self, key: str) -> deque[float]:
        s = get_settings()
        q = self._failures[key]
        while q and q[0] < time.monotonic() - s.login_window_seconds:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        return len(self._window(key)) >= get_settings().login_max_failures

    def fail(self, key: str) -> None:
        self._window(key).append(time.monotonic())

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._failures.clear()
        else:
            self._failures.pop(key, None)


login_limiter = LoginRateLimiter()


def authenticate(session: Session, email: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_password(_DUMMY_HASH, password)  # same cost whether or not the user exists
        return None
    return user if verify_password(user.password_hash, password) else None


def start_session(session: Session, user: User) -> tuple[str, str]:
    """Create a login session. Returns (cookie value, csrf token); only hashes are stored."""
    now = utcnow()
    session.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at < now)
    )
    cookie, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    session.add(
        UserSession(
            id_hash=sha256(cookie),
            user_id=user.id,
            csrf_hash=sha256(csrf),
            expires_at=now + timedelta(hours=get_settings().session_ttl_hours),
        )
    )
    return cookie, csrf


def issue_token(session: Session, subject: str, scopes: list[str], days: int) -> str:
    """Create a service token. The plaintext is returned once and never stored."""
    token = "oft_" + secrets.token_urlsafe(32)
    session.add(
        ApiToken(
            subject=subject,
            scopes=sorted(set(scopes)),
            token_hash=sha256(token),
            expires_at=utcnow() + timedelta(days=days),
        )
    )
    return token


@dataclass(frozen=True)
class Principal:
    actor: str  # "user:<id>" or "token:<subject>", recorded on events
    user_id: int | None = None
    role: UserRole | None = None
    scopes: frozenset[str] = frozenset()
    session_id_hash: str | None = None

    @property
    def is_ceo(self) -> bool:
        return self.role is UserRole.CEO

    @property
    def token_subject(self) -> str | None:
        return self.actor.removeprefix("token:") if self.actor.startswith("token:") else None


def _from_bearer(session: Session, token: str) -> Principal:
    row = session.scalar(select(ApiToken).where(ApiToken.token_hash == sha256(token)))
    if row is None or row.revoked or _aware(row.expires_at) <= utcnow():
        raise ApiError(401, "unauthenticated", "invalid or expired token")
    return Principal(actor=f"token:{row.subject}", scopes=frozenset(row.scopes))


def _from_cookie(session: Session, request: Request, cookie: str) -> Principal:
    sess = session.get(UserSession, sha256(cookie))
    if sess is None or _aware(sess.expires_at) <= utcnow():
        raise ApiError(401, "unauthenticated", "session missing or expired")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sha256(sent), sess.csrf_hash):
            raise ApiError(403, "csrf_failed", f"missing or wrong {CSRF_HEADER} header")
    user = session.get(User, sess.user_id)
    if user is None:
        raise ApiError(401, "unauthenticated", "user no longer exists")
    return Principal(
        actor=f"user:{user.id}", user_id=user.id, role=user.role, session_id_hash=sess.id_hash
    )


def current_principal(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> Principal:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return _from_bearer(session, auth[7:].strip())
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return _from_cookie(session, request, cookie)
    raise ApiError(401, "unauthenticated", "login or a service token is required")


def require_user(p: Principal = Depends(current_principal)) -> Principal:  # noqa: B008
    """Any logged-in human (CEO or viewer). Service tokens are refused."""
    if p.user_id is None:
        raise ApiError(403, "forbidden", "this route needs a user session")
    return p


def require_ceo(p: Principal = Depends(current_principal)) -> Principal:  # noqa: B008
    if not p.is_ceo:
        raise ApiError(403, "forbidden", "CEO only")
    return p


def require_ceo_or_scope(scope: str) -> Callable[..., Principal]:
    def dep(p: Principal = Depends(current_principal)) -> Principal:  # noqa: B008
        if not (p.is_ceo or scope in p.scopes):
            raise ApiError(403, "forbidden", f"needs CEO or scope {scope}")
        return p

    return dep

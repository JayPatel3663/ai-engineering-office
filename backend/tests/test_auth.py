"""P1-04: unauth -> 401, missing CSRF -> 403, tokens never reach CEO-only routes."""

from datetime import timedelta

from sqlalchemy import select

from app.auth import SESSION_COOKIE, hash_password, sha256
from app.enums import UserRole
from app.models import ApiToken, User, UserSession, utcnow
from tests.conftest import CEO_PASSWORD, Office

PROJECT = {"key": "OFF", "name": "Office"}


def test_unauthenticated_401(office: Office) -> None:
    for method, path in [
        ("GET", "/api/v1/projects"),
        ("POST", "/api/v1/projects"),
        ("GET", "/api/v1/tasks"),
        ("GET", "/api/v1/auth/me"),
    ]:
        r = office.client.request(method, path, json=PROJECT)
        assert r.status_code == 401, (method, path)
        assert r.headers["content-type"].startswith("application/problem+json")
        assert r.headers["X-Trace-Id"]


def test_login_sets_hardened_cookie_and_stores_only_hashes(office: Office) -> None:
    csrf = office.login()
    cookie = office.client.cookies[SESSION_COOKIE]
    raw = (
        office.client.post(
            "/api/v1/auth/login", json={"email": "ceo@example.test", "password": CEO_PASSWORD}
        )
        .headers["set-cookie"]
        .lower()
    )
    assert "httponly" in raw and "samesite=strict" in raw
    row = office.db.scalars(select(UserSession)).first()
    assert row is not None and cookie not in (row.id_hash, row.csrf_hash)
    assert office.db.get(UserSession, sha256(cookie)) is not None
    assert csrf != cookie


def test_wrong_password_401_then_rate_limited_429(office: Office) -> None:
    bad = {"email": "ceo@example.test", "password": "wrong"}
    codes = [office.client.post("/api/v1/auth/login", json=bad).status_code for _ in range(5)]
    assert codes == [401] * 5
    # Locked out even with the right password until the window passes.
    good = {"email": "ceo@example.test", "password": CEO_PASSWORD}
    assert office.client.post("/api/v1/auth/login", json=good).status_code == 429


def test_unknown_email_401(office: Office) -> None:
    r = office.client.post("/api/v1/auth/login", json={"email": "x@y.z", "password": "p"})
    assert r.status_code == 401


def test_mutation_requires_csrf(office: Office) -> None:
    csrf = office.login()
    del office.client.headers["X-CSRF-Token"]
    assert office.client.post("/api/v1/projects", json=PROJECT).status_code == 403
    r = office.client.post("/api/v1/projects", json=PROJECT, headers={"X-CSRF-Token": "nope"})
    assert r.status_code == 403 and r.json()["code"] == "csrf_failed"
    r = office.client.post("/api/v1/projects", json=PROJECT, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 201
    assert office.client.get("/api/v1/projects").status_code == 200  # GET needs no CSRF


def test_logout_ends_session(office: Office) -> None:
    office.login()
    assert office.client.post("/api/v1/auth/logout").status_code == 204
    office.client.cookies.clear()
    assert office.client.get("/api/v1/projects").status_code == 401
    assert office.db.scalars(select(UserSession)).first() is None


def test_expired_session_401(office: Office) -> None:
    office.login()
    sess = office.db.scalars(select(UserSession)).one()
    sess.expires_at = utcnow() - timedelta(seconds=1)
    office.db.commit()
    assert office.client.get("/api/v1/projects").status_code == 401


def test_token_cannot_reach_ceo_routes(office: Office) -> None:
    token = office.token("worker", ["tasks:transition", "approvals:decide"])
    h = {"Authorization": f"Bearer {token}"}
    assert office.client.post("/api/v1/projects", json=PROJECT, headers=h).status_code == 403
    assert office.client.get("/api/v1/projects", headers=h).status_code == 403
    me = office.client.get("/api/v1/auth/me", headers=h).json()
    assert me == {
        "actor": "token:worker",
        "role": None,
        "scopes": ["approvals:decide", "tasks:transition"],
    }
    assert office.db.scalar(select(ApiToken.token_hash)) == sha256(token)  # no plaintext stored


def test_expired_or_revoked_token_401(office: Office) -> None:
    token = office.token("worker", ["tasks:transition"])
    row = office.db.scalars(select(ApiToken)).one()
    h = {"Authorization": f"Bearer {token}"}
    assert office.client.get("/api/v1/auth/me", headers=h).status_code == 200
    row.revoked = True
    office.db.commit()
    assert office.client.get("/api/v1/auth/me", headers=h).status_code == 401
    row.revoked, row.expires_at = False, utcnow() - timedelta(seconds=1)
    office.db.commit()
    assert office.client.get("/api/v1/auth/me", headers=h).status_code == 401
    bad = {"Authorization": "Bearer oft_forged"}
    assert office.client.get("/api/v1/auth/me", headers=bad).status_code == 401


def test_viewer_reads_but_cannot_write(office: Office) -> None:
    office.db.add(
        User(
            email="v@example.test", password_hash=hash_password(CEO_PASSWORD), role=UserRole.VIEWER
        )
    )
    office.db.commit()
    office.login("v@example.test")
    assert office.client.get("/api/v1/projects").status_code == 200
    assert office.client.post("/api/v1/projects", json=PROJECT).status_code == 403

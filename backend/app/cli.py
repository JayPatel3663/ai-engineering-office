"""Operator commands. Secrets are read from a prompt or stdin, never from argv (shell history).

python -m app.cli create-user --email ceo@example.com [--role ceo]   # password from prompt
python -m app.cli create-token --subject worker --scope tasks:transition [--days 30]
python -m app.cli verify-audit                                       # exit 0 ok, 1 tampered
"""

import argparse
import getpass
import sys

from sqlalchemy.orm import Session

from app.auth import hash_password, issue_token
from app.db import get_engine
from app.enums import UserRole
from app.events import append_event, verify_chain
from app.models import User

MIN_PASSWORD = 12


def _read_password() -> str:
    if sys.stdin.isatty():
        pw = getpass.getpass("Password: ")
        if pw != getpass.getpass("Repeat: "):
            sys.exit("passwords differ")
        return pw
    return sys.stdin.readline().rstrip("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user")
    cu.add_argument("--email", required=True)
    cu.add_argument("--role", choices=[r.value for r in UserRole], default=UserRole.CEO.value)
    ct = sub.add_parser("create-token")
    ct.add_argument("--subject", required=True)
    ct.add_argument("--scope", action="append", default=[])
    ct.add_argument("--days", type=int, default=30)
    sub.add_parser("verify-audit")
    args = parser.parse_args(argv)

    with Session(get_engine()) as session:
        if args.cmd == "create-user":
            password = _read_password()
            if len(password) < MIN_PASSWORD:
                print(f"password must be at least {MIN_PASSWORD} characters", file=sys.stderr)
                return 2
            user = User(
                email=args.email.strip().lower(),
                password_hash=hash_password(password),
                role=UserRole(args.role),
            )
            session.add(user)
            session.flush()
            append_event(
                session,
                actor="cli",
                type="user.created",
                payload={"user_id": user.id, "role": args.role},
            )
            session.commit()
            print(f"created user {user.id} ({args.role})")
        elif args.cmd == "create-token":
            token = issue_token(session, args.subject, args.scope, args.days)
            append_event(
                session,
                actor="cli",
                type="token.created",
                payload={"subject": args.subject, "scopes": sorted(args.scope)},
            )
            session.commit()
            print(token)  # shown once; only its hash is stored
        else:
            result = verify_chain(session)
            if result.ok:
                print(f"audit chain OK: {result.checked} events")
                return 0
            print(
                f"audit chain BROKEN at event {result.bad_event_id}: {result.problem}",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

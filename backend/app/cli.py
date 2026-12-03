from __future__ import annotations

import argparse
import asyncio
import getpass
import sys

from app.core.db import dispose_engine, get_session_factory
from app.core.errors import ApiError
from app.platform.api import AuthService


async def _create_user_cmd(
    email: str,
    display_name: str,
    password: str,
    role: str,
    verified: bool,
    must_change_password: bool,
) -> int:
    factory = get_session_factory()
    try:
        async with factory() as session:
            user = await AuthService.create_user(
                session,
                email=email,
                password=password,
                display_name=display_name,
                role=role,
                email_verified=verified,
                must_change_password=must_change_password,
            )
            print(
                f"Created {user.role} account '{user.email}' "
                f"(user_id={user.user_id}, verified={user.email_verified_at is not None})."
            )
            return 0
    except ApiError as exc:
        print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1
    finally:
        await dispose_engine()


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="agentshield-cli", description="AgentShield operator CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    create_user = sub.add_parser("create-user", help="Provision a workspace account")
    create_user.add_argument("--email", required=True, help="Unique sign-in email address")
    create_user.add_argument(
        "--display-name", required=True, help="Full display name for audit records"
    )
    create_user.add_argument(
        "--role",
        choices=("user", "admin"),
        default="user",
        help="Account role ('user' or 'admin')",
    )
    create_user.add_argument(
        "--verified",
        action="store_true",
        default=True,
        help="Mark email as verified immediately (default: true)",
    )
    create_user.add_argument(
        "--must-change-password",
        action="store_true",
        default=False,
        help="Force password change upon next sign-in",
    )
    create_user.add_argument(
        "--password",
        default=None,
        help="Account password (omit to prompt interactively without echoing)",
    )

    args = parser.parse_args()
    if args.command == "create-user":
        pw = args.password or getpass.getpass("Password: ")
        if len(pw) < 8:
            print("Error: Password must be at least 8 characters.", file=sys.stderr)
            return 1
        return asyncio.run(
            _create_user_cmd(
                email=args.email,
                display_name=args.display_name,
                password=pw,
                role=args.role,
                verified=args.verified,
                must_change_password=args.must_change_password,
            )
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Command-line tasks: `uv run python -m app.cli <command>` (CLAUDE.md §5).

Commands:
    export-openapi [--output PATH]                write the OpenAPI schema as JSON
    create-admin --username NAME --full-name NAME create the first admin user
    seed-reference                                add grades, shifts and fee types (idempotent)

Later tasks add seed-demo and backup.
"""

import argparse
import getpass
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import Settings, get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.errors import Conflict, ValidationFailed
from app.core.permissions import Role
from app.core.security import PASSWORD_MIN_LENGTH, PASSWORD_SAME_AS_USERNAME, PASSWORD_TOO_SHORT
from app.main import create_app
from app.modules.classes.service import seed_reference
from app.modules.fees.service import seed_fee_types
from app.modules.users.service import create_user

ADMIN_PASSWORD_ENV = "ADMIN_PASSWORD"

# Readable text for the validation codes create_user reports.
_PROBLEM_TEXT = {
    ("password", PASSWORD_TOO_SHORT): f"the password must have at least {PASSWORD_MIN_LENGTH} "
    "characters",
    ("password", PASSWORD_SAME_AS_USERNAME): "the password must not be the username",
    ("username", "required"): "the username must not be empty",
    ("full_name", "required"): "the full name must not be empty",
}


def _fail(message: str) -> int:
    sys.stderr.write(f"error: {message}\n")
    return 1


# --- export-openapi -----------------------------------------------------------------------


def openapi_schema() -> dict[str, Any]:
    """The schema of the API as built by `create_app()`.

    Built from development settings so the result does not depend on the local environment
    (`ENV=production` disables the docs routes but not the schema itself).
    """
    app = create_app(Settings(_env_file=None, ENV="development"))
    return app.openapi()


def render_openapi() -> str:
    """Stable JSON text: sorted keys and a trailing newline, so regenerating gives no diff."""
    return json.dumps(openapi_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _export_openapi(args: argparse.Namespace) -> int:
    text = render_openapi()
    if args.output is None:
        sys.stdout.write(text)
    else:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        sys.stderr.write(f"OpenAPI schema written to {path}\n")
    return 0


# --- create-admin -------------------------------------------------------------------------


def _read_password() -> str | None:
    """From ADMIN_PASSWORD, else prompted twice without echo. None if the two differ."""
    from_env = os.environ.get(ADMIN_PASSWORD_ENV)
    if from_env:
        return from_env
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Repeat password: ")
    return first if first == second else None


def _create_admin(args: argparse.Namespace) -> int:
    password = _read_password()
    if password is None:
        return _fail("the passwords do not match; nothing was changed")

    engine = create_db_engine(get_settings().DATABASE_URL)
    try:
        with create_session_factory(engine)() as db, db.begin():
            user = create_user(
                db,
                username=args.username,
                full_name=args.full_name,
                password=password,
                roles=[Role.ADMIN],
                must_change_password=False,
            )
            username = user.username
    except Conflict:
        return _fail(
            f"a user named {args.username.strip().lower()!r} already exists; nothing was changed"
        )
    except ValidationFailed as exc:
        fields = exc.details.get("fields", [])
        reasons = [
            _PROBLEM_TEXT.get((f["field"], f["code"]), f"{f['field']}: {f['code']}") for f in fields
        ]
        return _fail("; ".join(reasons) + "; nothing was changed")
    except (OperationalError, ProgrammingError):
        return _fail("the database is not set up; run `uv run alembic upgrade head` first")
    finally:
        engine.dispose()

    sys.stdout.write(f"Admin user {username!r} created.\n")
    return 0


# --- seed-reference -----------------------------------------------------------------------


def _seed_reference(args: argparse.Namespace) -> int:
    engine = create_db_engine(get_settings().DATABASE_URL)
    try:
        with create_session_factory(engine)() as db, db.begin():
            grades, shifts = seed_reference(db)
            fee_types = seed_fee_types(db)
    except (OperationalError, ProgrammingError):
        return _fail("the database is not set up; run `uv run alembic upgrade head` first")
    finally:
        engine.dispose()

    sys.stdout.write(f"Reference data: {grades} grade levels and {shifts} shifts added.\n")
    sys.stdout.write(f"Reference data: {fee_types} fee types added.\n")
    return 0


# --- entry point --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    export = commands.add_parser("export-openapi", help="write the OpenAPI schema as JSON")
    export.add_argument("--output", "-o", help="file to write (default: standard output)")
    export.set_defaults(handler=_export_openapi)

    admin = commands.add_parser(
        "create-admin",
        help="create an active admin user",
        description=f"Create an active admin user. The password is read from {ADMIN_PASSWORD_ENV} "
        "or prompted for. Refuses a username that already exists.",
    )
    admin.add_argument("--username", required=True)
    admin.add_argument("--full-name", required=True)
    admin.set_defaults(handler=_create_admin)

    seed = commands.add_parser(
        "seed-reference",
        help="add grades 1-12, a morning and an afternoon shift, and the usual fee types",
        description="Add grades 1-12 and a morning and an afternoon shift, named in the "
        "school's default language. Safe to run again: existing grades and shifts are kept.",
    )
    seed.set_defaults(handler=_seed_reference)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: int = args.handler(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())

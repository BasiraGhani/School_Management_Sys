import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import text

from app import cli
from app.core.config import get_settings
from app.core.db import create_db_engine
from app.core.security import verify_password
from tests.conftest import make_alembic_config, sqlite_url

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_export_openapi_writes_schema_file(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "openapi.json"

    assert cli.main(["export-openapi", "--output", str(output)]) == 0

    schema = json.loads(output.read_text(encoding="utf-8"))
    assert schema["openapi"].startswith("3.")
    assert "/api/v1/health" in schema["paths"]
    assert "HealthRead" in schema["components"]["schemas"]


def test_export_openapi_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["export-openapi"]) == 0

    assert json.loads(capsys.readouterr().out)["info"]["title"] == "Sayeq School Management API"


def test_export_is_stable_between_runs() -> None:
    assert cli.render_openapi() == cli.render_openapi()
    assert cli.render_openapi().endswith("}\n")


def test_export_does_not_depend_on_production_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Production settings without a secret would refuse to start the app.
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)

    assert "/api/v1/health" in cli.openapi_schema()["paths"]


def test_unknown_command_exits_with_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["no-such-command"])

    assert excinfo.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_runs_as_module(tmp_path: Path) -> None:
    output = tmp_path / "schema.json"

    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "export-openapi", "-o", str(output)],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert output.exists()


def test_runs_as_module_in_unconfigured_production_environment(tmp_path: Path) -> None:
    """Importing the CLI must not build the app from the environment."""
    env = {"PATH": os.environ.get("PATH", ""), "ENV": "production"}

    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "export-openapi", "-o", str(tmp_path / "s.json")],
        cwd=tmp_path,  # no backend/.env here
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_uvicorn_entry_point_still_resolves() -> None:
    import app.main

    assert app.main.app is app.main.app  # built once, then reused
    assert "/api/v1/health" in app.main.app.openapi()["paths"]


# --- create-admin ---------------------------------------------------------------------------


@pytest.fixture
def cli_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """A migrated SQLite database that get_settings() points the CLI at."""
    url = sqlite_url(tmp_path / "cli.db")
    command.upgrade(make_alembic_config(url), "head")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    get_settings.cache_clear()
    yield url
    get_settings.cache_clear()


def _users(url: str) -> list[tuple[str, str, bool, bool, str]]:
    engine = create_db_engine(url)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT u.username, u.full_name, u.is_active, u.must_change_password, r.role "
                    "FROM users u JOIN user_roles r ON r.user_id = u.id ORDER BY u.id"
                )
            ).all()
            return [(r[0], r[1], bool(r[2]), bool(r[3]), r[4]) for r in rows]
    finally:
        engine.dispose()


def _hash_of(url: str, username: str) -> str:
    engine = create_db_engine(url)
    try:
        with engine.connect() as conn:
            stmt = text("SELECT password_hash FROM users WHERE username = :u")
            return str(conn.execute(stmt, {"u": username}).scalar_one())
    finally:
        engine.dispose()


ADMIN_ARGS = ["create-admin", "--username", "Principal", "--full-name", "Mohammad Rahimi"]


def test_create_admin_from_environment_password(
    cli_database: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "a-strong-admin-pass")

    assert cli.main(ADMIN_ARGS) == 0

    out = capsys.readouterr()
    assert "Admin user 'principal' created." in out.out
    assert "a-strong-admin-pass" not in out.out + out.err
    assert _users(cli_database) == [("principal", "Mohammad Rahimi", True, False, "admin")]
    assert verify_password("a-strong-admin-pass", _hash_of(cli_database, "principal"))


def test_create_admin_prompts_for_the_password_twice(
    cli_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter(["prompted-pass-123", "prompted-pass-123"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))

    assert cli.main(ADMIN_ARGS) == 0

    assert verify_password("prompted-pass-123", _hash_of(cli_database, "principal"))


def test_create_admin_refuses_mismatched_prompts(
    cli_database: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = iter(["prompted-pass-123", "prompted-pass-124"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))

    assert cli.main(ADMIN_ARGS) == 1

    assert "do not match" in capsys.readouterr().err
    assert _users(cli_database) == []


def test_create_admin_twice_exits_with_a_message_and_changes_nothing(
    cli_database: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "a-strong-admin-pass")
    assert cli.main(ADMIN_ARGS) == 0
    before = (_users(cli_database), _hash_of(cli_database, "principal"))
    capsys.readouterr()

    monkeypatch.setenv("ADMIN_PASSWORD", "a-different-password")
    assert cli.main(["create-admin", "--username", "PRINCIPAL", "--full-name", "Someone Else"]) == 1

    err = capsys.readouterr().err
    assert "already exists" in err and "nothing was changed" in err
    assert (_users(cli_database), _hash_of(cli_database, "principal")) == before


def test_create_admin_enforces_the_password_policy(
    cli_database: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "short")

    assert cli.main(ADMIN_ARGS) == 1

    assert "at least 8 characters" in capsys.readouterr().err
    assert _users(cli_database) == []


def test_create_admin_explains_an_unmigrated_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", sqlite_url(tmp_path / "empty.db"))
    monkeypatch.setenv("ADMIN_PASSWORD", "a-strong-admin-pass")
    get_settings.cache_clear()
    try:
        assert cli.main(ADMIN_ARGS) == 1
    finally:
        get_settings.cache_clear()

    assert "alembic upgrade head" in capsys.readouterr().err


def test_create_admin_is_audited_as_a_system_action(
    cli_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "a-strong-admin-pass")
    assert cli.main(ADMIN_ARGS) == 0

    engine = create_db_engine(cli_database)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("SELECT user_id, action, entity_type, summary, changes FROM audit_logs")
            ).all()
    finally:
        engine.dispose()

    assert len(rows) == 1
    user_id, action, entity_type, summary, changes = rows[0]
    assert (user_id, action, entity_type) == (None, "create", "user")
    assert summary == "Created user 'principal' (admin)"
    assert "a-strong-admin-pass" not in str(changes)


# --- seed-reference -------------------------------------------------------------------------


def _count(url: str, table: str) -> int:
    engine = create_db_engine(url)
    try:
        with engine.connect() as conn:
            return int(conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())
    finally:
        engine.dispose()


def test_seed_reference_twice_leaves_twelve_grades_and_two_shifts(
    cli_database: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["seed-reference"]) == 0
    assert "12 grade levels and 2 shifts added" in capsys.readouterr().out

    assert cli.main(["seed-reference"]) == 0
    assert "0 grade levels and 0 shifts added" in capsys.readouterr().out
    assert (_count(cli_database, "grade_levels"), _count(cli_database, "shifts")) == (12, 2)


def test_seed_reference_adds_the_usual_fee_types_once(
    cli_database: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["seed-reference"]) == 0
    assert "5 fee types added" in capsys.readouterr().out

    assert cli.main(["seed-reference"]) == 0
    assert "0 fee types added" in capsys.readouterr().out
    assert _count(cli_database, "fee_types") == 5


def test_seed_reference_on_an_unmigrated_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", sqlite_url(tmp_path / "empty.db"))
    get_settings.cache_clear()
    try:
        assert cli.main(["seed-reference"]) == 1
    finally:
        get_settings.cache_clear()

    assert "alembic upgrade head" in capsys.readouterr().err


def test_unlock_user_lifts_a_lockout(cli_database: str, capsys: pytest.CaptureFixture[str]) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.modules.users.models import User
    from tests.factories import make_user

    engine = create_db_engine(cli_database)
    with Session(engine) as db, db.begin():
        user = make_user(db, username="locked")
        user.failed_login_count = 5
        user.locked_until = datetime(2099, 1, 1, tzinfo=UTC)

    assert cli.main(["unlock-user", "--username", "locked"]) == 0
    assert cli.main(["unlock-user", "--username", "nobody"]) == 1

    with Session(engine) as db:
        row = db.scalars(select(User).where(User.username == "locked")).one()
        assert (row.failed_login_count, row.locked_until) == (0, None)
    engine.dispose()
    assert "can sign in again" in capsys.readouterr().out

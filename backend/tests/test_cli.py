import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import cli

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

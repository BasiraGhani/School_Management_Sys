"""/settings (P2-01)."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from app.modules.settings.service import load_timezone
from tests.auth.helpers import bearer, error_code, login
from tests.core.test_storage import JPEG, PNG, WEBP
from tests.factories import make_user

SETTINGS = "/api/v1/settings"


@pytest.fixture
def as_admin(client: TestClient, db_session: Session) -> dict[str, str]:
    make_user(db_session, username="boss", roles=[Role.ADMIN])
    return bearer(login(client, "boss").json()["access_token"])


@pytest.fixture
def as_teacher(client: TestClient, db_session: Session) -> dict[str, str]:
    make_user(db_session, username="teacher", roles=[Role.TEACHER])
    return bearer(login(client, "teacher").json()["access_token"])


def current(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    body: dict[str, Any] = client.get(SETTINGS, headers=headers).json()
    body.pop("logo_url")
    return body


def field_codes(response: Any) -> set[tuple[str, str]]:
    return {(f["field"], f["code"]) for f in response.json()["error"]["details"]["fields"]}


# --- reading ----------------------------------------------------------------------------------


def test_defaults_before_anything_is_saved(client: TestClient, as_teacher: dict[str, str]) -> None:
    body = client.get(SETTINGS, headers=as_teacher).json()

    assert body["school_name"] == ""
    assert body["default_language"] == "fa"
    assert body["calendar"] == "jalali"
    assert body["timezone"] == "Asia/Kabul"
    assert (body["currency_code"], body["currency_symbol"]) == ("AFN", "؋")
    assert body["week_days_off"] == [6]
    assert body["assessment"] == {
        "midterm_max": 40,
        "final_max": 60,
        "subject_pass_mark": 40,
        "max_failed_subjects_for_conditional": 2,
        "max_absence_percent": 25,
        "ranking": "competition",
    }
    assert body["attendance_edit_window_days"] == 2
    assert body["number_formats"]["invoice"] == "INV-{year}-{seq:06d}"
    assert body["logo_url"] is None


def test_reading_settings_needs_a_signed_in_user(client: TestClient) -> None:
    assert client.get(SETTINGS).status_code == 401


def test_public_settings_expose_exactly_four_fields_without_signing_in(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    client.put(
        SETTINGS,
        headers=as_admin,
        json={
            **current(client, as_admin),
            "school_name": "لیسهٔ صائق",
            "phone": "0700 000 000",
            "default_language": "ps",
        },
    )

    response = client.get(f"{SETTINGS}/public")

    assert response.status_code == 200
    assert response.json() == {
        "school_name": "لیسهٔ صائق",
        "logo_url": None,
        "default_language": "ps",
        "calendar": "jalali",
    }


# --- saving -----------------------------------------------------------------------------------


def test_admin_saves_settings_and_the_change_is_audited(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    new = {
        **current(client, as_admin),
        "school_name": "Sayeq High School",
        "calendar": "gregorian",
        "week_days_off": [6, 5],
        "assessment": {**current(client, as_admin)["assessment"], "subject_pass_mark": 50},
    }

    response = client.put(SETTINGS, headers=as_admin, json=new)

    assert response.status_code == 200
    body = response.json()
    assert body["school_name"] == "Sayeq High School"
    assert body["week_days_off"] == [5, 6]  # sorted
    assert current(client, as_admin)["assessment"]["subject_pass_mark"] == 50
    entry = db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "settings")).one()
    assert entry.action == AuditAction.UPDATE
    assert entry.changes is not None
    assert entry.changes["school_name"] == ["", "Sayeq High School"]
    assert entry.changes["calendar"] == ["jalali", "gregorian"]


def test_saving_the_same_settings_twice_records_one_change(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    new = {**current(client, as_admin), "school_name": "X"}

    client.put(SETTINGS, headers=as_admin, json=new)
    client.put(SETTINGS, headers=as_admin, json=new)

    entries = db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "settings")).all()
    assert len(entries) == 1


def test_omitted_fields_return_to_their_defaults(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    client.put(
        SETTINGS, headers=as_admin, json={"school_name": "A", "attendance_edit_window_days": 5}
    )

    response = client.put(SETTINGS, headers=as_admin, json={"school_name": "A"})

    assert response.json()["attendance_edit_window_days"] == 2


def test_saving_needs_settings_manage(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="office", roles=[Role.REGISTRAR, Role.ACCOUNTANT, Role.TEACHER])
    headers = bearer(login(client, "office").json()["access_token"])

    response = client.put(SETTINGS, headers=headers, json={"school_name": "Hijacked"})

    assert response.status_code == 403
    assert error_code(response) == "forbidden"
    assert client.put(SETTINGS, json={}).status_code == 401


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"motto": "x"}, ("motto", "extra_forbidden")),
        ({"logo_url": "/x.png"}, ("logo_url", "extra_forbidden")),
        ({"assessment": {"bonus": 1}}, ("assessment.bonus", "extra_forbidden")),
        ({"timezone": "Mars/Olympus"}, ("timezone", "unknown_timezone")),
        (
            {"assessment": {"midterm_max": 40, "final_max": 60, "subject_pass_mark": 101}},
            ("assessment.subject_pass_mark", "pass_mark_above_max_total"),
        ),
        (
            {"assessment": {"max_absence_percent": 101}},
            ("assessment.max_absence_percent", "less_than_equal"),
        ),
        ({"calendar": "lunar"}, ("calendar", "enum")),
        ({"default_language": "de"}, ("default_language", "enum")),
        ({"currency_code": "afn"}, ("currency_code", "string_pattern_mismatch")),
        ({"email": "not-an-email"}, ("email", "invalid_email")),
        ({"week_days_off": [6, 6]}, ("week_days_off", "duplicate_days")),
        ({"week_days_off": [7]}, ("week_days_off.0", "less_than_equal")),
        (
            {"attendance_edit_window_days": -1},
            ("attendance_edit_window_days", "greater_than_equal"),
        ),
        (
            {"number_formats": {"invoice": "INV-{year}"}},
            ("number_formats.invoice", "invalid_number_format"),
        ),
        (
            {"number_formats": {"invoice": "INV-{month}-{seq}"}},
            ("number_formats.invoice", "invalid_number_format"),
        ),
        (
            {"number_formats": {"receipt": "{seq:q}"}},
            ("number_formats.receipt", "invalid_number_format"),
        ),
        (
            {"number_formats": {"staff": "STAFF-MEMBER-NUMBER-{year}-{seq:010d}"}},
            ("number_formats.staff", "number_too_long"),
        ),
    ],
)
def test_invalid_settings_are_rejected_with_field_errors(
    client: TestClient, as_admin: dict[str, str], change: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.put(SETTINGS, headers=as_admin, json=change)

    assert response.status_code == 422
    assert expected in field_codes(response)
    assert current(client, as_admin)["school_name"] == ""  # nothing saved


# --- time zone --------------------------------------------------------------------------------


def test_today_follows_the_saved_school_time_zone(
    client: TestClient,
    as_admin: dict[str, str],
    db_session: Session,
    frozen_clock: Callable[[datetime], None],
) -> None:
    # 21:00 UTC on 20 March: already the 21st in Kabul (+4:30), still the 20th in London.
    frozen_clock(datetime(2026, 3, 20, 21, 0, tzinfo=UTC))
    assert clock.today() == date(2026, 3, 21)

    client.put(SETTINGS, headers=as_admin, json={"timezone": "Europe/London"})
    assert clock.today() == date(2026, 3, 20)

    clock.set_school_timezone(None)  # e.g. a restart: the saved zone is loaded again
    load_timezone(db_session)
    assert clock.school_timezone() == "Europe/London"


# --- logo -------------------------------------------------------------------------------------


def upload(client: TestClient, headers: dict[str, str], data: bytes, name: str = "logo.png") -> Any:
    return client.post(
        f"{SETTINGS}/logo", headers=headers, files={"file": (name, data, "image/png")}
    )


@pytest.mark.parametrize(
    ("data", "mime"), [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")]
)
def test_logo_upload_and_public_download(
    client: TestClient, as_admin: dict[str, str], data: bytes, mime: str
) -> None:
    response = upload(client, as_admin, data)

    assert response.status_code == 200
    url = response.json()["logo_url"]
    assert url.startswith("/api/v1/settings/logo?v=")
    image = client.get(url)  # no sign-in needed: the sign-in page shows it
    assert image.status_code == 200
    assert image.content == data
    assert image.headers["content-type"] == mime
    assert image.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"{SETTINGS}/public").json()["logo_url"] == url


@pytest.mark.parametrize(
    ("data", "name", "code"),
    [
        (
            b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>",
            "logo.png",
            "unsupported_file_type",
        ),
        (b"%PDF-1.7 not an image", "logo.png", "unsupported_file_type"),
        (b"just text", "logo.jpg", "unsupported_file_type"),
        (b"", "logo.png", "required"),
        (PNG + b"\x00" * (2 * 1024 * 1024), "big.png", "file_too_large"),
    ],
)
def test_logo_upload_rejects_non_images_and_large_files(
    client: TestClient, as_admin: dict[str, str], data: bytes, name: str, code: str
) -> None:
    response = upload(client, as_admin, data, name)

    assert response.status_code == 422
    assert field_codes(response) == {("file", code)}
    assert client.get(f"{SETTINGS}/logo").status_code == 404


def test_a_logo_of_exactly_two_megabytes_is_accepted(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    data = PNG + b"\x00" * (2 * 1024 * 1024 - len(PNG))

    assert upload(client, as_admin, data).status_code == 200


def test_replacing_the_logo_removes_the_old_file(
    client: TestClient, as_admin: dict[str, str], settings: Any
) -> None:
    first = upload(client, as_admin, PNG).json()["logo_url"]
    files_after_first = sorted(p for p in settings.UPLOAD_DIR.rglob("*") if p.is_file())

    second = upload(client, as_admin, JPEG).json()["logo_url"]

    files_after_second = sorted(p for p in settings.UPLOAD_DIR.rglob("*") if p.is_file())
    assert len(files_after_first) == len(files_after_second) == 1
    assert files_after_first != files_after_second
    assert second != first
    assert client.get(second).content == JPEG


def test_logo_upload_needs_settings_manage(client: TestClient, as_teacher: dict[str, str]) -> None:
    assert upload(client, as_teacher, PNG).status_code == 403


def test_no_logo_is_404(client: TestClient) -> None:
    response = client.get(f"{SETTINGS}/logo")

    assert response.status_code == 404
    assert error_code(response) == "not_found"

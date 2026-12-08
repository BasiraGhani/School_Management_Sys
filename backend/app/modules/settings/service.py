"""School settings: read with defaults, replace, logo (FR-SET-1…4). Services never commit."""

import string
from collections.abc import Callable
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.calendar import period_of
from app.core.config import API_PREFIX
from app.core.errors import NotFound, ValidationFailed
from app.core.files import IMAGE_MAX_BYTES, IMAGE_TYPES, SUFFIXES, detect_type
from app.core.sequences import next_sequence
from app.core.storage import Storage
from app.modules.settings.models import Setting
from app.modules.settings.schemas import PublicSettings, SchoolSettings, SettingsRead
from app.modules.users.models import User

LOGO_KEY = "_logo"  # reserved row, not part of SchoolSettings
_FIELDS = frozenset(SchoolSettings.model_fields)


def _rows(db: Session) -> dict[str, Setting]:
    return {row.key: row for row in db.scalars(select(Setting))}


def get_school_settings(db: Session) -> SchoolSettings:
    """Stored values over the defaults. Rows for removed fields are ignored."""
    stored = {key: row.value for key, row in _rows(db).items() if key in _FIELDS}
    return SchoolSettings.model_validate(stored)


def _logo(db: Session) -> dict[str, Any] | None:
    row = db.scalars(select(Setting).where(Setting.key == LOGO_KEY)).one_or_none()
    return row.value if row is not None else None


def logo_url(db: Session) -> str | None:
    logo = _logo(db)
    return f"{API_PREFIX}/settings/logo?v={logo['version']}" if logo else None


def settings_read(db: Session) -> SettingsRead:
    return SettingsRead(**get_school_settings(db).model_dump(), logo_url=logo_url(db))


def public_settings(db: Session) -> PublicSettings:
    school = get_school_settings(db)
    return PublicSettings(
        school_name=school.school_name,
        logo_url=logo_url(db),
        default_language=school.default_language,
        calendar=school.calendar,
    )


def update_school_settings(db: Session, *, actor: User, new: SchoolSettings) -> SettingsRead:
    """Replace all settings (PUT). Records the changed fields; applies the time zone."""
    before = get_school_settings(db).model_dump(mode="json")
    after = new.model_dump(mode="json")
    rows = _rows(db)
    for key, value in after.items():
        if key in rows:
            rows[key].value = value
        else:
            db.add(Setting(key=key, value=value))
    db.flush()

    changed = audit.diff(before, after)
    if changed:
        audit.record(
            db, actor, AuditAction.UPDATE, "settings", None, "Updated school settings", changed
        )
    clock.set_school_timezone(new.timezone)
    return settings_read(db)


def save_logo(db: Session, storage: Storage, *, actor: User, data: bytes) -> str:
    """Store a new logo (JPEG, PNG or WebP up to 2 MB, checked by content). Returns its URL."""
    if not data:
        raise ValidationFailed([{"field": "file", "code": "required"}])
    if len(data) > IMAGE_MAX_BYTES:
        raise ValidationFailed([{"field": "file", "code": "file_too_large"}])
    mime = detect_type(data)
    if mime not in IMAGE_TYPES:
        raise ValidationFailed([{"field": "file", "code": "unsupported_file_type"}])

    previous = _logo(db)
    path = storage.save(data, suffix=SUFFIXES[mime])
    value = {
        "path": path,
        "mime": mime,
        "size": len(data),
        "version": int(clock.now_utc().timestamp() * 1000),
    }
    row = db.scalars(select(Setting).where(Setting.key == LOGO_KEY)).one_or_none()
    if row is None:
        db.add(Setting(key=LOGO_KEY, value=value))
    else:
        row.value = value
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "settings",
        None,
        "Changed the school logo",
        {"logo": [previous["mime"] if previous else None, mime]},
    )
    if previous:
        storage.delete(previous["path"])
    url = logo_url(db)
    assert url is not None
    return url


def read_logo(db: Session, storage: Storage) -> tuple[bytes, str]:
    logo = _logo(db)
    if logo is None:
        raise NotFound("No logo has been uploaded.")
    try:
        return storage.open(logo["path"]), str(logo["mime"])
    except FileNotFoundError:
        raise NotFound("The logo file is missing.") from None


def load_timezone(db: Session) -> None:
    """At start-up: use the saved school time zone, if there is one (D-032)."""
    row = db.scalars(select(Setting).where(Setting.key == "timezone")).one_or_none()
    if row is not None:
        clock.set_school_timezone(SchoolSettings(timezone=row.value).timezone)


NumberKind = Literal["admission", "staff", "invoice", "receipt", "certificate"]


def next_number(
    db: Session,
    kind: NumberKind,
    *,
    taken: Callable[[str], bool] = lambda _: False,
    year: int | None = None,
    template: str | None = None,
) -> str:
    """The next running number of `kind` in the school's format (FR-SET-4, CLAUDE.md rule 7).

    `{year}` is the current year in the school's calendar, or `year` when given (an invoice's
    period year, ARCHITECTURE.md §11). A format with `{year}` counts from
    1 again each year (the sequence key includes the year); one without counts on for ever.
    Numbers for which `taken(number)` is true (entered by hand earlier) are skipped.
    `template` overrides the school's format (certificates keep theirs with their templates).
    """
    settings = get_school_settings(db)
    if template is None:
        template = str(getattr(settings.number_formats, kind))
    uses_year = "year" in {name for _, name, _, _ in string.Formatter().parse(template)}
    if year is None:
        year, _ = period_of(clock.today(), settings.calendar)
    key = f"{kind}:{year}" if uses_year else kind
    while True:
        number: str = template.format(seq=next_sequence(db, key), year=year)
        if not taken(number):
            return number

"""/students/import, /students/import/template and /students/export (FR-STU-6).

Registered before the students router, so `/students/export` is not taken for a student id.
Import needs `students:write` (and `enrollment:manage` for rows with a class); the template
and the export need `students:read`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile

from app.core.db import DbSession
from app.core.languages import Language
from app.core.permissions import Permission, require
from app.core.spreadsheet import XLSX, xlsx_response
from app.modules.student_io import service
from app.modules.student_io.schemas import DateFormat, ImportReport, ListColumn, StudentList
from app.modules.students.models import StudentGender, StudentStatus
from app.modules.users.models import User

router = APIRouter(prefix="/students", tags=["student import and export"])

Reader = Annotated[User, Depends(require(Permission.STUDENTS_READ))]
Writer = Annotated[User, Depends(require(Permission.STUDENTS_WRITE))]


@router.get("/import/template", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def import_template(_: Reader) -> Response:
    """The columns an import file uses, with an example row and instructions."""
    return xlsx_response(service.template(), "student-import-template.xlsx")


@router.post("/import", response_model=ImportReport)
def import_students(
    actor: Writer,
    db: DbSession,
    file: Annotated[UploadFile, File(description="XLSX, or CSV in UTF-8; at most 5 MB")],
    dry_run: bool = True,
    date_format: DateFormat = DateFormat.ISO,
    academic_year_id: Annotated[
        int | None,
        Query(ge=1, description="Year for the grade and section columns; default current"),
    ] = None,
) -> ImportReport:
    """A dry run (default) reports per-row errors and warnings and stores nothing. Without it,
    a clean file is stored in one transaction; a file with errors returns 422
    `validation_error` (field `file`, code `import_rejected`) with the report in
    `details.report`, and nothing is stored."""
    data = file.file.read(service.MAX_BYTES + 1)
    return service.import_students(
        db,
        actor=actor,
        data=data,
        filename=file.filename,
        fmt=date_format,
        year_id=academic_year_id,
        dry_run=dry_run,
    )


Columns = Annotated[
    list[str] | None,
    Query(description="Columns to include, in order (default: all)."),
]


@router.get("/export", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def export_students(
    _: Reader,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: StudentStatus | None = None,
    gender: StudentGender | None = None,
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
    grade_level_id: Annotated[int | None, Query(ge=1)] = None,
    section_id: Annotated[int | None, Query(ge=1)] = None,
    sort: Annotated[str | None, Query(max_length=50)] = None,
    lang: Language | None = None,
    columns: Columns = None,
) -> Response:
    """The students matching the list's filters, as XLSX (right to left in Dari and Pashto);
    `columns` picks and orders the columns (422 `invalid_choice` for an unknown one)."""
    data = service.export_students(
        db,
        language=lang,
        columns=columns,
        q=q,
        status=status,
        gender=gender,
        academic_year_id=academic_year_id,
        grade_level_id=grade_level_id,
        section_id=section_id,
        sort=sort,
    )
    return xlsx_response(data, service.export_filename())


@router.get("/list-report", response_model=StudentList)
def list_report(
    _: Reader,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: StudentStatus | None = None,
    gender: StudentGender | None = None,
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
    grade_level_id: Annotated[int | None, Query(ge=1)] = None,
    section_id: Annotated[int | None, Query(ge=1)] = None,
    sort: Annotated[str | None, Query(max_length=50)] = None,
    lang: Language | None = None,
    columns: Columns = None,
) -> StudentList:
    """The same rows and columns as the export, for printing a student list."""
    language, headers, rows, limited = service.student_rows(
        db,
        language=lang,
        columns=columns,
        q=q,
        status=status,
        gender=gender,
        academic_year_id=academic_year_id,
        grade_level_id=grade_level_id,
        section_id=section_id,
        sort=sort,
    )
    return StudentList(
        language=language.value,
        columns=[ListColumn(key=k, label=label) for k, label in headers],
        rows=rows,
        limited=limited,
    )

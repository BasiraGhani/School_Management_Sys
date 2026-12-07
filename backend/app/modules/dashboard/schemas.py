"""The dashboard (FR-DSH-1): each block is present only for users allowed to see it."""

import datetime as dt

from pydantic import BaseModel, Field

from app.modules.exams.models import ExamKind


class YearBrief(BaseModel):
    id: int
    name: str


class GradeCount(BaseModel):
    grade_level_id: int
    name: str
    male: int
    female: int
    total: int


class EnrollmentBlock(BaseModel):
    """`students:read`: active enrollments of the current year."""

    total: int
    by_grade: list[GradeCount]
    staff_active: int | None = Field(description="Active staff, for users with `staff:read`.")


class SectionBrief(BaseModel):
    section_id: int
    name: str = Field(description='As "Grade 7 A".')


class AttendanceBlock(BaseModel):
    """`attendance:manage`: today across the school."""

    day_off: bool
    sections: int
    taken: int
    recorded: int = Field(description="Students with a status recorded today.")
    present: int = Field(description="Present or late.")
    present_percent_x100: int | None = Field(description="Of those recorded; null if none.")
    not_taken: list[SectionBrief] = Field(description="Up to 10, by grade and name.")


class RecentPayment(BaseModel):
    id: int
    receipt_no: str
    student_id: int
    student_name: str
    amount: int
    paid_on: dt.date


class FinanceBlock(BaseModel):
    """`invoices:read`: this month of the school calendar, today, and the latest payments."""

    period_year: int
    period_month: int
    billed: int = Field(description="Invoices for this month, not void.")
    collected: int = Field(description="Paid towards them so far.")
    outstanding: int
    outstanding_all: int = Field(description="Everything owed on open invoices, any month.")
    today_collected: int
    today_payments: int
    recent_payments: list[RecentPayment] = Field(description="The 5 latest valid payments.")


class ExamBrief(BaseModel):
    id: int
    name: str
    kind: ExamKind


class SheetBrief(BaseModel):
    sheet_id: int | None = Field(description="None when the sheet has not been opened yet.")
    exam_id: int
    exam_name: str
    section_id: int
    section_name: str
    subject_id: int
    subject_name: str


class AcademicsBlock(BaseModel):
    """`exams:manage` or `marks:lock`: open exams and sheets waiting to be locked."""

    open_exams: list[ExamBrief]
    awaiting_lock: int
    awaiting: list[SheetBrief] = Field(description="Up to 10, oldest submission first.")


class TaughtBrief(BaseModel):
    section_id: int
    name: str
    is_class_teacher: bool
    subjects: list[str] = Field(description="Subject codes.")


class TodayLesson(BaseModel):
    period_name: str
    start_time: dt.time
    end_time: dt.time
    section_id: int
    section_name: str
    subject_name: str


class TeacherBlock(BaseModel):
    """For users with `attendance:mark` or `marks:enter` who teach in the current year: their
    own classes only."""

    sections: list[TaughtBrief]
    today: list[TodayLesson] = Field(description="With `timetable:read`.")
    attendance_due: list[SectionBrief] = Field(description="With `attendance:mark`.")
    sheets_to_submit: list[SheetBrief] = Field(description="With `marks:enter`.")


class Dashboard(BaseModel):
    today: dt.date
    academic_year: YearBrief | None
    enrollment: EnrollmentBlock | None
    attendance: AttendanceBlock | None
    finance: FinanceBlock | None
    academics: AcademicsBlock | None
    teacher: TeacherBlock | None

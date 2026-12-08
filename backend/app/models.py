"""Imports every ORM model so `Base.metadata` is complete.

Alembic (`alembic/env.py`) and the model/migration consistency test import this module.
When a task adds a `models.py`, import it here.
"""

from app.core.audit import AuditLog
from app.core.db import Base
from app.core.sequences import SequenceCounter
from app.modules.academics.models import AcademicYear, Term
from app.modules.announcements.models import Announcement
from app.modules.attendance.models import AttendanceSession, StaffAttendance, StudentAttendance
from app.modules.auth.models import RefreshToken
from app.modules.classes.models import GradeLevel, Section, Shift
from app.modules.documents.models import StudentDocument
from app.modules.enrollments.models import Enrollment
from app.modules.exams.models import Exam
from app.modules.expenses.models import Expense, ExpenseCategory
from app.modules.fees.models import FeePlan, FeeType, StudentDiscount
from app.modules.invoices.models import Invoice, InvoiceLine
from app.modules.marks.models import Mark, MarkSheet
from app.modules.payments.models import Payment, PaymentAllocation
from app.modules.payroll.models import PayrollItem, PayrollRun, StaffAdvance
from app.modules.results.models import AnnualResult, AnnualResultSubject
from app.modules.settings.models import Setting
from app.modules.staff.models import Staff
from app.modules.students.models import Guardian, Student, StudentGuardian
from app.modules.subjects.models import GradeSubject, Subject
from app.modules.system.models import Backup
from app.modules.teaching.models import TeachingAssignment
from app.modules.timetable.models import Period, TimetableEntry
from app.modules.users.models import User, UserRole

__all__ = [
    "AcademicYear",
    "Announcement",
    "AnnualResult",
    "AnnualResultSubject",
    "AttendanceSession",
    "AuditLog",
    "Backup",
    "Base",
    "Enrollment",
    "Exam",
    "Expense",
    "ExpenseCategory",
    "FeePlan",
    "FeeType",
    "GradeLevel",
    "GradeSubject",
    "Guardian",
    "Invoice",
    "InvoiceLine",
    "Mark",
    "MarkSheet",
    "Payment",
    "PaymentAllocation",
    "PayrollItem",
    "PayrollRun",
    "Period",
    "RefreshToken",
    "Section",
    "SequenceCounter",
    "Setting",
    "Shift",
    "Staff",
    "StaffAdvance",
    "StaffAttendance",
    "Student",
    "StudentAttendance",
    "StudentDiscount",
    "StudentDocument",
    "StudentGuardian",
    "Subject",
    "TeachingAssignment",
    "Term",
    "TimetableEntry",
    "User",
    "UserRole",
]

"""The outstanding and defaulters reports as XLSX (P7-08), labelled in the requested language
(default: the school's), right to left in Dari and Pashto, dates in the school's calendar."""

from typing import Literal

from sqlalchemy.orm import Session

from app.core.languages import Language
from app.core.spreadsheet import date_text, workbook_bytes
from app.modules.finance import service
from app.modules.settings.service import get_school_settings

LABELS: dict[Language, dict[str, str]] = {
    Language.EN: {
        "outstanding": "Outstanding",
        "defaulters": "Defaulters",
        "section": "Class",
        "grade": "Grade",
        "billed": "Billed",
        "paid": "Paid",
        "balance": "Outstanding",
        "total": "Total",
        "admission_no": "Admission no.",
        "student": "Student",
        "overdue_balance": "Overdue",
        "invoices": "Overdue invoices",
        "oldest_due_date": "Oldest due date",
        "days_overdue": "Days overdue",
        "guardian": "Guardian",
        "phone": "Phone",
    },
    Language.FA: {
        "outstanding": "باقی‌داری‌ها",  # noqa: RUF001
        "defaulters": "بدهکاران",
        "section": "صنف",
        "grade": "صنف",
        "billed": "صورت‌حساب‌شده",
        "paid": "پرداخت‌شده",
        "balance": "باقی‌مانده",
        "total": "مجموع",
        "admission_no": "نمبر شمولیت",
        "student": "شاگرد",
        "overdue_balance": "معیادگذشته",
        "invoices": "صورت‌حساب‌های معیادگذشته",
        "oldest_due_date": "قدیمی‌ترین سررسید",
        "days_overdue": "روزهای تأخیر",
        "guardian": "سرپرست",
        "phone": "تلیفون",
    },
    Language.PS: {
        "outstanding": "پاتې پیسې",
        "defaulters": "پوروړي",
        "section": "ټولګی",
        "grade": "ټولګی",
        "billed": "بل شوي",
        "paid": "تادیه شوي",
        "balance": "پاتې",
        "total": "ټول",
        "admission_no": "د شمولیت شمېره",
        "student": "زده کوونکی",
        "overdue_balance": "وخت تېر شوي",
        "invoices": "وخت تېر شوي بلونه",
        "oldest_due_date": "تر ټولو زړه د تادیې نېټه",
        "days_overdue": "د ځنډ ورځې",
        "guardian": "سرپرست",
        "phone": "تلیفون",
    },
}

RTL = (Language.FA, Language.PS)


def outstanding(
    db: Session,
    *,
    group_by: Literal["section", "grade"],
    academic_year_id: int | None,
    language: Language | None,
) -> bytes:
    lang = language or get_school_settings(db).default_language
    labels = LABELS[lang]
    report = service.outstanding(db, group_by, academic_year_id)
    rows: list[list[str | int]] = [[r.name, r.billed, r.paid, r.outstanding] for r in report.rows]
    rows.append([labels["total"], report.totals.billed, report.totals.paid, report.totals.balance])
    headers = [labels[group_by], labels["billed"], labels["paid"], labels["balance"]]
    return workbook_bytes(labels["outstanding"], headers, rows, right_to_left=lang in RTL)


def defaulters(
    db: Session,
    *,
    days_overdue: int,
    section_id: int | None,
    grade_level_id: int | None,
    language: Language | None,
) -> bytes:
    settings = get_school_settings(db)
    lang = language or settings.default_language
    labels = LABELS[lang]
    report = service.defaulters(
        db, days_overdue=days_overdue, section_id=section_id, grade_level_id=grade_level_id
    )
    columns = (
        "admission_no",
        "student",
        "section",
        "overdue_balance",
        "invoices",
        "oldest_due_date",
        "days_overdue",
        "guardian",
        "phone",
    )
    rows = [
        [
            d.admission_no,
            d.student_name,
            d.section_name,
            d.overdue_balance,
            d.invoices,
            date_text(d.oldest_due_date, settings.calendar),
            d.days_overdue,
            d.guardian_name or "",
            d.guardian_phone or "",
        ]
        for d in report.rows
    ]
    return workbook_bytes(
        labels["defaulters"], [labels[c] for c in columns], rows, right_to_left=lang in RTL
    )

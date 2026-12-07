"""The outstanding and defaulters reports as XLSX (P7-08), labelled in the requested language
(default: the school's), right to left in Dari and Pashto, dates in the school's calendar."""

import datetime as dt
from typing import Literal

from sqlalchemy.orm import Session

from app.core.languages import Language
from app.core.spreadsheet import date_text, workbook_bytes
from app.modules.finance import reports, service
from app.modules.settings.service import get_school_settings

LABELS: dict[Language, dict[str, str]] = {
    Language.EN: {
        "collections": "Collections",
        "day": "Date",
        "method": "Method",
        "cashier": "Cashier",
        "fee_type": "Fee type",
        "payments": "Payments",
        "amount": "Amount",
        "income_expense": "Income and expense",
        "month": "Month",
        "income": "Fee income",
        "payroll": "Payroll",
        "expense_total": "Total expense",
        "net": "Net",
        "cash": "Cash",
        "bank": "Bank",
        "hawala": "Hawala",
        "mobile_money": "Mobile money",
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
        "collections": "دریافت‌ها",  # noqa: RUF001
        "day": "تاریخ",
        "method": "شیوه",
        "cashier": "دریافت‌کننده",
        "fee_type": "نوع فیس",
        "payments": "پرداخت‌ها",  # noqa: RUF001
        "amount": "مبلغ",
        "income_expense": "عاید و مصرف",
        "month": "ماه",
        "income": "عاید فیس",
        "payroll": "معاشات",
        "expense_total": "مجموع مصارف",
        "net": "خالص",
        "cash": "نقد",
        "bank": "بانک",
        "hawala": "حواله",
        "mobile_money": "پول موبایلی",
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
        "collections": "ترلاسه شوې پیسې",
        "day": "نېټه",
        "method": "ډول",
        "cashier": "ترلاسه کوونکی",
        "fee_type": "د فیس ډول",
        "payments": "تادیې",
        "amount": "مبلغ",
        "income_expense": "عاید او لګښت",
        "month": "میاشت",
        "income": "د فیس عاید",
        "payroll": "معاشونه",
        "expense_total": "ټول لګښت",
        "net": "خالص",
        "cash": "نغدې",
        "bank": "بانک",
        "hawala": "حواله",
        "mobile_money": "موبایلي پیسې",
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


def collections(
    db: Session,
    *,
    date_from: dt.date,
    date_to: dt.date,
    group_by: reports.GroupBy,
    language: Language | None,
) -> bytes:
    settings = get_school_settings(db)
    lang = language or settings.default_language
    labels = LABELS[lang]
    report = reports.collections(db, date_from=date_from, date_to=date_to, group_by=group_by)

    def label(key: str, text: str) -> str:
        if group_by == "day":
            return date_text(dt.date.fromisoformat(key), settings.calendar)
        if group_by == "method":
            return labels[key]
        return text

    rows: list[list[str | int]] = [
        [label(r.key, r.label), r.payments, r.amount] for r in report.rows
    ]
    rows.append([labels["total"], report.payments, report.total])
    headers = [labels[group_by], labels["payments"], labels["amount"]]
    return workbook_bytes(labels["collections"], headers, rows, right_to_left=lang in RTL)


def income_expense(db: Session, *, year: int, language: Language | None) -> bytes:
    """A row per month of the school year: income, each category, payroll, total, net."""
    settings = get_school_settings(db)
    lang = language or settings.default_language
    labels = LABELS[lang]
    report = reports.income_expense(db, year=year)
    headers = [
        labels["month"],
        labels["income"],
        *[c.name for c in report.categories],
        labels["payroll"],
        labels["expense_total"],
        labels["net"],
    ]
    rows: list[list[str | int]] = [
        [
            f"{year}/{m.month:02d}",
            m.income,
            *[e.amount for e in m.expenses],
            m.payroll,
            m.expense_total,
            m.net,
        ]
        for m in report.months
    ]
    t = report.totals
    rows.append(
        [
            labels["total"],
            t.income,
            *[e.amount for e in t.expenses],
            t.payroll,
            t.expense_total,
            t.net,
        ]
    )
    return workbook_bytes(labels["income_expense"], headers, rows, right_to_left=lang in RTL)

"""Measure NFR-PERF-1 against a running server (P9-06, docs/PERFORMANCE.md).

    cd backend
    uv run python ../scripts/measure_performance.py http://127.0.0.1:8000 admin <password>

Signs in, finds a class, a student, a mark sheet and the current year, then requests each list
or search endpoint (budget 500 ms) and each report (budget 3 s) once to warm up and RUNS times,
and prints a Markdown table of the median and slowest time with the budget's verdict. Exits 1
if any median is over its budget. Reads only: the measured requests change nothing.
"""

import datetime as dt
import statistics
import sys
import time
from typing import Any

import httpx2 as httpx

RUNS = 7
LIST_BUDGET_MS = 500
REPORT_BUDGET_MS = 3000


def main(base: str, username: str, password: str) -> int:
    with httpx.Client(base_url=f"{base}/api/v1", timeout=60) as client:
        token = client.post("/auth/login", json={"username": username, "password": password})
        token.raise_for_status()
        client.headers["Authorization"] = f"Bearer {token.json()['access_token']}"

        def first(path: str) -> dict[str, Any]:
            items: list[dict[str, Any]] = client.get(path).json()["items"]
            return items[0]

        year = first("/academic-years?is_current=true")
        section = first(f"/sections?academic_year_id={year['id']}&page_size=100")
        student = first("/students?page_size=1")
        exam = first(f"/exams?academic_year_id={year['id']}")
        sheet = client.get(f"/exams/{exam['id']}/mark-sheets?section_id={section['id']}").json()
        sheet_id = sheet["sheets"][0]["id"]
        year_no = int(year["name"]) if str(year["name"]).isdigit() else 1405
        # The last school day before today (Friday is the usual day off).
        day = dt.date.today() - dt.timedelta(days=1)
        while day.weekday() == 4:
            day -= dt.timedelta(days=1)
        last_day = day.isoformat()

        lists = [
            ("Students, first page", "/students?page=1&page_size=25"),
            ("Students, page 20", "/students?page=20&page_size=25"),
            ("Students, search by name", "/students?q=احمد&page_size=25"),
            ("Students, search by admission number", "/students?q=00042&page_size=25"),
            ("Student record", f"/students/{student['id']}"),
            ("Class list (roster)", f"/sections/{section['id']}/roster"),
            ("Staff", "/staff?page_size=25"),
            ("Invoices", "/invoices?page_size=25"),
            ("Invoices, unpaid", "/invoices?status=unpaid&page_size=25"),
            ("Payments", "/payments?page_size=25"),
            ("Expenses", "/expenses?page_size=25"),
            ("Audit log", "/audit-logs?page_size=50"),
            ("Attendance of a class for a day", f"/sections/{section['id']}/attendance?date={last_day}"),
            ("Mark sheet", f"/mark-sheets/{sheet_id}"),
            ("Student ledger", f"/students/{student['id']}/ledger"),
        ]
        reports = [
            ("Dashboard", "/dashboard"),
            ("Outstanding fees, by class", "/finance/outstanding?group_by=section"),
            ("Defaulters", "/finance/defaulters"),
            ("Collections, whole year, by fee type",
             f"/finance/collections?date_from={year['start_date']}&date_to={year['end_date']}&group_by=fee_type"),
            ("Income and expense, year", f"/finance/income-expense?year={year_no}"),
            ("Attendance register, month", f"/sections/{section['id']}/attendance/register?year={year_no}&month=9"),
            ("Attendance today, all classes", f"/attendance/daily-summary?date={last_day}&page_size=100"),
            ("Student export (XLSX, all students)", "/students/export"),
            ("Outstanding fees export (XLSX)", "/finance/outstanding/export?group_by=section"),
        ]  # fmt: skip

        failures = 0
        print("| Request | Kind | Median (ms) | Slowest (ms) | Budget |")
        print("|---|---|---:|---:|---|")
        for kind, budget, rows in (("list", LIST_BUDGET_MS, lists), ("report", REPORT_BUDGET_MS, reports)):
            for label, path in rows:
                timings = []
                for run in range(RUNS + 1):
                    started = time.perf_counter()
                    response = client.get(path)
                    elapsed = (time.perf_counter() - started) * 1000
                    if response.status_code != 200:
                        print(f"| {label} | {kind} | error {response.status_code} | | |")
                        failures += 1
                        break
                    if run:  # the first request warms caches
                        timings.append(elapsed)
                else:
                    median = statistics.median(timings)
                    ok = median <= budget
                    failures += not ok
                    verdict = f"{'ok' if ok else 'OVER'} (< {budget} ms)"
                    print(f"| {label} | {kind} | {median:.0f} | {max(timings):.0f} | {verdict} |")
        return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))

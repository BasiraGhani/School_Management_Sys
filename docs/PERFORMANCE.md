# Performance

Measurements for **NFR-PERF-1**: with 2,000 students and three years of data, list and search
endpoints respond in under 500 ms and report endpoints in under 3 s on a 4-core / 8 GB server.
Measured on 2026-12-08 for task P9-06.

## How it was measured

- **Data.**
  - *Demo*: `seed-demo --date 2026-12-08` (seed 1405): 600 students in 24 classes, 40 staff,
    30,600 attendance records, 5,400 marks, 1,800 invoices, 1,373 payments.
  - *2,000 students*: the same generator scaled up (`DemoSize(sections_per_grade=6,
    students=2000, staff=100, teachers=88, attendance_days=270, invoice_months=9)`, seed 2000):
    1,944 students in 72 classes, 437,400 attendance records, 17,496 marks, 17,496 invoices,
    14,705 payments, 41,001 audit records — the year so far, about nine months; 112 MB in
    PostgreSQL. All reconciliation checks pass on both.
- **Server.** The API (`uvicorn app.main:app`, one process, as in production) on an Apple M1
  with 8 cores and 8 GB, against SQLite and against PostgreSQL 16 on the same machine.
- **Requests.** `scripts/measure_performance.py` signs in as the admin and requests each
  endpoint once to warm up and then 7 times; the table gives the median in milliseconds, and
  for the largest dataset also the slowest of the 7. Times are measured at the client, so
  they include the HTTP round trip and JSON or XLSX encoding. The endpoints are the screens'
  own requests: the first and a later page of a list, searches, a record, and every report.

## Results (milliseconds, median of 7)

| Request | Budget | Demo, SQLite | Demo, PostgreSQL | 2,000 students, PostgreSQL (slowest) |
|---|---|---:|---:|---:|
| Students, first page | 500 ms | 5 | 6 | 6 (7) |
| Students, page 20 | 500 ms | 7 | 6 | 6 (7) |
| Students, search by name | 500 ms | 6 | 6 | 7 (8) |
| Students, search by admission number | 500 ms | 4 | 5 | 6 (7) |
| Student record | 500 ms | 4 | 5 | 5 (6) |
| Class list (roster) | 500 ms | 4 | 6 | 6 (7) |
| Staff | 500 ms | 4 | 6 | 6 (6) |
| Invoices | 500 ms | 9 | 9 | 16 (17) |
| Invoices, unpaid | 500 ms | 7 | 8 | 10 (11) |
| Payments | 500 ms | 5 | 5 | 7 (7) |
| Expenses | 500 ms | 4 | 5 | 6 (6) |
| Audit log | 500 ms | 4 | 5 | 6 (7) |
| Attendance of a class for a day | 500 ms | 5 | 7 | 6 (51) |
| Mark sheet | 500 ms | 6 | 8 | 8 (9) |
| Student ledger | 500 ms | 3 | 3 | 4 (4) |
| Dashboard | 3 s | 6 | 9 | 13 (14) |
| Outstanding fees, by class | 3 s | 4 | 4 | 10 (11) |
| Defaulters | 3 s | 18 | 21 | 138 (142) |
| Collections, whole year, by fee type | 3 s | 182 | 31 | 402 (451) |
| Income and expense, year | 3 s | 4 | 5 | 7 (7) |
| Attendance register, month | 3 s | 7 | 8 | 9 (10) |
| Attendance today, all classes | 3 s | 6 | 7 | 10 (12) |
| Student export (XLSX, all students) | 3 s | 97 | 102 | 369 (438) |
| Outstanding fees export (XLSX) | 3 s | 7 | 8 | 15 (16) |

Every request is far inside its budget: the slowest list is under 20 ms (budget 500 ms) and
the slowest report, the year's collections by fee type on 14,705 payments, about 0.4 s
(budget 3 s).

## What this does and does not show

- **Hardware.** The M1 has the reference server's memory but more, and faster, cores. All
  measured requests are single requests, which use one core, so the core count matters little.
  A 4-core server with slower cores will take longer per request; the margin is large (the
  slowest report used about a seventh of its budget), but the numbers should be confirmed on
  the school's server with the script below.
- **Three years.** The generator makes one school year, so "three years of data" was not
  measured directly. The endpoints that grow with history are the year-wide reports
  (collections, income and expense, outstanding, defaulters) and the audit log. Lists and
  searches are paginated and indexed, and reports are limited to a date range, a year or the
  open invoices, so their cost grows with the data in that range, not with the whole history.
  The largest measured report (collections for a year, 0.4 s) is the one to re-check once a
  school has three years of real data.
- **Concurrency.** One request at a time; a school's office has a handful of users at once.

## Repeating the measurement

```
cd backend
DATABASE_URL=... uv run alembic upgrade head
DATABASE_URL=... uv run python -m app.cli seed-demo --date 2026-12-08
DATABASE_URL=... uv run uvicorn app.main:app --port 8021 &
uv run python ../scripts/measure_performance.py http://127.0.0.1:8021 admin demo-school-1
```

The script prints the table and exits with status 1 if any median is over its budget.

`seed-demo` itself takes about 22 s on SQLite and 34 s on PostgreSQL on this machine (the
task asks for under two minutes); the 2,000-student year takes about 5 minutes.

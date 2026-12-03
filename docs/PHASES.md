# Phases

Ten phases, 62 tasks. Each phase ends with a state that can be run and shown to someone. Task detail is in `TASKS.md`.

| Phase | Name | Tasks | Result |
|---|---|:-:|---|
| 0 | Foundation | 7 | Both apps run, talk to each other, switch language and direction, CI is green |
| 1 | Authentication and users | 7 | Staff can sign in; admin manages users; actions are audited |
| 2 | School setup | 6 | School profile, years, terms, grades, sections, subjects are configured |
| 3 | Students | 6 | Students are admitted, enrolled, searched, imported and exported |
| 4 | Staff and timetable | 5 | Staff records, teaching assignments and a conflict-free timetable |
| 5 | Attendance | 5 | Teachers take attendance; office sees registers and summaries |
| 6 | Exams and results | 7 | Marks entered and locked; results, report cards, retakes, promotion |
| 7 | Fees and finance | 10 | Invoices, payments, receipts, expenses, payroll, finance reports |
| 8 | Dashboard and reports | 3 | Role dashboards, lists, certificates, ID cards, announcements |
| 9 | Hardening and production | 6 | PostgreSQL, security, backups, deployment, end-to-end tests, manual |

## Order and dependencies

```
0 → 1 → 2 → 3 ─┬─ 4 → 5 → 6 ─┐
               └─ 7 ─────────┴─ 8 → 9
```

Phase 7 needs only Phases 0–3. If collecting fees is the school's first priority, run Phase 7 straight after Phase 3 and return to 4–6 afterwards. Two tasks then need care: P7-06 (payroll) depends on P4-01 (staff API), so do P4-01 first or leave P7-06 and P7-09 until Phase 4 is done.

## Suggested releases

| Release | Phases | The school can |
|---|---|---|
| R1 · Registry | 0–3 | Replace paper student files and class lists |
| R2 · Daily operations | 4–5 | Run timetable and attendance |
| R3 · Academics | 6 | Produce results and report cards, promote the year |
| R4 · Finance | 7 | Bill, collect and report |
| R5 · Production | 8–9 | Run on PostgreSQL with backups and a manual |

A pilot with real users is realistic after R1 if the PostgreSQL, backup and deployment tasks (P9-01, P9-03, P9-04) are pulled forward.

---

## Phase 0 — Foundation

**Goal** A working skeleton with every convention in place before any feature exists, so later tasks only add features.

**Delivers** Repository layout; FastAPI app with settings, error envelope and health check; database layer with Alembic and test fixtures; React app shell; i18n with three languages, RTL and Jalali utilities; typed API client; CI.

**Exit check**
- `GET /api/v1/health` answers; the frontend footer shows the backend version through the typed client.
- Switching to Dari or Pashto flips the whole layout; a sample date shows as a Jalali date with the Afghan month name.
- CI passes on a pull request; `alembic upgrade head` then `downgrade base` works on an empty database.

## Phase 1 — Authentication and users

**Goal** Nobody reaches data without signing in, and every later endpoint has a permission system to plug into.

**Delivers** Users and roles; login, refresh, logout, lockout, forced password change; permission matrix and guard test; user administration; audit log; login screen, protected routes, permission-aware navigation; shared table and form components.

**Exit check**
- Admin signs in, creates a registrar, who must change password at first sign-in.
- A registrar calling a user-management endpoint gets 403; five wrong passwords lock the account.
- The audit log shows who did what.

## Phase 2 — School setup

**Goal** The structure that students, staff and fees attach to.

**Delivers** School settings and calendar service; academic years and terms; grade levels, shifts, sections; subjects and curriculum; settings and structure screens; working-year selector.

**Exit check**
- Year 1405 exists with two terms and is current; grades 1–12 are seeded; grade 7 has sections and a curriculum.
- Changing the school name and logo changes the header and login page.

## Phase 3 — Students

**Goal** A complete student registry.

**Delivers** Students and guardians; enrollment, transfer, withdrawal, rosters; photo and document uploads; list, admission form and profile screens; import and export.

**Exit check**
- Admit a student with a guardian and photo, enroll into a section, move to another section, print the class roster.
- Search finds a student by a name typed with Arabic `ي`/`ك` and by an admission number typed in Persian digits.
- A 200-row spreadsheet imports with a clear error report for bad rows.

## Phase 4 — Staff and timetable

**Goal** Know who teaches what, where and when; this also switches on teacher-scoped access.

**Delivers** Staff records with confidential salary; class teachers and subject assignments; teacher scope; periods and timetable with conflict detection; staff and timetable screens.

**Exit check**
- A teacher signs in and sees only their own sections and students.
- Placing a teacher in two sections in the same period is refused with a message naming the clash.
- A registrar cannot see salaries; the accountant can.

## Phase 5 — Attendance

**Goal** Daily attendance fast enough that teachers use it.

**Delivers** Student attendance with edit window; registers and summaries; staff attendance; phone-friendly marking screen; monthly register print.

**Exit check**
- A teacher marks a class of 40 on a phone in under a minute.
- The monthly register for Mizan prints on A4 in Dari.
- A teacher cannot edit attendance from last week; the registrar can.

## Phase 6 — Exams and results

**Goal** From marks entry to promoted students.

**Delivers** Exams; mark sheets with submit and lock; results engine; results sheet and report cards; retakes; year-end promotion.

**Before starting** Confirm the assessment rules with the school (`DECISIONS.md` D-010).

**Exit check**
- Midterm and final marks entered and locked for one section; results computed; outcomes and ranks match a hand-checked example.
- Report cards for the section print as one batch.
- A conditional student's retake produces a final outcome; rollover creates next year's enrollments and can be run twice without duplicates.

## Phase 7 — Fees and finance

**Goal** Every afghani billed, collected and spent is recorded and traceable.

**Delivers** Fee types, plans, discounts; invoice generation; payments, allocation, receipts, voids; ledgers and defaulters; expenses; payroll; finance reports.

**Exit check**
- Generate Hamal invoices for the school, run again: zero duplicates.
- Take a partial payment, print the receipt, see the ledger balance; void the payment as admin and see balances restored.
- Monthly income versus expense report matches the entered data.

## Phase 8 — Dashboard and reports

**Goal** Each role lands on what matters to them, and the office can print what it needs.

**Delivers** Role dashboards; class and student lists; certificates and ID cards; announcements.

**Exit check**
- Admin, accountant and teacher each see a different, correct dashboard.
- An enrollment certificate and a sheet of ID cards print correctly in Dari.

## Phase 9 — Hardening and production

**Goal** Safe to run with real data.

**Delivers** PostgreSQL support and data migration; security hardening; backup and restore; deployment packaging and guide; end-to-end smoke tests; demo data and user manual.

**Exit check**
- The full test suite passes on PostgreSQL in CI; a populated SQLite database migrates with matching row counts and totals.
- A backup taken from the admin page restores onto a clean machine.
- A fresh server is brought up from the deployment guide alone, with no internet access after installation.

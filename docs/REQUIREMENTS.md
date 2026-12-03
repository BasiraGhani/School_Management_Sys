# Sayeq Private School Management System — Requirements

Version 1.0 · 2026-12-03 · Baseline for implementation

Requirement ids (`FR-…`, `NFR-…`) are referenced from `TASKS.md`. Do not renumber; add new ids at the end of a section.

---

## 1. Purpose and scope

A web application that runs the daily administration of one private school (grades 1–12): student records, enrollment, staff, class structure, timetable, attendance, exams and results, fees and school finance.

One installation serves one school. The school's identity (name, logo, currency, calendar, language) is configuration, not code, so the same build can be installed for another school.

## 2. Assumptions

These are working assumptions. Each one that turns out wrong should be corrected in `docs/DECISIONS.md` before the phase that depends on it.

| # | Assumption | Affects |
|---|---|---|
| A1 | The school is in Afghanistan. UI languages are Dari, Pashto and English; Dari and Pashto are right-to-left. | All UI |
| A2 | Dates are shown in the Solar Hijri (Jalali) calendar with Afghan month names (Hamal, Sawr, …). Dates are stored Gregorian. | All dates, fees, attendance |
| A3 | One currency per installation, default Afghani (AFN), whole units only (no decimals). | Finance |
| A4 | Grades 1–12, several sections per grade, optional morning/afternoon shifts. | Academics |
| A5 | Each subject is assessed per year by a midterm exam (40 marks) and a final exam (60 marks); subject pass mark is 40 of 100. A student failing a small number of subjects is "conditional" and sits a retake; too many absences makes a student "deprived". All numbers are configurable. | Exams, results |
| A6 | Marks are whole numbers. | Exams |
| A7 | Tuition is billed per Solar Hijri month. Payments are taken at the school office in cash, bank transfer, hawala or mobile money and recorded by staff. | Fees |
| A8 | The server is a PC or small server on the school network, or a VPS. The system must work with no internet access. | Deployment, frontend assets |
| A9 | Office staff use desktop browsers. Teachers may use phones for attendance and marks. | UI layout |
| A10 | Up to about 2,000 students, 150 staff, 20 simultaneous users. | Performance |

## 3. Users and roles

| Role | Who | Summary of access |
|---|---|---|
| `admin` | Owner, principal | Everything, including users, settings, voids, overrides, backups |
| `registrar` | Office / administration staff | Students, enrollment, class structure (read), staff (no salary), timetable, attendance, results (read), reports |
| `accountant` | Finance office | Fee setup, invoices, payments, expenses, payroll, finance reports; students and staff read-only |
| `teacher` | Teaching staff | Own sections and subjects only: roster, attendance, marks entry, results (read), own timetable |

A user can hold more than one role. The exact permission matrix is in `docs/ARCHITECTURE.md` §4.

Parents and students do not log in in v1.

## 4. Functional requirements

### 4.1 Authentication and users

- **FR-AUTH-1** Users sign in with username and password.
- **FR-AUTH-2** Sessions use a short-lived access token and a rotating refresh token; users can sign out, which revokes the session.
- **FR-AUTH-3** After 5 consecutive failed sign-ins the account is locked for 15 minutes.
- **FR-AUTH-4** Users can change their own password. Accounts created or reset by an admin must change password at first sign-in.
- **FR-AUTH-5** Every API operation is authorised on the server by role-based permissions; teachers are additionally restricted to their own sections and subjects.
- **FR-USR-1** Admins create and edit users and assign roles.
- **FR-USR-2** Users are deactivated, never deleted.
- **FR-USR-3** Admins can reset a user's password to a temporary one.
- **FR-USR-4** The system refuses to deactivate or demote the last active admin, and a user cannot deactivate themself.

### 4.2 Audit

- **FR-AUD-1** Every create, update, delete, void, lock/unlock, override and sign-in event is recorded with user, time, entity and a summary of changes.
- **FR-AUD-2** Admins can browse and filter the audit log.
- **FR-AUD-3** Audit records cannot be edited or deleted through the application.

### 4.3 School settings

- **FR-SET-1** School profile: name, address, phone, email, logo, text for document headers and receipt footers.
- **FR-SET-2** Localisation: default language, calendar (Jalali or Gregorian), time zone, currency code and symbol, weekly days off.
- **FR-SET-3** Assessment rules: midterm and final maximum marks, subject pass mark, maximum failed subjects for "conditional", maximum absence percentage, ranking rule.
- **FR-SET-4** Number formats for admission numbers, staff numbers, invoices and receipts.

### 4.4 Academic structure

- **FR-ACA-1** Academic years with name, start and end date, and status (planning, active, closed). Exactly one year is "current".
- **FR-ACA-2** Terms inside an academic year.
- **FR-ACA-3** Grade levels (1–12, extendable).
- **FR-ACA-4** Sections per grade and year, with name, shift, gender (boys, girls, mixed), capacity and room.
- **FR-ACA-5** Shifts with start and end time.
- **FR-ACA-6** Subjects.
- **FR-ACA-7** Curriculum: which subjects each grade studies, their order, and whether they count toward the total.
- **FR-ACA-8** A "working year" selector in the UI; year-scoped screens follow it and default to the current year.

### 4.5 Students

- **FR-STU-1** Admission record: admission number, first name, last name (optional), father's name, grandfather's name, Latin-script name (optional), gender, date of birth, place of birth, national ID (tazkira) number (optional), phone, province, district, address, previous school, admission date, notes.
- **FR-STU-2** One or more guardians per student with relation and phone; one is primary. A guardian can be linked to several students (siblings).
- **FR-STU-3** Search by name, father's name, admission number or phone, tolerant of Persian/Arabic digit and letter variants; filter by status, gender, grade, section and year.
- **FR-STU-4** Status lifecycle: active, suspended, withdrawn, transferred out, graduated, each change with date and reason.
- **FR-STU-5** Student photo and scanned documents can be uploaded, viewed and removed.
- **FR-STU-6** Bulk import from CSV/XLSX with a validation preview, and export of filtered lists to XLSX.
- **FR-STU-7** A student profile screen bringing together details, guardians, enrollment history, attendance, results, fees and documents.

### 4.6 Enrollment

- **FR-ENR-1** Enroll a student into a section for an academic year; one enrollment per student per year.
- **FR-ENR-2** Section capacity is checked; exceeding it requires an explicit override.
- **FR-ENR-3** Move a student to another section during the year, keeping attendance, marks and fees attached.
- **FR-ENR-4** Withdraw a student during the year with date and reason.
- **FR-ENR-5** Section roster with roll numbers; roll numbers can be regenerated.
- **FR-ENR-6** Enrollment history per student.

### 4.7 Staff, teaching and timetable

- **FR-STF-1** Staff records: staff number, names, gender, phone, type (teacher, administrative, support), qualification, hire date, base salary, status.
- **FR-STF-2** A staff member can be given a user account.
- **FR-STF-3** Salary fields are visible only to admin and accountant.
- **FR-STF-4** Staff status: active, on leave, left.
- **FR-TCH-1** Each section has a class teacher.
- **FR-TCH-2** Each subject in a section is assigned to a teacher.
- **FR-TCH-3** Periods (lesson slots and breaks) with times.
- **FR-TCH-4** Weekly timetable per section; the system prevents a teacher being placed in two sections in the same period.
- **FR-TCH-5** Timetable views per section and per teacher, printable.

### 4.8 Attendance

- **FR-ATT-1** Daily attendance per section: present, absent, late, sick, on leave, with optional note.
- **FR-ATT-2** Teachers mark only their own sections and can edit only within a short window (default 2 days); office staff can correct any date in an open year.
- **FR-ATT-3** Monthly register per section in the configured calendar, printable.
- **FR-ATT-4** Per-student summary and absence percentage for the year.
- **FR-ATT-5** Daily overview: which sections have and have not taken attendance, with totals.
- **FR-ATT-6** Daily staff attendance with monthly register and per-staff summary.

### 4.9 Exams and results

- **FR-EXM-1** Define the year's exams: midterm, final, retake, with maximum marks and dates.
- **FR-EXM-2** Enter marks per exam, section and subject in a grid; a student can be marked absent.
- **FR-EXM-3** Mark sheets move draft → submitted → locked. Teachers submit; admins lock and (with a reason) unlock.
- **FR-EXM-4** Marks are validated against the maximum; entry is possible only while the exam is open.
- **FR-RES-1** Compute annual results per section from locked mark sheets.
- **FR-RES-2** Outcome per student: pass, conditional, fail, deprived, by the configured rules.
- **FR-RES-3** Rank within the section.
- **FR-RES-4** Printable report card per student, and batch print for a section.
- **FR-RES-5** Results sheet per section (all students × subjects), printable.
- **FR-RES-6** Retake marks for conditional students produce a final outcome.
- **FR-RES-7** Results are finalised to lock them; an admin can override an outcome with a recorded reason.
- **FR-PRO-1** Year-end preview of who is promoted, retained or graduating, with target sections.
- **FR-PRO-2** Apply promotion in bulk, creating next year's enrollments; safe to re-run.
- **FR-PRO-3** Students passing the last grade are marked graduated.
- **FR-PRO-4** Copy sections (and optionally teaching assignments) from one year to the next.

### 4.10 Fees and payments

- **FR-FEE-1** Fee types (tuition, admission, transport, books, exam, …) with a frequency: monthly, per term, annual, one-time.
- **FR-FEE-2** Fee plan: amount per fee type per grade per year.
- **FR-FEE-3** Per-student discounts (percentage or fixed) with reason and approver.
- **FR-FEE-4** Generate monthly invoices for a section, grade or whole school; re-running never duplicates. Invoices can also be generated ahead for one student.
- **FR-FEE-5** Manual invoice for any fee types for one student.
- **FR-FEE-6** Void an unpaid invoice with a reason.
- **FR-PAY-1** Record a payment against a student's open invoices, oldest first by default, with partial payments.
- **FR-PAY-2** Each payment gets a unique receipt number and a printable receipt.
- **FR-PAY-3** Admins can void a payment with a reason; nothing financial is ever deleted.
- **FR-PAY-4** Student ledger: invoices, payments and balance.
- **FR-PAY-5** Outstanding balances and overdue (defaulter) lists by section and grade.

### 4.11 Expenses and payroll

- **FR-EXP-1** Expense categories.
- **FR-EXP-2** Record expenses with date, category, amount, payee, description.
- **FR-EXP-3** Void an expense with a reason.
- **FR-PRL-1** Monthly payroll run creating one item per active staff member from base salary.
- **FR-PRL-2** Allowances, deductions and salary advances per item.
- **FR-PRL-3** Finalise a run (locks it) and record payment.
- **FR-PRL-4** Printable payslip and payroll sheet.

### 4.12 Reports, dashboard, announcements

- **FR-FIN-1** Collections by day, date range, method and cashier.
- **FR-FIN-2** Income versus expense by month.
- **FR-FIN-3** Billed, collected and outstanding by grade and section.
- **FR-FIN-4** Finance reports export to XLSX and print.
- **FR-DSH-1** A dashboard per role: enrollment counts, today's attendance, collections and outstanding, recent activity, own classes for teachers.
- **FR-RPT-1** Class lists and student lists, printable and exportable.
- **FR-RPT-2** Enrollment certificate and transfer/leaving letter per student from an editable template.
- **FR-RPT-3** Student ID cards, batch printable.
- **FR-ANN-1** Announcements shown on the dashboard to all staff or to teachers, with publish and expiry dates.

### 4.13 Localisation

- **FR-I18N-1** Every screen and printout is available in English, Dari and Pashto; users choose their language and it is remembered.
- **FR-I18N-2** Dari and Pashto render fully right-to-left, including tables, forms, navigation and printouts.
- **FR-I18N-3** Dates display and are entered in the configured calendar. Jalali month names follow Afghan usage in Dari and Pashto.
- **FR-I18N-4** Numeric input accepts Latin, Persian and Arabic digits. Search treats ي/ی and ك/ک as equal.
- **FR-I18N-5** Numbers and money are formatted for the active language.

### 4.14 System

- **FR-SYS-1** Admins can take a backup (database and uploaded files) and there is a documented, tested restore procedure.
- **FR-SYS-2** A system page shows version, database type, last backup and storage use.
- **FR-SYS-3** A command creates realistic demo data for training and testing.

## 5. Non-functional requirements

- **NFR-PERF-1** With 2,000 students and three years of data, list and search endpoints respond in under 500 ms and report endpoints in under 3 s on a 4-core / 8 GB server.
- **NFR-SEC-1** Passwords are hashed with Argon2id; credentials and tokens never appear in logs or audit records.
- **NFR-SEC-2** Authorisation is enforced on the server for every endpoint; UI hiding is convenience only.
- **NFR-SEC-3** Uploaded files are validated by type and size, stored outside the web root, and served only to authorised users.
- **NFR-SEC-4** Production runs over HTTPS with secure cookies, restricted CORS and standard security headers.
- **NFR-SEC-5** Secrets come from environment variables; none are committed.
- **NFR-SEC-6** Sign-in is rate-limited.
- **NFR-REL-1** Automatic daily backup with retention; restore is documented and rehearsed.
- **NFR-REL-2** Multi-step operations (invoice batches, payments, promotion, results) are atomic.
- **NFR-PORT-1** The backend runs unchanged on SQLite and PostgreSQL; the whole test suite passes on both.
- **NFR-PORT-2** A documented procedure moves data from SQLite to PostgreSQL.
- **NFR-OFF-1** The application loads nothing from the internet at runtime: fonts, scripts, styles and images are bundled.
- **NFR-UX-1** Works in current Chrome, Edge and Firefox; attendance and marks entry are usable on a phone.
- **NFR-UX-2** Printouts (receipt, report card, registers, lists) are designed for A4 (receipt also A5) and print correctly in RTL.
- **NFR-UX-3** Forms validate inline, and every screen has loading, empty and error states.
- **NFR-MNT-1** Code is linted, formatted and type-checked; CI runs lint, type-check, tests and build on every pull request.
- **NFR-MNT-2** Business rules (results, invoicing, payment allocation, promotion, payroll) have unit tests covering edge cases; backend line coverage is at least 80%.
- **NFR-MNT-3** Every schema change ships as a reversible migration.
- **NFR-DATA-1** Financial records are immutable once issued: corrected by void and re-issue, never by edit or delete.
- **NFR-DATA-2** Money and marks are stored as integers.

## 6. Out of scope for v1

Parent and student portal · SMS or email notifications · online payment · library · transport routes · hostel · inventory · homework and learning content · biometric attendance · native mobile app · multi-campus or multi-school in one database · general-ledger accounting and tax reporting.

## 7. Open questions for the school

1. Exact assessment rules: midterm/final split, pass mark, how many failed subjects make "conditional", absence limit for "deprived", and whether lower grades are promoted automatically.
2. How ranks are awarded (ties, and whether conditional students are ranked).
3. Which months are billed for tuition, the due day, and whether late fees apply.
4. Whether any fees are charged in a second currency.
5. Standard discounts (siblings, staff children, scholarships) and who approves them.
6. Whether half marks are ever given.
7. Format of existing admission numbers and whether existing records must be imported.
8. Required wording and layout for the report card, certificates and receipts.

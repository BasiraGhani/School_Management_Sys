# Data Model

Target schema for v1. Each table is created by the task named in its heading. If implementation needs a column or table not listed here, add it, update this file in the same pull request, and mention it in the handoff report.

Conventions (see `ARCHITECTURE.md` §5):

- Every table has `id` (integer primary key), `created_at`, `updated_at` (UTC) unless marked *no timestamps*.
- `→ table` is a foreign key, `ON DELETE RESTRICT` unless stated.
- `enum(...)` is a string-backed enumeration. `money` is a non-negative integer.
- `?` marks a nullable column. `UQ` is a unique constraint, `IX` an index.

---

## Core

### sequences (P0-03) — *no timestamps*
```
key          str(50)   UQ
next_value   int       default 1
```

### users (P1-01)
Boolean and counter defaults are also database defaults (`server_default`), written portably (`sa.true()`, `text("0")`).
```
username              str(50)   UQ, stored lower-case
full_name             str(150)
email                 str(255)?
phone                 str(30)?
password_hash         str(255)
is_active             bool      default true
must_change_password  bool      default true
preferred_language    str(5)?   en | fa | ps
failed_login_count    int       default 0
locked_until          datetime?
last_login_at         datetime?
```

### user_roles (P1-01) — *no timestamps*
```
user_id   → users (CASCADE)   IX
role      enum(admin, registrar, accountant, teacher)
UQ(user_id, role)
```

### refresh_tokens (P1-02)
```
user_id      → users (CASCADE)   IX
token_hash   str(64)   UQ
expires_at   datetime
revoked_at   datetime?
revoked_reason enum(rotated, logout, password_change, password_reset, reuse_detected, user_inactive)?   (P1-02; password_reset P1-04)
user_agent   str(255)?
```
Only a token revoked as `rotated` counts as replay when presented again (ARCHITECTURE.md §4.1).

### audit_logs (P1-05) — `created_at` only
```
user_id       → users?   IX
action        str(30)    IX
entity_type   str(50)    IX
entity_id     int?
summary       str(500)
changes       json?
ip_address    str(45)?
IX(entity_type, entity_id), IX(created_at)
```

### settings (P2-01)
```
key     str(100)  UQ
value   json
```
Read and written only through the typed `SchoolSettings` model (`modules/settings/schemas.py`). One row per top-level field (`school_name`, `assessment`, `number_formats`, …); missing rows take the defaults. The reserved key `_logo` holds `{path, mime, size, version}` of the uploaded logo.

## Academic structure

### academic_years (P2-02)
```
name         str(50)   UQ        e.g. "1405"
start_date   date
end_date     date
is_current   bool      default false
status       enum(planning, active, closed)
UQ(is_current) WHERE is_current     partial index: at most one current year
```

### terms (P2-02)
```
academic_year_id  → academic_years   IX
name              str(100)
sort_order        int
start_date        date
end_date          date
UQ(academic_year_id, name)
```

### grade_levels (P2-03)
```
name           str(50)   UQ
level_number   int       UQ      1..20 (seeded 1..12)
```

### shifts (P2-03)
```
name         str(50)   UQ
start_time   time?
end_time     time?            after start_time when both are set
```

### sections (P2-03; `class_teacher_id` added in P4-02)
```
academic_year_id   → academic_years   IX
grade_level_id     → grade_levels     IX
name               str(50)
shift_id           → shifts?
gender             enum(boys, girls, mixed)
capacity           int?             1..500
room               str(50)?
class_teacher_id   → staff?
UQ(academic_year_id, grade_level_id, name)
```

### subjects (P2-04)
```
name         str(100)
code         str(20)   UQ      stored in upper case, so unique regardless of case
is_active    bool      default true
```

### grade_subjects (P2-04)
```
grade_level_id    → grade_levels   IX
subject_id        → subjects       IX
sort_order        int
counts_in_total   bool   default true
UQ(grade_level_id, subject_id)
```

## Students

### students (P3-01)
```
admission_no       str(30)   UQ
first_name         str(100)
last_name          str(100)?
father_name        str(100)
grandfather_name   str(100)?
name_en            str(200)?
gender             enum(male, female)
date_of_birth      date?
place_of_birth     str(100)?
tazkira_no         str(50)?
phone              str(30)?
province           str(100)?
district           str(100)?
address            text?
previous_school    str(200)?
admission_date     date
status             enum(active, suspended, withdrawn, transferred_out, graduated)   IX
status_date        date?
status_reason      str(500)?
photo_path         str(500)?
notes              text?
search_text        str(600)   IX      normalised names + admission_no + phone
```

### guardians (P3-01)
```
full_name     str(150)
phone         str(30)    IX
phone_alt     str(30)?
occupation    str(100)?
address       text?
tazkira_no    str(50)?
```

### student_guardians (P3-01)
```
student_id    → students (CASCADE)    IX
guardian_id   → guardians             IX
relation      enum(father, mother, brother, sister, uncle, grandfather, other)
is_primary    bool
UQ(student_id, guardian_id)
UQ(student_id) WHERE is_primary     partial index: at most one primary guardian
```

### enrollments (P3-02)
```
student_id         → students         IX
academic_year_id   → academic_years   IX
section_id         → sections         IX
roll_no            int?
enrolled_on        date
status             enum(active, withdrawn, completed)
left_on            date?
leave_reason       str(500)?
UQ(student_id, academic_year_id)
```

### student_documents (P3-03)
```
student_id      → students (CASCADE)   IX
kind            enum(tazkira, birth_certificate, previous_results, transfer_letter, photo, other)
file_path       str(500)
original_name   str(255)
mime_type       str(100)
size_bytes      int
uploaded_by     → users
```

## Staff and teaching

### staff (P4-01)
```
staff_no        str(30)   UQ
first_name      str(100)
last_name       str(100)?
father_name     str(100)?
gender          enum(male, female)
phone           str(30)?
email           str(255)?
address         text?
tazkira_no      str(50)?
staff_type      enum(teacher, administrative, support)   IX
qualification   str(200)?
hire_date       date?
base_salary     money     default 0
status          enum(active, on_leave, left)   IX
left_on         date?     the day status became left; cleared on return (P5-03)
user_id         → users?  UQ
photo_path      str(500)?
search_text     str(400)  IX      normalised names + staff_no + phone
```

### teaching_assignments (P4-02)
```
section_id   → sections (CASCADE)   IX
subject_id   → subjects             IX
staff_id     → staff                IX
UQ(section_id, subject_id)
```

### periods (P4-03)
```
shift_id     → shifts?
name         str(50)
sort_order   int
start_time   time
end_time     time
is_break     bool   default false
```

### timetable_entries (P4-03)
```
academic_year_id   → academic_years   IX
section_id         → sections (CASCADE)   IX
day_of_week        int      0 = Saturday … 6 = Friday
period_id          → periods
subject_id         → subjects
staff_id           → staff
UQ(section_id, day_of_week, period_id)
UQ(academic_year_id, staff_id, day_of_week, period_id)
```

## Attendance

### attendance_sessions (P5-01)
```
section_id   → sections   IX
date         date
taken_by     → users
UQ(section_id, date)
```

### student_attendance (P5-01)
```
session_id      → attendance_sessions (CASCADE)   IX
enrollment_id   → enrollments   IX
date            date
status          enum(present, absent, late, sick, leave)
note            str(255)?
UQ(enrollment_id, date)
```

### staff_attendance (P5-03)
```
staff_id    → staff   IX
date        date
status      enum(present, absent, late, sick, leave)
note        str(255)?
marked_by   → users
UQ(staff_id, date)
```

## Exams and results

### exams (P6-01)
```
academic_year_id   → academic_years   IX
term_id            → terms?
name               str(100)
kind               enum(midterm, final, retake)
max_marks          int
start_date         date?
end_date           date?
status             enum(draft, open, closed)
UQ(academic_year_id, kind)
```

### mark_sheets (P6-02)
```
exam_id        → exams      IX
section_id     → sections   IX
subject_id     → subjects
status         enum(draft, submitted, locked)
submitted_by   → users?
submitted_at   datetime?
locked_by      → users?
locked_at      datetime?
UQ(exam_id, section_id, subject_id)
```

### marks (P6-02)
```
mark_sheet_id    → mark_sheets (CASCADE)   IX
enrollment_id    → enrollments   IX
marks_obtained   int?
is_absent        bool   default false
entered_by       → users
UQ(mark_sheet_id, enrollment_id)
```

### annual_results (P6-03; retake columns used in P6-06)
```
enrollment_id          → enrollments   UQ
section_id             → sections      IX
total                  int
max_total              int
percentage_x100        int
absence_percent_x100   int
failed_subjects        int
outcome                enum(pass, conditional, fail, deprived)
rank                   int?
final_outcome          enum(pass, fail, deprived)?
override_reason        str(500)?
overridden_by          → users?
computed_at            datetime
finalized_at           datetime?
```

### annual_result_subjects (P6-03)
```
annual_result_id   → annual_results (CASCADE)   IX
subject_id         → subjects
midterm_marks      int?
final_marks        int?
retake_marks       int?
subject_total      int
passed             bool
midterm_absent     bool   default false
final_absent       bool   default false
UQ(annual_result_id, subject_id)
```

## Fees and payments

### fee_types (P7-01)
```
name        str(100)
code        str(30)   UQ
frequency   enum(monthly, term, annual, one_time)
is_active   bool      default true
```

### fee_plans (P7-01)
```
academic_year_id   → academic_years   IX
grade_level_id     → grade_levels     IX
fee_type_id        → fee_types        IX
amount             money
UQ(academic_year_id, grade_level_id, fee_type_id)
```

### student_discounts (P7-01)
```
enrollment_id   → enrollments   IX
fee_type_id     → fee_types?            null = every fee type
kind            enum(percent, fixed)
value           int                     1..100 for percent, money for fixed
reason          str(255)
approved_by     → users
valid_from      date?
valid_to        date?
is_active       bool   default true
```

### invoices (P7-02)
```
invoice_no       str(30)   UQ
student_id       → students      IX
enrollment_id    → enrollments   IX
period_year      int?
period_month     int?
issue_date       date
due_date         date      IX
subtotal         money
discount_total   money
total            money
paid_total       money     default 0
status           enum(unpaid, partial, paid, void)   IX
batch_key        str(100)?  UQ
void_reason      str(500)?
voided_by        → users?
voided_at        datetime?
created_by       → users
```

### invoice_lines (P7-02)
```
invoice_id        → invoices (CASCADE)   IX
fee_type_id       → fee_types
description       str(255)
amount            money
discount_amount   money   default 0
net_amount        money
```

### payments (P7-03)
```
receipt_no     str(30)   UQ
student_id     → students   IX
paid_on        date      IX
amount         money
method         enum(cash, bank, hawala, mobile_money)
reference      str(100)?
note           str(255)?
received_by    → users   IX
status         enum(valid, void)   IX
void_reason    str(500)?
voided_by      → users?
voided_at      datetime?
```

### payment_allocations (P7-03)
```
payment_id   → payments (CASCADE)   IX
invoice_id   → invoices             IX
amount       money
UQ(payment_id, invoice_id)
```

## Expenses and payroll

### expense_categories (P7-05)
```
name        str(100)   UQ
is_active   bool       default true
```

### expenses (P7-05)
```
expense_date   date   IX
category_id    → expense_categories   IX
amount         money
payee          str(150)?
description    str(500)
reference      str(100)?
status         enum(valid, void)
void_reason    str(500)?
voided_by      → users?
created_by     → users
```

### staff_advances (P7-06)
```
staff_id         → staff   IX
advance_date     date
amount           money
settled_amount   money   default 0
note             str(255)?
created_by       → users
```

### payroll_runs (P7-06)
```
period_year      int
period_month     int
status           enum(draft, finalized, paid)
finalized_by     → users?
finalized_at     datetime?
paid_on          date?
payment_method   enum(cash, bank, hawala, mobile_money)?
UQ(period_year, period_month)
```

### payroll_items (P7-06)
```
payroll_run_id      → payroll_runs (CASCADE)   IX
staff_id            → staff   IX
base_salary         money
allowances          money   default 0
deductions          money   default 0
advance_deduction   money   default 0
net_amount          money
note                str(255)?
UQ(payroll_run_id, staff_id)
```

## Communication and system

### announcements (P8-03)
```
title          str(200)
body           text
audience       enum(all_staff, teachers)
published_at   datetime?
expires_at     datetime?
created_by     → users
```

### backups (P9-03) — `created_at` only
```
file_name    str(255)       the archive in BACKUP_DIR (also kept for a failed attempt)
size_bytes   bigint         0 when failed
created_by   → users?       SET NULL; null = scheduled (the `backup` command)
status       enum(ok, failed)
message      str(500)?      why it failed
IX(created_at)
```
Rows are kept after retention deletes their archive; the API reports `available: false`.

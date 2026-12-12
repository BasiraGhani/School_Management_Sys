# Security review

Review of the backend API and the single-page app, done for task P9-02 on 2026-12-08 (main at
`db81d3c` plus the P9-02 changes). It covers every router for **permission** (who may call
it), **scope** (which rows a teacher may reach) and **mass assignment** (fields a caller should
not be able to set), plus the cross-cutting controls of NFR-SEC-1…6. Findings are at the end,
each fixed in P9-02 or logged as a follow-up with a severity.

Severity: **High**: data of another role or school can be read or changed, or the server
taken over. **Medium**: a realistic attack with limited effect, or a control that is missing.
**Low**: defence in depth, or needs an unlikely precondition. **Info**: a deliberate choice,
recorded.

## 1. How the review was done

- The route table in §6 is generated from the running app with FastAPI's
  `iter_route_contexts` (the same walk as the guard test): each route's method, path, the
  permission its `require`/`require_any` dependency checks, and its request body model.
- Every request body model was listed with its fields and read for fields a caller should not
  set (ids of other owners, statuses, totals, `created_by`, roles); the services behind the
  risky ones were read.
- Each route a teacher can reach was matched against ARCHITECTURE.md §4.3.
- Uploads, downloads, spreadsheet import and export, token handling, error responses and
  logging were read in `core/` and the modules that use them.
- The built app was run under its Content Security Policy in headless Chrome, signed in as an
  admin, and taken through 49 screens (every menu entry, the detail pages, print pages, an
  open dialog, the Dari interface), recording CSP violations, console errors and exceptions.

## 2. Controls in place

| Area | Control | Where it is tested |
|---|---|---|
| Authentication | Every route needs a signed-in user except `/health`, `/auth/login`, `/auth/refresh`, `/settings/public`, `GET /settings/logo` | `tests/test_auth_guard.py` |
| Permissions | Every other route declares `require(...)`/`require_any(...)`; the role → permission map matches ARCHITECTURE.md §4.2 cell by cell | `tests/test_auth_guard.py`, `tests/core/test_permissions.py`, a "role without permission" test per endpoint |
| Teacher scope | Students (list, record, photo, roster), attendance, mark sheets and results are limited to the teacher's sections / (section, subject) pairs; 403 `out_of_scope` | an out-of-scope test per scoped endpoint |
| Mass assignment | Every request body (and every model nested in it, lists included) forbids unknown fields (`extra="forbid"`), so ids, statuses, totals, `created_by` and similar can only be set where a model declares them | `tests/test_request_models.py` |
| Passwords | Argon2id; minimum length, not the username; lockout after five failures (15 min) | `tests/auth/`, `tests/core/test_security.py` |
| Sign-in rate limit | Per IP and per username on `/auth/login`, per IP on `/auth/refresh`; 429 `rate_limited` with `Retry-After` | `tests/auth/test_rate_limit.py`, `tests/core/test_ratelimit.py` |
| Tokens | Access JWT HS256 (algorithm pinned on decode), memory only in the browser; refresh token in an `HttpOnly`, `SameSite=Lax` cookie, `Secure` in production, path `/api/v1/auth`, stored hashed, rotated, reuse revokes all | `tests/auth/` |
| Secrets in logs | Request log has no query string or body; audit records never hold passwords, tokens or file contents; PostgreSQL error details are stripped (D-075) | `tests/core/test_middleware.py`, audit tests, `tests/core/test_db.py` |
| Errors | Every error is the envelope; a 500 has no message or trace | `tests/core/test_errors.py` |
| SQL | ORM and `select()` only, no raw SQL in application code | code review |
| Uploads | Type decided by content (magic bytes), size limits (photos 2 MB, documents 5 MB, imports 5 MB and 2,000 rows); photos re-encoded as JPEG (drops EXIF and anything appended), with a pixel limit against decompression bombs; files stored outside any web root, served only through authenticated endpoints with `nosniff` | `tests/documents/`, `tests/core/test_storage.py`, `tests/student_io/` |
| Text shown back | Certificate and announcement bodies are plain text rendered as text; templates expand in one pass | `tests/certificates/`, `tests/announcements/` |
| Spreadsheets | Exported cells are never formulas (see F-1) | `tests/core/test_spreadsheet.py` |
| HTTP headers (API) | `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; …`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy` and `-Resource-Policy: same-origin`; HSTS in production | `tests/core/test_security_headers.py` |
| HTTP headers (SPA) | `frontend/security-headers.ts`: scripts only from the app, nothing from another host, no framing, no plugins; sent by `vite preview`, to be sent by the production proxy | `src/lib/securityHeaders.test.ts`, the browser run in §1 |
| CORS | Off unless `CORS_ORIGINS` is set; only exact origins (no wildcard or path), `https` only in production; credentials allowed only for those; methods and headers listed, not `*` | `tests/core/test_config.py`, `tests/core/test_security_headers.py` |
| Production start-up | Refuses a default, known or short (< 32 characters) `SECRET_KEY` and plain-HTTP origins; API docs and the OpenAPI schema are off; refresh cookie is `Secure` | `tests/core/test_config.py`, `tests/system/test_health.py`, `tests/auth/test_login.py` |
| Dependencies | `scripts/audit.sh` (CI job `audit`, also weekly): pip-audit over `uv.lock`, `npm audit --audit-level=high` | CI |

## 3. Router by router

Permissions are those of §6; the matrix is ARCHITECTURE.md §4.2. "Bodies" notes the fields that
matter for mass assignment; every body refuses unknown fields.

- **system**: `GET /health` is public and returns only status, version and environment.
- **auth**: login and refresh are public and rate-limited. `PATCH /auth/me` takes only full
  name, phone and language (no roles, no username, no active flag). `change-password` needs the
  current password.
- **users** (`users:manage`): roles are settable here only. The service refuses removing the
  admin role from, or deactivating, the last active admin (`last_admin`) and deactivating
  yourself. Password reset returns a temporary password once and revokes sessions.
- **audit** (`audit:read`): read only.
- **settings**: `GET /settings` for any signed-in user (school name, calendar, currency the UI
  needs); `PUT` and the logo and certificate templates need `settings:manage`. Public:
  `/settings/public` (school name, logo link, default language and calendar for the sign-in page) and the logo image.
- **academics, classes, subjects** (`academics:read` / `academics:manage`; closing and
  reopening a year also `settings:manage`): readable by every role including teachers, by the
  matrix (not "(own)"). Bodies hold names, dates and references only.
- **students, documents, student_io, enrollments**: reads accept `students:read` or
  `students:read_own`; the latter is scoped to the teacher's current sections and gets the
  reduced `StudentTeacherRead` (no tazkira numbers, no guardian occupation or address).
  Documents, guardians, siblings, history, import and export need `students:read` /
  `students:write`. Deleting a student needs `students:write` + `settings:manage`. `status` is
  changed only through `POST /students/{id}/status` (transition rules in the service), never
  through `PATCH`. `force` on enrollments (capacity, gender) needs `enrollment:manage`, which the
  route already requires.
- **staff, teaching** (`staff:read` / `staff:write`): `base_salary` is read and written only by
  holders of `staff:read_salary`; a registrar's `PATCH` that includes it is refused (403).
  Creating or unlinking a login for a staff member needs `users:manage`, so a registrar cannot
  give anyone a role. `GET /me/teaching` returns the caller's own assignments only.
- **timetable** (`timetable:read` / `timetable:manage`): section and staff timetables are
  readable by teachers by the matrix (not "(own)"); `GET /me/timetable` is the caller's own.
- **attendance** (`attendance:read` / `attendance:mark` / `attendance:manage`;
  `staff_attendance:manage`): scoped for teachers unless they hold `attendance:manage`.
  Teachers may change only the last few days (the edit window, 403 `edit_window_closed`);
  `force` (marking on a day off) works for managers only, a teacher's `force` is ignored.
- **exams, marks, results**: exam set-up `exams:manage`; mark sheets `marks:enter` or
  `marks:lock`, scoped to the teacher's (section, subject) pairs unless `marks:lock`; a
  teacher can enter marks only on a draft sheet of an open exam, and only for enrollments of
  that sheet. Lock and unlock `marks:lock`; results `results:read` (scoped) /
  `results:compute`; overrides need a reason and are audited.
- **fees, invoices, payments, expenses, payroll, finance**: `fees:setup`, `invoices:read` /
  `invoices:manage`, `payments:collect` / `payments:void`, `expenses:manage`,
  `payroll:manage`, `finance_reports:read`. No body carries a total, a paid amount, a status
  or a number: invoice totals and `paid_total` are computed, numbers come from
  `next_sequence`, allocations are checked against what is owed (`exceeds_outstanding`).
  Issued financial records are never edited or deleted; corrections are voids with a reason.
  An expense may be edited only by the user who entered it, on that day.
- **promotion** (`promotion:manage`: admin, registrar): copying the class structure and the
  year rollover. Every body field is a choice the user makes (target year, section mapping,
  per-student overrides); outcomes come from the stored results, and sections whose results
  are not final are refused unless overridden per section, which is audited.
- **dashboard, announcements/active**: any signed-in user; each dashboard block is built only
  for the permissions it needs; teacher-only announcements go only to teachers.
- **certificates** (`students:write`; templates `settings:manage`): unknown placeholders are
  refused; the rendered body is returned as plain text.

## 4. Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| F-1 | Medium | **Formula injection in XLSX exports.** openpyxl stores any string that starts with `=` as a formula, so a student name, note, payee or address typed as `=HYPERLINK(…)` or `=WEBSERVICE(…)` would run in Excel when an accountant or registrar opens an export (student list, outstanding, defaulters, collections, income and expense). | **Fixed in P9-02**: `core.spreadsheet.never_formulas` keeps such cells as text in every export (`workbook_bytes`); `tests/core/test_spreadsheet.py`. |
| F-2 | Medium | **No sign-in rate limit** (NFR-SEC-6): only the per-account lockout slowed guessing, and it did nothing against trying one password on many accounts. | **Fixed in P9-02**: limits per IP and per username, 429 `rate_limited`. |
| F-3 | Low | **CORS was wider than needed**: any method and any request header were allowed, and `CORS_ORIGINS` accepted `*`, paths or plain HTTP in production. | **Fixed in P9-02**: exact origins only, `https` in production, listed methods and headers. |
| F-4 | Low | **Production accepted a short `SECRET_KEY`** (any value not on the known-default list). | **Fixed in P9-02**: at least 32 characters in production. |
| F-5 | Low | **The app tripped its own CSP**: Zod probes `new Function` to choose a faster validator; under a policy without `'unsafe-eval'` the browser reports a violation on every form screen (harmless, but it hides real reports). | **Fixed in P9-02**: Zod runs `jitless` (`src/lib/zodConfig.ts`); the browser run shows no violations. |
| F-6 | Medium | **Per-IP limits behind a reverse proxy**: the API sees the proxy's address, so every client would share one per-IP budget (and the audit log records the proxy's IP) unless uvicorn trusts the proxy's `X-Forwarded-For`. | **Fixed in P9-04**: the backend image runs uvicorn with `--proxy-headers`; the API is reachable only from the compose network, behind Caddy, whose `X-Forwarded-For` it trusts (`FORWARDED_ALLOW_IPS`, default `*` because no other client can reach it). Checked: the audit log records the client's address, not the proxy's. |
| F-7 | Medium | **The SPA's headers depend on the server that serves it**: `vite preview` sends `frontend/security-headers.ts`, but in production the reverse proxy serves the files. | **Fixed in P9-04**: `frontend/Caddyfile` sends the same headers on the app's files, plus HSTS; `scripts/caddyfile.test.mjs` fails if they differ from `security-headers.ts`. The API keeps its own policy. |
| F-8 | Low | **Rate-limit counts live in the process**: a restart clears them, and several workers each keep their own (looser) counts. | **Accepted** (D-076): one installation runs one process; revisit if it runs several. |
| F-9 | Low | **A known username can be kept from signing in** by repeating wrong passwords (the per-username limit, like the existing lockout, locks the account for everyone). | **Accepted**: the standard trade-off of account lockout; the admin can still reset the password and the limit clears after the window. |
| F-10 | Low | **`/invoices/new` without `?student=` requests `/students/0`**, which returns 422 and shows in the browser console (the page itself correctly says no student was chosen). Not a security issue; found by the browser run. | **Fixed** (2026-12-09): the page no longer asks for a student when none is given (`useStudent(id, { enabled })`); `Fees.test.tsx` checks that nothing is requested. |
| F-11 | Info | The SPA's policy allows inline **styles** (`style-src 'unsafe-inline'`): Radix UI's scroll lock and sonner insert `<style>` elements at run time. Scripts remain `'self'` only, so this does not allow script injection. | Accepted. |
| F-12 | Info | The development server (`npm run dev`) runs without the SPA policy, because Vite's hot reload needs inline scripts. The interactive API docs (`/api/docs`, development only) get a looser policy allowing the CDN they load from. | Accepted. |

No High findings. No route was found without the permission the matrix gives it, no scoped
route without its scope check, and no body field that lets a caller set something the endpoint
should decide.

## 5. Keeping this true

- A new route is covered by the guard test (authentication), its per-endpoint permission test,
  and `tests/test_request_models.py` (unknown fields refused) without extra work; a scoped
  route needs its own out-of-scope test (ARCHITECTURE.md §13).
- A new export goes through `core.spreadsheet.workbook_bytes` (or calls `never_formulas`).
- A new third-party UI library is checked in the browser under the CSP before it is merged.
- Re-run this review when the deployment changes (P9-04) or a new role is added.

## 6. Route table

Generated from the app (202 routes). "signed-in" means any authenticated user; `a + b` means
both permissions, `a or b` either.

#### system

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/health` | public | — |

#### auth

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/auth/login` | public | LoginRequest |
| POST | `/auth/refresh` | public | — |
| POST | `/auth/logout` | signed-in | — |
| GET | `/auth/me` | signed-in | — |
| PATCH | `/auth/me` | signed-in | MeUpdate |
| POST | `/auth/change-password` | signed-in | ChangePasswordRequest |

#### users

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/users` | `users:manage` | — |
| POST | `/users` | `users:manage` | UserCreate |
| GET | `/users/{user_id}` | `users:manage` | — |
| PATCH | `/users/{user_id}` | `users:manage` | UserUpdate |
| POST | `/users/{user_id}/activate` | `users:manage` | — |
| POST | `/users/{user_id}/deactivate` | `users:manage` | — |
| POST | `/users/{user_id}/unlock` | `users:manage` | — |
| POST | `/users/{user_id}/reset-password` | `users:manage` | — |

#### audit

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/audit-logs` | `audit:read` | — |

#### settings

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/settings` | signed-in | — |
| GET | `/settings/public` | public | — |
| PUT | `/settings` | `settings:manage` | SchoolSettings |
| POST | `/settings/logo` | `settings:manage` | UploadFile |
| GET | `/settings/logo` | public | — |

#### academics

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/academic-years` | `academics:read` | — |
| POST | `/academic-years` | `academics:manage` | YearCreate |
| GET | `/academic-years/{year_id}` | `academics:read` | — |
| PATCH | `/academic-years/{year_id}` | `academics:manage` | YearUpdate |
| DELETE | `/academic-years/{year_id}` | `academics:manage` | — |
| POST | `/academic-years/{year_id}/set-current` | `academics:manage` | — |
| POST | `/academic-years/{year_id}/close` | `academics:manage` + `settings:manage` | — |
| POST | `/academic-years/{year_id}/reopen` | `academics:manage` + `settings:manage` | — |
| GET | `/academic-years/{year_id}/terms` | `academics:read` | — |
| POST | `/academic-years/{year_id}/terms` | `academics:manage` | TermCreate |
| GET | `/academic-years/{year_id}/terms/{term_id}` | `academics:read` | — |
| PATCH | `/academic-years/{year_id}/terms/{term_id}` | `academics:manage` | TermUpdate |
| DELETE | `/academic-years/{year_id}/terms/{term_id}` | `academics:manage` | — |

#### classes

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/grade-levels` | `academics:read` | — |
| POST | `/grade-levels` | `academics:manage` | GradeLevelCreate |
| GET | `/grade-levels/{grade_id}` | `academics:read` | — |
| PATCH | `/grade-levels/{grade_id}` | `academics:manage` | GradeLevelUpdate |
| DELETE | `/grade-levels/{grade_id}` | `academics:manage` | — |
| GET | `/shifts` | `academics:read` | — |
| POST | `/shifts` | `academics:manage` | ShiftCreate |
| GET | `/shifts/{shift_id}` | `academics:read` | — |
| PATCH | `/shifts/{shift_id}` | `academics:manage` | ShiftUpdate |
| DELETE | `/shifts/{shift_id}` | `academics:manage` | — |
| GET | `/sections` | `academics:read` | — |
| POST | `/sections` | `academics:manage` | SectionCreate |
| GET | `/sections/{section_id}` | `academics:read` | — |
| PATCH | `/sections/{section_id}` | `academics:manage` | SectionUpdate |
| DELETE | `/sections/{section_id}` | `academics:manage` | — |

#### subjects

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/subjects` | `academics:read` | — |
| POST | `/subjects` | `academics:manage` | SubjectCreate |
| GET | `/subjects/{subject_id}` | `academics:read` | — |
| PATCH | `/subjects/{subject_id}` | `academics:manage` | SubjectUpdate |
| POST | `/subjects/{subject_id}/activate` | `academics:manage` | — |
| POST | `/subjects/{subject_id}/deactivate` | `academics:manage` | — |
| DELETE | `/subjects/{subject_id}` | `academics:manage` | — |
| GET | `/grade-levels/{grade_id}/subjects` | `academics:read` | — |
| PUT | `/grade-levels/{grade_id}/subjects` | `academics:manage` | list |

#### student_io

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/students/import/template` | `students:read` | — |
| POST | `/students/import` | `students:write` | UploadFile |
| GET | `/students/export` | `students:read` | — |
| GET | `/students/list-report` | `students:read` | — |

#### students

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/students` | `students:read` or `students:read_own` | — |
| POST | `/students` | `students:write` | StudentCreate |
| GET | `/students/{student_id}` | `students:read` or `students:read_own` | — |
| PATCH | `/students/{student_id}` | `students:write` | StudentUpdate |
| POST | `/students/{student_id}/status` | `students:write` | StatusChange |
| DELETE | `/students/{student_id}` | `settings:manage` + `students:write` | — |
| GET | `/students/{student_id}/guardians` | `students:read` | — |
| POST | `/students/{student_id}/guardians` | `students:write` | GuardianLinkCreate |
| PATCH | `/students/{student_id}/guardians/{guardian_id}` | `students:write` | GuardianLinkUpdate |
| DELETE | `/students/{student_id}/guardians/{guardian_id}` | `students:write` | — |
| GET | `/students/{student_id}/siblings` | `students:read` | — |
| GET | `/guardians` | `students:read` | — |

#### documents

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/students/{student_id}/photo` | `students:write` | UploadFile |
| GET | `/students/{student_id}/photo` | `students:read` or `students:read_own` | — |
| DELETE | `/students/{student_id}/photo` | `students:write` | — |
| GET | `/students/{student_id}/documents` | `students:read` | — |
| POST | `/students/{student_id}/documents` | `students:write` | DocumentKind,UploadFile |
| GET | `/students/{student_id}/documents/{document_id}/download` | `students:read` | — |
| DELETE | `/students/{student_id}/documents/{document_id}` | `students:write` | — |

#### enrollments

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/enrollments` | `enrollment:manage` | EnrollmentCreate |
| POST | `/enrollments/bulk` | `enrollment:manage` | BulkEnroll |
| PATCH | `/enrollments/{enrollment_id}` | `enrollment:manage` | EnrollmentUpdate |
| POST | `/enrollments/{enrollment_id}/transfer` | `enrollment:manage` | Transfer |
| POST | `/enrollments/{enrollment_id}/withdraw` | `enrollment:manage` | Withdraw |
| GET | `/students/{student_id}/enrollments` | `students:read` | — |
| GET | `/sections/{section_id}/roster` | `students:read` or `students:read_own` | — |
| POST | `/sections/{section_id}/renumber` | `enrollment:manage` | Renumber |

#### staff

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/staff` | `staff:read` | — |
| POST | `/staff` | `staff:write` | StaffCreate |
| GET | `/staff/{staff_id}` | `staff:read` | — |
| PATCH | `/staff/{staff_id}` | `staff:write` | StaffUpdate |
| POST | `/staff/{staff_id}/status` | `staff:write` | StaffStatusChange |
| POST | `/staff/{staff_id}/photo` | `staff:write` | UploadFile |
| GET | `/staff/{staff_id}/photo` | `staff:read` | — |
| DELETE | `/staff/{staff_id}/photo` | `staff:write` | — |
| POST | `/staff/{staff_id}/user` | `users:manage` | StaffUserCreate |
| DELETE | `/staff/{staff_id}/user` | `users:manage` | — |

#### teaching

| Method | Path | Permission | Body |
|---|---|---|---|
| PUT | `/sections/{section_id}/class-teacher` | `academics:manage` | ClassTeacherSet |
| GET | `/sections/{section_id}/assignments` | `academics:read` | — |
| PUT | `/sections/{section_id}/assignments` | `academics:manage` | list |
| GET | `/me/teaching` | signed-in | — |

#### timetable

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/periods` | `timetable:read` | — |
| POST | `/periods` | `timetable:manage` | PeriodCreate |
| GET | `/periods/{period_id}` | `timetable:read` | — |
| PATCH | `/periods/{period_id}` | `timetable:manage` | PeriodUpdate |
| DELETE | `/periods/{period_id}` | `timetable:manage` | — |
| GET | `/sections/{section_id}/timetable` | `timetable:read` | — |
| PUT | `/sections/{section_id}/timetable` | `timetable:manage` | list |
| GET | `/staff/{staff_id}/timetable` | `timetable:read` | — |
| GET | `/me/timetable` | signed-in | — |

#### attendance

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/sections/{section_id}/attendance` | `attendance:read` | — |
| PUT | `/sections/{section_id}/attendance` | `attendance:mark` | AttendanceSave |
| GET | `/sections/{section_id}/attendance/register` | `attendance:read` | — |
| GET | `/students/{student_id}/attendance/summary` | `attendance:read` | — |
| GET | `/attendance/daily-summary` | `attendance:read` | — |
| GET | `/staff-attendance` | `staff_attendance:manage` | — |
| PUT | `/staff-attendance` | `staff_attendance:manage` | StaffAttendanceSave |
| GET | `/staff-attendance/register` | `staff_attendance:manage` | — |
| GET | `/staff/{staff_id}/attendance/summary` | `staff_attendance:manage` | — |

#### exams

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/exams` | `academics:read` | — |
| POST | `/exams` | `exams:manage` | ExamCreate |
| GET | `/exams/{exam_id}` | `academics:read` | — |
| PATCH | `/exams/{exam_id}` | `exams:manage` | ExamUpdate |
| DELETE | `/exams/{exam_id}` | `exams:manage` | — |
| POST | `/exams/{exam_id}/open` | `exams:manage` | — |
| POST | `/exams/{exam_id}/close` | `exams:manage` | — |
| POST | `/exams/{exam_id}/reopen` | `exams:manage` | ExamReopen |

#### marks

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/exams/{exam_id}/mark-sheets` | `marks:enter` or `marks:lock` | — |
| GET | `/mark-sheets/{sheet_id}` | `marks:enter` or `marks:lock` | — |
| PUT | `/mark-sheets/{sheet_id}/marks` | `marks:enter` or `marks:lock` | list |
| POST | `/mark-sheets/{sheet_id}/submit` | `marks:enter` or `marks:lock` | — |
| POST | `/mark-sheets/{sheet_id}/lock` | `marks:lock` | ? |
| POST | `/mark-sheets/{sheet_id}/unlock` | `marks:lock` | SheetUnlock |

#### results

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/sections/{section_id}/results/compute` | `results:compute` | — |
| GET | `/sections/{section_id}/results` | `results:read` | — |
| GET | `/enrollments/{enrollment_id}/result` | `results:read` | — |
| POST | `/sections/{section_id}/results/finalize` | `results:compute` | — |
| POST | `/sections/{section_id}/results/reopen` | `results:compute` | ? |
| POST | `/enrollments/{enrollment_id}/result/override` | `results:compute` | ResultOverride |
| POST | `/sections/{section_id}/results/apply-retake` | `results:compute` | — |

#### fees

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/fee-types` | `invoices:read` | — |
| POST | `/fee-types` | `fees:setup` | FeeTypeCreate |
| GET | `/fee-types/{fee_type_id}` | `invoices:read` | — |
| PATCH | `/fee-types/{fee_type_id}` | `fees:setup` | FeeTypeUpdate |
| DELETE | `/fee-types/{fee_type_id}` | `fees:setup` | — |
| GET | `/fee-plans` | `invoices:read` | — |
| PUT | `/fee-plans` | `fees:setup` | FeePlanSave |
| POST | `/fee-plans/copy` | `fees:setup` | FeePlanCopy |
| GET | `/enrollments/{enrollment_id}/discounts` | `invoices:read` | — |
| POST | `/enrollments/{enrollment_id}/discounts` | `fees:setup` | DiscountCreate |
| PATCH | `/discounts/{discount_id}` | `fees:setup` | DiscountUpdate |
| DELETE | `/discounts/{discount_id}` | `fees:setup` | — |

#### invoices

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/invoices/generate` | `invoices:manage` | Generate |
| POST | `/invoices/generate-ahead` | `invoices:manage` | GenerateAhead |
| POST | `/invoices` | `invoices:manage` | ManualInvoice |
| GET | `/invoices` | `invoices:read` | — |
| GET | `/invoices/{invoice_id}` | `invoices:read` | — |
| POST | `/invoices/{invoice_id}/void` | `invoices:manage` | InvoiceVoid |

#### payments

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/payments` | `payments:collect` | PaymentCreate |
| GET | `/payments` | `invoices:read` | — |
| GET | `/payments/{payment_id}` | `invoices:read` | — |
| POST | `/payments/{payment_id}/void` | `payments:void` | PaymentVoid |

#### expenses

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/expense-categories` | `expenses:manage` | — |
| POST | `/expense-categories` | `expenses:manage` | CategoryCreate |
| GET | `/expense-categories/{category_id}` | `expenses:manage` | — |
| PATCH | `/expense-categories/{category_id}` | `expenses:manage` | CategoryUpdate |
| DELETE | `/expense-categories/{category_id}` | `expenses:manage` | — |
| GET | `/expenses` | `expenses:manage` | — |
| POST | `/expenses` | `expenses:manage` | ExpenseCreate |
| GET | `/expenses/{expense_id}` | `expenses:manage` | — |
| PATCH | `/expenses/{expense_id}` | `expenses:manage` | ExpenseUpdate |
| POST | `/expenses/{expense_id}/void` | `expenses:manage` | ExpenseVoid |

#### payroll

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/staff/{staff_id}/advances` | `payroll:manage` | — |
| POST | `/staff/{staff_id}/advances` | `payroll:manage` | AdvanceCreate |
| GET | `/staff-advances` | `payroll:manage` | — |
| POST | `/payroll-runs` | `payroll:manage` | RunCreate |
| GET | `/payroll-runs` | `payroll:manage` | — |
| GET | `/payroll-runs/{run_id}` | `payroll:manage` | — |
| PATCH | `/payroll-runs/{run_id}/items/{item_id}` | `payroll:manage` | ItemUpdate |
| POST | `/payroll-runs/{run_id}/refresh` | `payroll:manage` | — |
| POST | `/payroll-runs/{run_id}/finalize` | `payroll:manage` | — |
| POST | `/payroll-runs/{run_id}/pay` | `payroll:manage` | RunPay |
| POST | `/payroll-runs/{run_id}/reopen` | `payroll:manage` | — |

#### finance

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/students/{student_id}/ledger` | `invoices:read` | — |
| GET | `/finance/outstanding` | `invoices:read` | — |
| GET | `/finance/outstanding/export` | `invoices:read` | — |
| GET | `/finance/defaulters` | `invoices:read` | — |
| GET | `/finance/defaulters/export` | `invoices:read` | — |
| GET | `/guardians/{guardian_id}/ledger-summary` | `invoices:read` | — |
| GET | `/finance/collections` | `finance_reports:read` | — |
| GET | `/finance/income-expense` | `finance_reports:read` | — |

#### dashboard

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/dashboard` | signed-in | — |

#### certificates

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/settings/certificate-templates` | `settings:manage` | — |
| PUT | `/settings/certificate-templates` | `settings:manage` | CertificateTemplates |
| POST | `/students/{student_id}/certificates` | `students:write` | CertificateIssue |

#### announcements

| Method | Path | Permission | Body |
|---|---|---|---|
| GET | `/announcements/active` | signed-in | — |
| GET | `/announcements` | `announcements:manage` | — |
| POST | `/announcements` | `announcements:manage` | AnnouncementCreate |
| GET | `/announcements/{announcement_id}` | `announcements:manage` | — |
| PATCH | `/announcements/{announcement_id}` | `announcements:manage` | AnnouncementUpdate |
| DELETE | `/announcements/{announcement_id}` | `announcements:manage` | — |

#### promotion

Added when P6-07 was merged after the review; same checks applied (permission from the
matrix, bodies refuse unknown fields, covered by the guard and request-model tests).

| Method | Path | Permission | Body |
|---|---|---|---|
| POST | `/academic-years/{year_id}/copy-structure` | `promotion:manage` | CopyStructure |
| POST | `/academic-years/{year_id}/rollover/preview` | `promotion:manage` | RolloverRequest |
| POST | `/academic-years/{year_id}/rollover/apply` | `promotion:manage` | RolloverApply |

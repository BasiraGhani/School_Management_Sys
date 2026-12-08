# TASKS — Sayeq Private School Management System

The backlog, in build order. One task = one branch = one pull request = one review.

**How to use this file**

- Work on exactly one task: the one you were assigned. Follow the task protocol in `CLAUDE.md` §7.
- A task may start only when every task under "Depends on" is ticked.
- When your work is ready for review, change `- [ ]` to `- [x]` on the task's status line and append the date, e.g. `- [x] Done 2026-12-10`.
- "Scope" says what to build. "Accept" is what the reviewer checks. Both are binding. Anything not listed is out of scope.
- "Refs" point to `docs/REQUIREMENTS.md` ids and `docs/ARCHITECTURE.md` (ARCH) sections. Table definitions are in `docs/DATA_MODEL.md`.
- Sizes: S ≈ a short session, M ≈ a full session, L ≈ a long session; if an L task grows, stop and propose a split.

**Applies to every task** (not repeated below): the hard rules and definition of done in `CLAUDE.md`; tests for success, validation failure, forbidden role and not found on each new endpoint; audit records on each mutation; all three languages for each new string; loading, empty and error states on each new screen.

## Progress

| Phase | Done / Total |
|---|---|
| 0 Foundation | 7 / 7 |
| 1 Authentication and users | 7 / 7 |
| 2 School setup | 6 / 6 |
| 3 Students | 6 / 6 |
| 4 Staff and timetable | 5 / 5 |
| 5 Attendance | 5 / 5 |
| 6 Exams and results | 7 / 7 |
| 7 Fees and finance | 10 / 10 |
| 8 Dashboard and reports | 3 / 3 |
| 9 Hardening and production | 6 / 6 |

Update the count for your phase when you tick a task.

---

# Phase 0 — Foundation

### P0-01 · Repository scaffold · S
- [x] Done 2026-12-03
- **Depends on:** none
- **Refs:** NFR-MNT-1, NFR-SEC-5
- **Scope**
  - Initialise git on `main`. Create `backend/`, `frontend/`, `scripts/` (with `.gitkeep`), keeping the existing `CLAUDE.md`, `TASKS.md`, `docs/`.
  - `.gitignore` (Python, Node, `*.db`, `*.sqlite*`, `uploads/`, `backups/`, `.env*` except `.env.example`), `.editorconfig`, `.gitattributes` (LF line endings).
  - Root `README.md`: what the project is, prerequisites, quick start placeholders for backend and frontend, links to the docs.
  - `backend/.env.example` and `frontend/.env.example` with commented placeholders.
- **Accept**
  - Layout matches `CLAUDE.md` §4.
  - No secrets, databases or generated files are tracked.
  - `README.md` names every prerequisite (Python, uv, Node, npm) with minimum versions.

### P0-02 · Backend skeleton · M
- [x] Done 2026-12-03
- **Depends on:** P0-01
- **Refs:** ARCH §2, §3; NFR-MNT-1
- **Scope**
  - `uv` project in `backend/` with FastAPI, uvicorn, pydantic-settings, pytest, httpx, ruff, mypy configured in `pyproject.toml`.
  - `app/main.py` with `create_app()`; API mounted at `/api/v1`; OpenAPI docs at `/api/docs` only when `ENV != "production"`.
  - `app/core/config.py`: `Settings` with `ENV`, `DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS`, `ACCESS_TOKEN_TTL_MINUTES`, `REFRESH_TOKEN_TTL_DAYS`, `UPLOAD_DIR`, `TIMEZONE`; startup fails in production if `SECRET_KEY` is missing or a known default.
  - `app/core/errors.py`: `AppError` and subclasses (`NotFound`, `Forbidden`, `Conflict`, `ValidationFailed`, `NotAuthenticated`); handlers that turn these, FastAPI validation errors and unhandled exceptions into the error envelope.
  - `app/core/clock.py`: `now_utc()`, `today()` in the configured time zone, overridable in tests.
  - `GET /api/v1/health` → `{ "status": "ok", "version": "…", "env": "…" }`.
  - Request-id middleware and structured request logging.
- **Accept**
  - Server starts; `/api/v1/health` returns 200.
  - Unknown route, a deliberately failing route and an invalid body each return the envelope with 404, 500 and 422; the 500 body contains no stack trace.
  - `ruff`, `mypy app` and `pytest` pass.

### P0-03 · Database layer and migrations · M
- [x] Done 2026-12-03
- **Depends on:** P0-02
- **Refs:** ARCH §2, §5, §13; NFR-PORT-1, NFR-MNT-3
- **Scope**
  - `app/core/db.py`: engine from `DATABASE_URL`, `SessionLocal`, `Base` with the naming convention, `TimestampMixin`, `get_db` implementing commit-on-success and rollback-on-error.
  - SQLite-only connection pragmas (`foreign_keys=ON`, `journal_mode=WAL`) behind a dialect check.
  - `app/core/types.py`: `UTCDateTime`; helper for string-backed enums.
  - Alembic set up to read `Settings`, with `render_as_batch` for SQLite and `compare_type=True`.
  - `sequences` table, first migration, and `app/core/sequences.py` `next_sequence(db, key) -> int`.
  - `app/core/pagination.py`: `Page[T]`, `PageParams` dependency, `paginate(db, stmt, params)`.
  - `tests/conftest.py`: database per test session, transaction rolled back per test, `client` fixture with `get_db` overridden, clock fixture.
- **Accept**
  - `alembic upgrade head` then `alembic downgrade base` succeed on an empty database; a test runs both.
  - A test fails when models and migrations differ (autogenerate produces no operations at head).
  - `UTCDateTime` rejects naive datetimes and returns aware UTC values from SQLite.
  - `next_sequence` returns 1, 2, 3 for a new key, and a rolled-back transaction does not consume a number.
  - Inserting a row with a dangling foreign key fails on SQLite.

### P0-04 · Frontend skeleton · M
- [x] Done 2026-12-03
- **Depends on:** P0-01
- **Refs:** ARCH §7; NFR-OFF-1, NFR-UX-1
- **Scope**
  - Vite + React + TypeScript (strict) in `frontend/`, `@/` path alias, ESLint, Prettier, Vitest with jsdom and React Testing Library.
  - Tailwind and shadcn/ui initialised following their current docs; base components added: button, input, label, select, dialog, dropdown-menu, table, tabs, toast, card, badge, skeleton.
  - React Router with an app shell (collapsible sidebar, top bar, content area) that works from 360 px wide upward; placeholder Dashboard and Not Found pages.
  - A bundled font covering Latin, Dari and Pashto glyphs, loaded from the repository.
  - Scripts: `dev`, `build`, `test`, `lint`, `typecheck`.
- **Accept**
  - `npm run dev` shows the shell; `lint`, `typecheck`, `test`, `build` pass, with at least one component test.
  - The built `dist/` contains no reference to an external host (a test or script greps for `http://` and `https://` in built HTML and CSS).

### P0-05 · Internationalisation, RTL and calendar utilities · L
- [x] Done 2026-12-03
- **Depends on:** P0-04
- **Refs:** FR-I18N-1…5; ARCH §6, §7
- **Scope**
  - i18next with `en`, `fa`, `ps`; namespaces `common` and `errors`; language switcher in the top bar; choice remembered; `<html lang dir>` kept in sync.
  - `src/lib/calendar`: `toJalali`, `fromJalali`, `monthName(month, lang)`, `formatDate(iso, { calendar, lang })` with the month names in ARCH §6.
  - `src/lib/format.ts`: `formatNumber`, `formatMoney(amount, { symbol, lang })`.
  - `src/lib/text.ts`: `normalizeDigits`, `normalizeSearchText`.
  - `<DateField>`: date input for Jalali or Gregorian mode (day / month / year selects or a picker), value is always an ISO Gregorian string; works with React Hook Form.
  - `<NumberInput>`: accepts Persian and Arabic digits and emits a number.
  - `npm run check:rtl` and `npm run check:i18n` scripts.
  - Convert the shell from P0-04 to translated strings and logical utilities.
- **Accept**
  - Switching to Dari or Pashto mirrors sidebar, top bar and text alignment with no physical-direction classes left (`check:rtl` passes).
  - Unit tests: 1405-01-01 ↔ 2026-03-21, 1403-12-30 ↔ 2025-03-20, round trip for every day of one leap and one normal year, month names in all three languages, digit and letter normalisation.
  - `<DateField>` in Jalali mode refuses 1404-12-30 (not a leap year) and accepts 1403-12-30.
  - `check:i18n` fails when a key is removed from one language (demonstrated by a test of the script).

### P0-06 · API client, generated types and query layer · M
- [x] Done 2026-12-03
- **Depends on:** P0-02, P0-05
- **Refs:** ARCH §3, §7
- **Scope**
  - Backend CLI `export-openapi` writing the schema to a file.
  - `npm run gen:api` producing `src/types/api.d.ts` with openapi-typescript.
  - `src/lib/api/client.ts`: typed request helper (base URL, JSON, `credentials: "include"`, optional bearer token hook, envelope parsing into an `ApiError` with `code`, `status`, `details`).
  - TanStack Query provider with sensible defaults (no retry on 4xx).
  - Global handling: unexpected errors raise a toast translated from `errors:<code>` with a fallback.
  - Vite dev proxy for `/api`.
  - Footer shows backend version from `/health` via a query hook.
- **Accept**
  - With both servers running, the footer shows the backend version; with the backend stopped, a translated error state shows.
  - `ApiError` unit tests cover envelope, non-JSON and network failures.
  - `api.d.ts` is generated, committed and used by the health hook with no hand-written response type.

### P0-07 · Continuous integration · S
- [x] Done 2026-12-03
- **Depends on:** P0-03, P0-06
- **Refs:** NFR-MNT-1
- **Scope**
  - GitHub Actions workflow on pull requests and `main`: backend job (uv sync, ruff check, ruff format check, mypy, pytest with coverage report) and frontend job (npm ci, lint, typecheck, test, build, check:rtl, check:i18n).
  - A step that regenerates `api.d.ts` and fails if it differs from the committed file.
  - Pull request template containing the handoff report headings from `CLAUDE.md` §9.
- **Accept**
  - Workflow file is valid and both jobs pass on the task's own pull request (or, with no remote, the same commands pass locally through one script `scripts/ci.sh`).
  - Dependency caches are configured for uv and npm.

---

# Phase 1 — Authentication and users

### P1-01 · User model, password hashing, admin bootstrap · M
- [x] Done 2026-12-03
- **Depends on:** P0-03
- **Refs:** FR-AUTH-1, FR-USR-1; NFR-SEC-1; DATA_MODEL users, user_roles
- **Scope**
  - `modules/users/models.py`: `User`, `UserRole`; migration.
  - `core/security.py`: `hash_password`, `verify_password` (Argon2id via pwdlib), `validate_password_policy` (at least 8 characters, not equal to the username).
  - `core/permissions.py`: `Role` enum only (the matrix comes in P1-03).
  - CLI `create-admin --username --full-name` prompting for the password (or reading `ADMIN_PASSWORD`); refuses to create a duplicate.
  - `tests/factories.py` with a user factory.
- **Accept**
  - Usernames are stored lower-case and unique regardless of case.
  - Hashes verify, differ for equal passwords, and plaintext is never stored or logged.
  - `create-admin` creates an active admin with `must_change_password = false`; running it again for the same username exits with a clear message and changes nothing.

### P1-02 · Authentication API · L
- [x] Done 2026-12-03
- **Depends on:** P1-01
- **Refs:** FR-AUTH-1…4; NFR-SEC-1; ARCH §4.1; DATA_MODEL refresh_tokens
- **Scope**
  - `refresh_tokens` model and migration; JWT helpers in `core/security.py`.
  - `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `PATCH /auth/me` (full name, phone, preferred language), `POST /auth/change-password`.
  - `get_current_user` dependency; `must_change_password` gate as in ARCH §4.1.
  - Lockout: 5 consecutive failures lock for 15 minutes; success resets the counter.
  - `/auth/me` returns user, roles and (empty for now) permissions.
- **Accept**
  - Wrong username and wrong password give the same 401 `invalid_credentials`; inactive users cannot sign in; locked accounts get 401 `account_locked`.
  - Refresh rotates the cookie; the old refresh token is rejected, and reusing it revokes all of that user's tokens.
  - Logout revokes the token and clears the cookie; expired or tampered access tokens give 401.
  - Changing password requires the current password, enforces the policy, clears `must_change_password` and revokes other sessions.
  - Cookie attributes match ARCH §4.1 (asserted in tests, `Secure` only in production settings).

### P1-03 · Role-based permissions · M
- [x] Done 2026-12-03
- **Depends on:** P1-02
- **Refs:** FR-AUTH-5; NFR-SEC-2; ARCH §4.2, §4.4
- **Scope**
  - `core/permissions.py`: every permission constant and `ROLE_PERMISSIONS` exactly as the ARCH §4.2 table; `permissions_for(user)`; `require(*permissions)` dependency (user needs all listed) and `require_any(*permissions)`.
  - `/auth/me` now returns the user's permissions.
  - Guard test from ARCH §4.4.
- **Accept**
  - A parametrised test checks every cell of the matrix against `ROLE_PERMISSIONS`.
  - A user with two roles has the union of permissions.
  - Missing permission gives 403 `forbidden`; no token gives 401.
  - The guard test fails if a new unauthenticated route is added outside the allowlist (proved by a test that registers one on a throwaway app).

### P1-04 · User management API · M
- [x] Done 2026-12-03
- **Depends on:** P1-03
- **Refs:** FR-USR-1…4
- **Scope**
  - `GET /users` (search by username or name; filter by role, active), `POST /users`, `GET /users/{id}`, `PATCH /users/{id}` (name, email, phone, roles), `POST /users/{id}/activate`, `POST /users/{id}/deactivate`, `POST /users/{id}/reset-password`.
  - Create and reset return a generated temporary password once and set `must_change_password`.
  - Deactivating or resetting revokes the user's refresh tokens.
  - All require `users:manage`. No delete endpoint.
- **Accept**
  - The last active admin cannot be deactivated or lose the admin role (409); a user cannot deactivate themself.
  - Password hashes never appear in any response.
  - A deactivated user's existing access is refused on the next request.

### P1-05 · Audit log · M
- [x] Done 2026-12-03
- **Depends on:** P1-04
- **Refs:** FR-AUD-1…3; ARCH §12; DATA_MODEL audit_logs
- **Scope**
  - `audit_logs` model and migration; `core/audit.py` `record(...)` with a `diff(old, new, fields)` helper that drops secret fields.
  - Record login, failed login, logout, password change, and every user-management mutation from P1-04.
  - `GET /audit-logs` with filters: user, action, entity type, entity id, date range (`audit:read`).
- **Accept**
  - Each listed event produces exactly one record with the correct actor; a failed request leaves no record (rolled back with the transaction).
  - No password, hash or token value appears in `summary` or `changes` (test searches the serialised records).
  - There is no route that updates or deletes audit records.

### P1-06 · Frontend authentication · L
- [x] Done 2026-12-03
- **Depends on:** P1-03, P0-06
- **Refs:** FR-AUTH-1…5, FR-I18N-1; ARCH §7
- **Scope**
  - Login page (school name placeholder until P2-05), translated, with language switcher.
  - Auth provider: access token in memory, refresh on load, single-flight refresh and retry on 401, sign-out.
  - `RequireAuth` and `RequirePermission` route wrappers; `useCan(permission)`; forced change-password screen; "my profile" page (name, phone, language, change password).
  - Sidebar built from a navigation config filtered by permission; the user's saved language is applied after sign-in.
- **Accept**
  - Reloading the page keeps the user signed in without storing a token in browser storage.
  - Several requests failing with 401 at once trigger one refresh call (unit test).
  - A user who must change password can reach nothing else until they do.
  - Wrong credentials, locked account and server-down each show a distinct translated message.

### P1-07 · Shared CRUD components, users and audit screens · L
- [x] Done 2026-12-03
- **Depends on:** P1-05, P1-06
- **Refs:** FR-USR-1…4, FR-AUD-2; NFR-UX-3
- **Scope**
  - Shared components: `DataTable` (server pagination, sorting, debounced search, filters slot, row actions, loading / empty / error states), `FormField` wrappers for React Hook Form + Zod with translated messages and server field-error mapping, `ConfirmDialog`, `PageHeader`, toast helpers.
  - Users screen: list, create, edit roles, activate / deactivate, reset password (temporary password shown once with a copy button).
  - Audit log screen with filters and a detail drawer showing changes.
- **Accept**
  - `DataTable` and form components have tests for pagination, search debounce, empty and error states, and server error mapping.
  - Users and audit entries in the sidebar are visible only with the matching permission, and the routes are guarded too.
  - All of it reads correctly in RTL.

---

# Phase 2 — School setup

### P2-01 · School settings and calendar service · M
- [x] Done 2026-12-03
- **Depends on:** P1-05
- **Refs:** FR-SET-1…4; ARCH §6, §9; DATA_MODEL settings
- **Scope**
  - `settings` table; typed `SchoolSettings` model with defaults: profile fields, `default_language = "fa"`, `calendar = "jalali"`, `timezone = "Asia/Kabul"`, `currency_code = "AFN"`, `currency_symbol = "؋"`, `week_days_off = [6]`, assessment block (D-010 defaults), `attendance_edit_window_days = 2`, number formats, receipt footer.
  - `GET /settings` (any signed-in user), `GET /settings/public` (name, logo URL, default language, calendar; no auth), `PUT /settings` (`settings:manage`), `POST /settings/logo`, `GET /settings/logo` (no auth, so the login page can show it).
  - `core/storage.py` with `LocalStorage` (used here for the logo, reused in P3-03).
  - `core/calendar.py`: `to_jalali`, `from_jalali`, `month_range`, `period_of`; `clock.today()` reads the time zone from settings.
- **Accept**
  - Unknown keys and invalid values (bad time zone, pass mark above the maximum total) are rejected with field errors.
  - `month_range(1405, 1, "jalali")` is 2026-03-21 … 2026-04-20; month 12 of a leap and a normal year end on the right day; Gregorian mode is covered.
  - `/settings/public` exposes nothing beyond the four listed fields.
  - Logo upload rejects non-images and files over 2 MB.

### P2-02 · Academic years and terms API · M
- [x] Done 2026-12-03
- **Depends on:** P2-01
- **Refs:** FR-ACA-1, FR-ACA-2; DATA_MODEL academic_years, terms
- **Scope**
  - CRUD for `/academic-years` and nested `/academic-years/{id}/terms`; `POST /academic-years/{id}/set-current`; `POST /academic-years/{id}/close` and `/reopen` (admin only).
  - Helper `ensure_year_open(year)` raising 409 `year_closed`, for later modules.
  - Read with `academics:read`, write with `academics:manage`.
- **Accept**
  - End date after start date; years may not overlap; terms lie inside their year and do not overlap each other.
  - Exactly one year is current after any sequence of calls; a closed year cannot be made current.
  - Deleting a year or term with dependents returns 409 `has_dependents`.

### P2-03 · Grade levels, shifts and sections API · M
- [x] Done 2026-12-03
- **Depends on:** P2-02
- **Refs:** FR-ACA-3…5; DATA_MODEL grade_levels, shifts, sections
- **Scope**
  - CRUD for `/grade-levels`, `/shifts`, `/sections` (filter by year, grade, shift, gender). `sections.class_teacher_id` is added later in P4-02.
  - CLI `seed-reference`: grades 1–12 and two shifts, idempotent.
  - Section responses include grade and shift names and (from P3-02 on) the enrolled count.
- **Accept**
  - Duplicate section name within the same year and grade returns 409.
  - Sections cannot be created or edited in a closed year.
  - `seed-reference` run twice leaves 12 grades and 2 shifts.

### P2-04 · Subjects and curriculum API · S
- [x] Done 2026-12-03
- **Depends on:** P2-03
- **Refs:** FR-ACA-6, FR-ACA-7; DATA_MODEL subjects, grade_subjects
- **Scope**
  - CRUD for `/subjects` (deactivate instead of delete when referenced).
  - `GET /grade-levels/{id}/subjects` and `PUT /grade-levels/{id}/subjects` replacing the list: `[{ subject_id, sort_order, counts_in_total }]`.
- **Accept**
  - Subject codes are unique regardless of case.
  - The `PUT` is atomic, rejects duplicate and inactive subjects, and returns the list in `sort_order`.

### P2-05 · Frontend: settings, academic years and terms · M
- [x] Done 2026-12-03
- **Depends on:** P2-02, P1-07
- **Refs:** FR-SET-1…4, FR-ACA-1, FR-ACA-2, FR-ACA-8
- **Scope**
  - Settings screen in tabs: school profile and logo, localisation, assessment rules, numbering.
  - A settings provider: school name and logo in the shell and on the login page; calendar, currency and default language feed `formatDate`, `<DateField>` and `formatMoney` everywhere.
  - Academic years screen with terms, set-current, close and reopen.
  - Working-year selector in the top bar, defaulting to the current year, exposed through a `useWorkingYear()` hook.
- **Accept**
  - Changing the calendar setting changes every displayed date and date field without a rebuild.
  - The login page shows the configured school name, logo and default language before sign-in.
  - Closed years are visibly marked and their forms are read-only.

### P2-06 · Frontend: grades, sections, subjects, curriculum · M
- [x] Done 2026-12-03
- **Depends on:** P2-04, P2-05
- **Refs:** FR-ACA-3…7
- **Scope**
  - Grades and shifts screens; sections screen for the working year, grouped by grade; subjects screen.
  - Curriculum editor per grade: add and remove subjects, reorder, toggle "counts in total".
- **Accept**
  - Reordering works with keyboard as well as pointer and persists.
  - Sections follow the working-year selector.
  - Conflict responses (duplicate, has dependents) appear as translated messages next to the action that caused them.

---

# Phase 3 — Students

### P3-01 · Students and guardians API · L
- [x] Done 2026-12-03
- **Depends on:** P2-03
- **Refs:** FR-STU-1…4, FR-I18N-4; ARCH §6; DATA_MODEL students, guardians, student_guardians
- **Scope**
  - Models and migration; `core/text.py` (`normalize_digits`, `normalize_search_text`); `search_text` maintained by the service on every write.
  - Admission number from `next_sequence("admission")` in the configured format; an explicit number may be supplied on create when unique.
  - `GET /students` (`q`; filters: status, gender; sort by name or admission number), `POST /students` (may include guardians), `GET /students/{id}`, `PATCH /students/{id}`, `POST /students/{id}/status`, `DELETE /students/{id}` (admin, only with no dependents).
  - Guardians: `GET/POST /students/{id}/guardians`, `PATCH/DELETE /students/{id}/guardians/{guardian_id}`, `GET /guardians?phone=` to find an existing guardian to link, `GET /students/{id}/siblings`.
  - Read needs `students:read`; write needs `students:write`. Teacher access arrives in P4-02.
- **Accept**
  - A search for a name typed with `ي`/`ك` or digits typed as `۱۲۳` / `١٢٣` finds the record stored with `ی`/`ک` and `123`.
  - A student has exactly one primary guardian whenever they have any; changing the primary is atomic.
  - Linking an existing guardian to a second student makes each appear in the other's siblings.
  - Status changes require a date and reason and are audited; date of birth cannot be in the future.

### P3-02 · Enrollment API · L
- [x] Done 2026-12-03
- **Depends on:** P3-01
- **Refs:** FR-ENR-1…6; DATA_MODEL enrollments
- **Scope**
  - `POST /enrollments`, `POST /enrollments/bulk` (`section_id`, `student_ids`), `PATCH /enrollments/{id}` (roll number, enrolled date), `POST /enrollments/{id}/transfer`, `POST /enrollments/{id}/withdraw`, `GET /students/{id}/enrollments`.
  - `GET /sections/{id}/roster` ordered by roll number; `POST /sections/{id}/renumber` (by name or admission number).
  - `GET /students` gains filters `academic_year_id`, `grade_level_id`, `section_id`, and student responses gain the current enrollment.
  - Capacity check with `force` override; all write endpoints need `enrollment:manage`.
- **Accept**
  - A second enrollment for the same student and year returns 409; enrolling a non-active student or into a closed year returns 409.
  - A full section returns 409 `section_full` unless `force` is true; forcing is audited.
  - Transfer keeps the enrollment id and updates the section; a boys or girls section rejects a student of the other gender.
  - Withdraw sets enrollment and student status with date and reason.
  - Bulk enroll is all-or-nothing and reports per-student errors.

### P3-03 · Student photo and documents · M
- [x] Done 2026-12-03
- **Depends on:** P3-01
- **Refs:** FR-STU-5; NFR-SEC-3; ARCH §9; DATA_MODEL student_documents
- **Scope**
  - `POST/GET/DELETE /students/{id}/photo`; `GET/POST /students/{id}/documents`, `GET /students/{id}/documents/{doc_id}/download`, `DELETE …/{doc_id}`.
  - Content-type sniffing and size limits from ARCH §9; photos are re-encoded and resized to at most 600 px.
- **Accept**
  - A file with an image extension but non-image content is rejected.
  - Downloads require `students:read`; unauthenticated requests get 401; path traversal in names has no effect because stored names are generated.
  - Replacing a photo or deleting a document removes the old file from storage.

### P3-04 · Frontend: student list and admission form · L
- [x] Done 2026-12-03
- **Depends on:** P3-02, P2-06
- **Refs:** FR-STU-1…4, FR-ENR-1, FR-ENR-2
- **Scope**
  - Student list for the working year with search, filters (grade, section, status, gender), sortable columns, photo thumbnails.
  - Admission form in steps: student details → guardian (create, or find by phone and link) → enrollment (grade, section with free places shown) → review.
  - Edit student; change status dialog.
- **Accept**
  - Typing Persian digits into phone or search works.
  - A full section prompts for an explicit override instead of failing silently.
  - Leaving a half-filled form asks for confirmation; server validation errors land on the right step and field.

### P3-05 · Frontend: student profile · M
- [x] Done 2026-12-03
- **Depends on:** P3-03, P3-04
- **Refs:** FR-STU-2, FR-STU-5, FR-STU-7, FR-ENR-3…6
- **Scope**
  - Profile page with header (photo, name, admission number, class, status) and tabs: Details, Guardians and siblings, Enrollment history, Documents. Later phases add Attendance, Results and Fees tabs through a tab registry.
  - Photo upload with preview; document upload and download; transfer and withdraw actions.
  - Section roster page with renumber and a printable class list (`/print/roster/:sectionId`), the first use of `PrintLayout`.
- **Accept**
  - The printed roster fits A4, carries the school header from settings and prints correctly in Dari.
  - Sibling names link to their profiles.
  - Actions the user lacks permission for are absent, and their routes are guarded.

### P3-06 · Student import and export · L
- [x] Done 2026-12-03
- **Depends on:** P3-02
- **Refs:** FR-STU-6
- **Scope**
  - `GET /students/import/template` (XLSX with headers and an example row), `POST /students/import?dry_run=true|false` accepting XLSX or CSV (UTF-8), `GET /students/export` (XLSX of the current filters). Dependency: `openpyxl`.
  - Columns: student fields, primary guardian name / relation / phone, and optionally grade and section names for enrollment in the working year.
  - Dry run returns per-row errors and warnings (possible duplicate: same first name, father's name and date of birth). Commit is one transaction.
  - Frontend: import wizard (upload → preview with errors → confirm → summary) and an export button on the student list.
- **Accept**
  - A file with errors commits nothing and reports row numbers and field codes.
  - Dates are accepted as ISO Gregorian or as Jalali `YYYY/MM/DD` per a column chosen in the wizard; digits in any script are accepted.
  - 500 valid rows import in under 30 seconds.
  - The export opens in Excel with correct Dari text and right-to-left sheet direction.

---

# Phase 4 — Staff and timetable

### P4-01 · Staff API · M
- [x] Done 2026-12-04
- **Depends on:** P2-01
- **Refs:** FR-STF-1…4; DATA_MODEL staff
- **Scope**
  - Model and migration; staff number from `next_sequence("staff")`.
  - `GET /staff` (search; filter by type and status), `POST`, `GET /staff/{id}`, `PATCH`, `POST /staff/{id}/status`, photo endpoints reusing storage.
  - `POST /staff/{id}/user` creates a linked user with given roles (needs `users:manage`); `DELETE /staff/{id}/user` unlinks.
  - Two response models: with salary (`staff:read_salary`) and without.
- **Accept**
  - A caller without `staff:read_salary` never receives `base_salary`, in list or detail, and cannot set it.
  - A user account links to at most one staff record.
  - Setting status to `left` deactivates the linked user and is refused while the person is class teacher or has teaching assignments in the current year (409, once P4-02 exists; add that check there).

### P4-02 · Teaching assignments and teacher scope · L
- [x] Done 2026-12-04
- **Depends on:** P4-01, P3-02
- **Refs:** FR-TCH-1, FR-TCH-2, FR-AUTH-5; ARCH §4.3; DATA_MODEL teaching_assignments, sections
- **Scope**
  - Migration adding `sections.class_teacher_id`; `teaching_assignments` model.
  - `PUT /sections/{id}/class-teacher`; `GET /sections/{id}/assignments`; `PUT /sections/{id}/assignments` replacing `[{ subject_id, staff_id }]`.
  - `core/scope.py`: `teacher_section_ids(db, user, year)`, `teacher_sheet_pairs(db, user, year)`, `ensure_section_in_scope(...)`.
  - `GET /me/teaching` → the signed-in teacher's sections and subjects for a year.
  - Apply scope: `GET /students`, `GET /students/{id}`, photo download and `GET /sections/{id}/roster` accept `students:read_own`, restricted to the teacher's sections. Guardian phone is included; documents and tazkira number are not.
  - Add the `left` status check deferred from P4-01.
- **Accept**
  - Assigned subjects must be in the grade's curriculum and the staff member an active teacher.
  - A teacher sees only students of their sections; requesting another student returns 403 `out_of_scope`.
  - A user who is both teacher and registrar is not restricted.
  - A user with the teacher role but no staff link has an empty scope, not an error.

### P4-03 · Periods and timetable API · L
- [x] Done 2026-12-04
- **Depends on:** P4-02
- **Refs:** FR-TCH-3…5; DATA_MODEL periods, timetable_entries
- **Scope**
  - CRUD for `/periods` (per shift, ordered, breaks allowed).
  - `GET /sections/{id}/timetable`; `PUT /sections/{id}/timetable` replacing the grid `[{ day_of_week, period_id, subject_id }]`; the teacher is taken from the section's teaching assignment.
  - `GET /staff/{id}/timetable`, `GET /me/timetable`.
- **Accept**
  - Entries on a weekly day off, in a break period, for a subject outside the curriculum, or for a subject with no assigned teacher are rejected with a field-level reason.
  - A teacher clash returns 409 `timetable_conflict` listing day, period and the other section; nothing is saved.
  - Changing a teaching assignment updates that subject's timetable entries, or is refused with the clashes listed.
  - Period times within a shift may not overlap.

### P4-04 · Frontend: staff · M
- [x] Done 2026-12-04
- **Depends on:** P4-01, P1-07
- **Refs:** FR-STF-1…4
- **Scope**
  - Staff list with search and filters; create and edit form; profile page with photo; create or unlink user account; status change.
- **Accept**
  - Salary fields and columns appear only with `staff:read_salary`.
  - Creating a user account shows the temporary password once.

### P4-05 · Frontend: assignments and timetable · L
- [x] Done 2026-12-04
- **Depends on:** P4-03, P4-04, P3-05
- **Refs:** FR-TCH-1…5
- **Scope**
  - Per section: class-teacher picker and a subject → teacher assignment table.
  - Periods screen. Timetable grid editor (days × periods) choosing a subject per cell, showing the teacher, with clashes highlighted from the server response.
  - Read-only timetable for teachers ("My timetable") and per staff member; printable section and teacher timetables.
  - Teacher home shows "My classes" from `/me/teaching`.
- **Accept**
  - Day columns follow the configured week (Saturday first, days off hidden) and reverse correctly in RTL.
  - A clash names the other section and nothing is lost from the unsaved grid.
  - Timetables print on one A4 landscape page.

---

# Phase 5 — Attendance

### P5-01 · Student attendance API · L
- [x] Done 2026-12-04
- **Depends on:** P4-02
- **Refs:** FR-ATT-1, FR-ATT-2; DATA_MODEL attendance_sessions, student_attendance
- **Scope**
  - Models and migration.
  - `GET /sections/{id}/attendance?date=` → roster with each student's status, or `taken: false`.
  - `PUT /sections/{id}/attendance` with `{ date, records: [{ enrollment_id, status, note }] }`: creates or replaces the day for the section in one transaction.
  - Permissions: `attendance:mark` within teacher scope and edit window; `attendance:manage` for any section and date.
- **Accept**
  - Rejected: future dates, dates outside the academic year, weekly days off (unless `attendance:manage` and `force`), closed years, records for students not actively enrolled in the section on that date, and a submission that does not cover every active student (422 listing who is missing).
  - A teacher can save today and up to `attendance_edit_window_days` back, not earlier, and not for a section outside scope.
  - Saving twice for the same day updates rather than duplicates; the audit record states how many statuses changed.

### P5-02 · Attendance registers and summaries API · M
- [x] Done 2026-12-04
- **Depends on:** P5-01
- **Refs:** FR-ATT-3…5; ARCH §10
- **Scope**
  - `GET /sections/{id}/attendance/register?year=&month=` in the school calendar: days of the month × students with status codes and per-student totals.
  - `GET /students/{id}/attendance/summary?academic_year_id=`: counts per status per month, and absence percentage.
  - `GET /attendance/daily-summary?date=`: every section with taken / not taken and counts; teachers see only their sections.
  - Service function `absence_percent_x100(db, enrollment)` as defined in ARCH §10, for the results engine.
- **Accept**
  - A register for Jalali month 7 of 1405 covers exactly the Gregorian dates of that month.
  - A student who joined mid-month shows blanks before their enrollment date, and those days do not count in their percentage.
  - The register for a 45-student section executes a bounded number of queries (asserted), not one per student or day.

### P5-03 · Staff attendance API · S
- [x] Done 2026-12-04
- **Depends on:** P4-01, P2-01
- **Refs:** FR-ATT-6; DATA_MODEL staff_attendance
- **Scope**
  - `GET /staff-attendance?date=`, `PUT /staff-attendance` (`{ date, records }`), `GET /staff-attendance/register?year=&month=`, `GET /staff/{id}/attendance/summary`.
  - All need `staff_attendance:manage`.
- **Accept**
  - Only active staff are expected in a day's submission; staff with status `left` are excluded from that date onward.
  - Future dates are rejected; saving twice updates.

### P5-04 · Frontend: taking attendance and registers · L
- [x] Done 2026-12-04
- **Depends on:** P5-02, P4-05
- **Refs:** FR-ATT-1…5; NFR-UX-1, NFR-UX-2
- **Scope**
  - Take-attendance screen designed for phones first: section and date pickers limited by scope, everyone present by default, one tap to cycle or choose status, optional note, sticky save bar with counts.
  - Daily overview for office staff showing sections not yet marked.
  - Monthly register per section with print view; Attendance tab on the student profile.
- **Accept**
  - A 40-student section can be marked with one hand on a 360 px wide screen; unsaved changes are guarded.
  - Dates outside the teacher's edit window are read-only with an explanation.
  - The register prints on A4 landscape with Jalali day numbers and the month name in the UI language.

### P5-05 · Frontend: staff attendance · S
- [x] Done 2026-12-04
- **Depends on:** P5-03, P4-04
- **Refs:** FR-ATT-6
- **Scope**
  - Daily staff attendance screen, monthly register with print, summary on the staff profile.
- **Accept**
  - Same interaction pattern and components as student attendance; nothing duplicated that could be shared.

---

# Phase 6 — Exams and results

Confirm the assessment rules with the school before starting this phase (`docs/DECISIONS.md` D-010).

### P6-01 · Exams API · S
- [x] Done 2026-12-04
- **Depends on:** P2-04
- **Refs:** FR-EXM-1; DATA_MODEL exams; D-009
- **Scope**
  - CRUD for `/exams` within an academic year; `POST /exams/{id}/open`, `/close`, `/reopen`.
  - `max_marks` defaults from settings by kind (retake = midterm + final maximum). Needs `exams:manage`; read with `academics:read`.
- **Accept**
  - One exam per kind per year; `max_marks` cannot change once any mark exists.
  - Status moves only draft → open → closed, with reopen from closed limited to admins and audited.

### P6-02 · Mark sheets and marks entry API · L
- [x] Done 2026-12-04
- **Depends on:** P6-01, P4-02
- **Refs:** FR-EXM-2…4; NFR-DATA-2; ARCH §4.3; DATA_MODEL mark_sheets, marks
- **Scope**
  - `GET /exams/{id}/mark-sheets?section_id=` → one row per curriculum subject with status and entered / total counts (sheets are created on first access).
  - `GET /mark-sheets/{id}` → roster with marks; `PUT /mark-sheets/{id}/marks` bulk upsert `[{ enrollment_id, marks_obtained, is_absent }]`.
  - `POST /mark-sheets/{id}/submit`, `/lock`, `/unlock` (reason required).
  - Teachers (`marks:enter`) work only on sheets in scope and only while the sheet is draft; `marks:lock` holders may edit submitted sheets, lock and unlock.
- **Accept**
  - Marks outside 0…max, marks together with `is_absent`, students not in the section, and writes when the exam is not open or the sheet is locked are rejected.
  - Submit requires every active student to have marks or be absent, listing those missing.
  - Unlock without a reason is refused; lock and unlock are audited with the reason.
  - A teacher cannot read or write a sheet for a subject they do not teach.

### P6-03 · Results engine and API · L
- [x] Done 2026-12-05
- **Depends on:** P6-02, P5-02
- **Refs:** FR-RES-1…3, FR-RES-7; ARCH §10; DATA_MODEL annual_results, annual_result_subjects
- **Scope**
  - `modules/results/engine.py`: pure functions and data classes implementing ARCH §10. No database imports.
  - Service that loads inputs, runs the engine and stores the snapshot.
  - `POST /sections/{id}/results/compute`, `GET /sections/{id}/results`, `GET /enrollments/{id}/result`, `POST /sections/{id}/results/finalize`, `POST /sections/{id}/results/reopen` (admin), `POST /enrollments/{id}/result/override` (admin, reason).
- **Accept**
  - Engine unit tests, as a table of cases: all pass; one failed subject → conditional; one more than the limit → fail; absence over the limit → deprived even with full marks; exam absence counted as 0; subject not counting in total ignored; ties share a rank and the next rank is skipped; only passing students ranked; percentage rounding at .005; withdrawn students excluded; empty section.
  - Compute returns 409 `sheets_not_locked` with the list when any required sheet is not locked.
  - Recompute replaces the snapshot; after finalise, compute and mark-sheet unlock for that section are refused until an admin reopens.
  - Teachers read results only for their sections.

### P6-04 · Frontend: exams and marks entry · L
- [x] Done 2026-12-05
- **Depends on:** P6-02, P4-05
- **Refs:** FR-EXM-1…4; NFR-UX-1
- **Scope**
  - Exams screen (create, open, close). Mark-sheet overview per exam and section with status and progress per subject.
  - Marks grid: one row per student, mark input and absent toggle; Enter and arrow keys move between rows; Persian and Arabic digits accepted; values over the maximum flagged inline; explicit save, unsaved-changes guard, submit, and (with permission) lock and unlock with reason.
  - Teachers see only their sheets.
- **Accept**
  - A full class can be entered using the keyboard alone.
  - Locked and submitted sheets are read-only for teachers and say why.
  - The grid is usable at 360 px width.

### P6-05 · Frontend: results sheet and report cards · L
- [x] Done 2026-12-05
- **Depends on:** P6-03, P6-04, P3-05
- **Refs:** FR-RES-3…5, FR-RES-7; NFR-UX-2; ARCH §8
- **Scope**
  - Results screen per section: compute (showing which sheets block it), table of students × subjects with totals, percentage, rank, outcome; finalise, reopen, override dialogs.
  - Printable results sheet (A4 landscape) and report card (A4 portrait): school header, student details and photo, per-subject midterm / final / total, totals, percentage, rank, outcome, attendance summary, signature lines. Batch print for a section, one card per page.
  - Results tab on the student profile.
- **Accept**
  - Printed output is correct in all three languages, with no row split across pages.
  - Outcome and failed subjects are distinguishable without colour (text or icon as well).
  - Batch print of 45 cards renders without freezing the page.

### P6-06 · Retake exam and final outcome · M
- [x] Done 2026-12-05
- **Depends on:** P6-05
- **Refs:** FR-RES-6; ARCH §10
- **Scope**
  - Backend: retake mark sheets contain only conditional students and are offered only for subjects that at least one of them failed; marks accepted only for a student's failed subjects. `POST /sections/{id}/results/apply-retake` computes `final_outcome` and stores `retake_marks`.
  - Engine function for the retake rule with unit tests.
  - Frontend: retake entry in the marks screens; final outcome on the results sheet and report card.
- **Accept**
  - Requires finalised results and locked retake sheets.
  - A conditional student who passes every retaken subject becomes pass; any failure or absence → fail; pass, fail and deprived students are untouched.
  - Applying twice gives the same result.

### P6-07 · Promotion and year rollover · L
- [x] Done 2026-12-05
- **Depends on:** P6-06
- **Refs:** FR-PRO-1…4; NFR-REL-2
- **Scope**
  - `POST /academic-years/{id}/copy-structure` `{ target_year_id, include_assignments }`: copies sections (and optionally class teachers and teaching assignments) that do not already exist in the target.
  - `POST /academic-years/{id}/rollover/preview` `{ target_year_id }`: per section, each student's effective outcome and proposed action (promote, retain, graduate, none), with a suggested target section.
  - `POST /academic-years/{id}/rollover/apply` with section mapping and per-student overrides: one transaction creating target-year enrollments, marking source enrollments `completed`, and setting passing last-grade students to `graduated`.
  - Frontend wizard: choose target year → copy structure → review and adjust per section → apply → summary.
  - Needs `promotion:manage`.
- **Accept**
  - Sections whose results are not finalised are blocked unless explicitly overridden per section (audited).
  - Applying twice creates no duplicate enrollments; students already enrolled in the target year are reported as skipped.
  - Withdrawn students are ignored; conditional students without a final outcome are listed as unresolved and not moved.
  - Any failure rolls back the whole apply.

---

# Phase 7 — Fees and finance

### P7-01 · Fee types, fee plans, discounts API · M
- [x] Done 2026-12-05
- **Depends on:** P3-02
- **Refs:** FR-FEE-1…3; ARCH §11; DATA_MODEL fee_types, fee_plans, student_discounts
- **Scope**
  - CRUD `/fee-types` (deactivate when referenced); `seed-reference` adds Tuition (monthly), Admission (one-time), Transport (monthly), Books (annual), Exam (term).
  - `GET /fee-plans?academic_year_id=` as a grade × fee-type matrix; `PUT /fee-plans` bulk upsert; `POST /fee-plans/copy` from one year to another.
  - `GET/POST /enrollments/{id}/discounts`, `PATCH/DELETE /discounts/{id}`.
  - Write with `fees:setup`; read with `invoices:read`.
- **Accept**
  - Percent discounts are 1–100; fixed discounts are positive; `valid_to` is not before `valid_from`; the approver is recorded.
  - Fee-plan amounts are non-negative integers; copying skips cells that already exist in the target year.
  - Changing a plan or discount never alters invoices already issued (tested after P7-02 exists; leave the test marked for that task to enable).

### P7-02 · Invoices and batch generation API · L
- [x] Done 2026-12-05
- **Depends on:** P7-01
- **Refs:** FR-FEE-4…6; NFR-REL-2, NFR-DATA-1, NFR-DATA-2; ARCH §11; DATA_MODEL invoices, invoice_lines
- **Scope**
  - `modules/fees/calculator.py`: pure functions producing invoice lines from fee plans and discounts.
  - `POST /invoices/generate` `{ period_year, period_month, scope: all | grade_level_id | section_id | enrollment_id, due_date, dry_run }` → created, skipped, and per-student problems (for example no fee plan).
  - `POST /invoices/generate-ahead` `{ enrollment_id, periods: [{ year, month }], due_dates }` for prepayment.
  - `POST /invoices` (manual, lines by fee type with amounts defaulting from the plan), `GET /invoices` (filters: student, section, status, period, overdue), `GET /invoices/{id}`, `POST /invoices/{id}/void`.
  - Enable the test deferred from P7-01.
- **Accept**
  - Running generation twice for the same period and scope creates nothing the second time and reports everything as skipped.
  - Students withdrawn before the period's first day, or enrolled after its last, are not invoiced.
  - Calculator unit tests: percent rounding half-up, discount capped at the line amount, discount on one fee type versus all, validity dates, multiple discounts applied in a documented order.
  - An invoice with a payment allocation cannot be voided; a voided invoice frees its period for regeneration.
  - `dry_run` writes nothing, including sequence numbers.

### P7-03 · Payments, allocation, receipts API · L
- [x] Done 2026-12-06
- **Depends on:** P7-02
- **Refs:** FR-PAY-1…3; NFR-REL-2, NFR-DATA-1; ARCH §11; DATA_MODEL payments, payment_allocations
- **Scope**
  - `modules/fees/allocation.py`: pure function distributing an amount over open invoices, oldest due date first, or validating a manual allocation.
  - `POST /payments` `{ student_id, amount, paid_on, method, reference, note, allocations? }`; `GET /payments` (filters: student, date range, method, cashier, status); `GET /payments/{id}` (receipt data: school header fields, student, class, lines paid, balance after); `POST /payments/{id}/void` (`payments:void`, reason).
- **Accept**
  - Amount above the student's outstanding total → 409; manual allocations must sum to the amount and not exceed each invoice's balance.
  - After a payment, each touched invoice's `paid_total` and status are right; after a void they return to their previous values. Both run atomically (a forced failure mid-way leaves no trace).
  - Receipt numbers are unique, sequential and never reused after a void.
  - `paid_on` cannot be in the future; an accountant cannot void.
  - Allocation unit tests: exact, partial, across several invoices, equal due dates ordered by invoice id.

### P7-04 · Student ledger and outstanding reports API · M
- [x] Done 2026-12-06
- **Depends on:** P7-03
- **Refs:** FR-PAY-4, FR-PAY-5
- **Scope**
  - `GET /students/{id}/ledger`: chronological invoices and payments with running balance and totals; voided items shown, flagged and excluded from sums.
  - `GET /finance/outstanding?group_by=section|grade`: billed, paid, outstanding.
  - `GET /finance/defaulters?days_overdue=&section_id=&grade_level_id=`: students with overdue balance, oldest due date, primary guardian phone.
  - Family view: `GET /guardians/{id}/ledger-summary`, balances for each linked student.
- **Accept**
  - Ledger balance equals the sum of open invoice balances for that student in every test scenario, including after voids.
  - Defaulters uses `clock.today()` and excludes fully paid and voided invoices.
  - Report endpoints stay within a fixed query count for 50 sections.

### P7-05 · Expenses API · S
- [x] Done 2026-12-06
- **Depends on:** P1-05
- **Refs:** FR-EXP-1…3; DATA_MODEL expense_categories, expenses
- **Scope**
  - CRUD `/expense-categories` (deactivate when used); `GET/POST /expenses`, `GET /expenses/{id}`, `PATCH` allowed only on the day of entry by its creator, `POST /expenses/{id}/void`.
  - Filters: date range, category, status. Needs `expenses:manage`.
- **Accept**
  - Amount is positive; date not in the future; void needs a reason.
  - Editing after the entry day is refused, pointing to void and re-enter.

### P7-06 · Payroll API · L
- [x] Done 2026-12-07
- **Depends on:** P4-01
- **Refs:** FR-PRL-1…3; ARCH §11; DATA_MODEL staff_advances, payroll_runs, payroll_items
- **Scope**
  - `GET/POST /staff/{id}/advances`; `GET /staff-advances?outstanding=true`.
  - `POST /payroll-runs` `{ period_year, period_month }` creating items for staff active in that period with their current base salary and a suggested advance deduction; `GET /payroll-runs`, `GET /payroll-runs/{id}`; `PATCH /payroll-runs/{id}/items/{item_id}`; `POST /payroll-runs/{id}/refresh` (draft only: add newly active staff, drop staff who left); `POST …/finalize`; `POST …/pay`; `POST …/reopen` (admin, only before paid).
  - Needs `payroll:manage`.
- **Accept**
  - One run per period; net is never negative; advance deduction cannot exceed the staff member's outstanding advances.
  - Finalising settles advances by the deducted amounts; reopening reverses that exactly.
  - Finalised and paid runs reject item edits; base salary changes after a run is created do not change that run.

### P7-07 · Frontend: fee setup and invoice generation · L
- [x] Done 2026-12-07
- **Depends on:** P7-02, P3-05
- **Refs:** FR-FEE-1…6
- **Scope**
  - Fee types screen; fee-plan matrix editor (grades × fee types) for the working year with copy-from-year.
  - Discounts on the student profile (Fees tab, added here).
  - Generate invoices: choose period (month names from the school calendar), scope and due date → dry-run preview with counts and problems → confirm → summary.
  - Invoice list with filters; invoice detail; void dialog; manual invoice form.
- **Accept**
  - Matrix cells accept Persian digits and show formatted money.
  - The preview states clearly what will be created and skipped before anything is written.
  - Voided invoices stay visible, clearly marked.

### P7-08 · Frontend: collecting payments, receipts, ledger · L
- [x] Done 2026-12-08
- **Depends on:** P7-04, P7-07
- **Refs:** FR-PAY-1…5; NFR-UX-2; ARCH §8
- **Scope**
  - Collect-payment screen: find student (search or admission number) → open invoices and balance → amount with automatic allocation preview, optional manual allocation, "invoice ahead" shortcut → confirm → receipt.
  - Printable receipt (A5 and A4, two copies per A4 optional) with school header, receipt number, payer, lines, amount in digits, balance, cashier, footer text from settings.
  - Payments list with filters; void dialog (admin); student ledger in the Fees tab; outstanding and defaulters screens with print and XLSX export.
- **Accept**
  - The confirm button is disabled while a submission is in flight, and a repeated click cannot create a second payment.
  - A receipt can be reprinted from the payments list and a voided one prints with a clear "VOID" mark.
  - Cashier flow works by keyboard from search to print.

### P7-09 · Frontend: expenses and payroll · M
- [x] Done 2026-12-08
- **Depends on:** P7-06, P4-04
- **Refs:** FR-EXP-1…3, FR-PRL-1…4
- **Scope**
  - Expense categories and expenses screens (list, add, void).
  - Staff advances on the staff profile.
  - Payroll: create run, editable grid while draft, refresh, finalise, pay, reopen; printable payroll sheet with signature column and individual payslips.
- **Accept**
  - Net updates live as allowances and deductions are typed and matches the server on save.
  - Finalised runs are read-only; payslips print one per half A4 page.

### P7-10 · Finance reports · M
- [x] Done 2026-12-08
- **Depends on:** P7-08, P7-09
- **Refs:** FR-FIN-1…4; ARCH §11
- **Scope**
  - Backend: `GET /finance/collections` (date range; grouped by day, method, cashier, fee type), `GET /finance/income-expense?year=` (per school-calendar month: fee income, expenses by category, payroll paid, net), XLSX export for each (`format=xlsx`).
  - Frontend: reports screens with date-range and year pickers, tables, simple charts, print and export.
  - Needs `finance_reports:read`.
- **Accept**
  - Totals reconcile: collections for a range equal the sum of valid payments in that range; income − expense per month matches hand-computed fixtures.
  - Voided payments and expenses are excluded everywhere.
  - Charts have text alternatives (the table) and do not rely on colour alone.

---

# Phase 8 — Dashboard and reports

### P8-01 · Dashboards · M
- [x] Done 2026-12-08
- **Depends on:** P5-02, P6-03, P7-04
- **Refs:** FR-DSH-1
- **Scope**
  - `GET /dashboard` returning only the blocks the caller's permissions allow: enrollment (active students by grade and gender, staff count), attendance today (percent present, sections not marked), finance (billed, collected, outstanding for the current period; today's collections; recent payments), academics (open exams, sheets awaiting lock), teacher block (my sections, today's timetable, attendance not yet taken, sheets to submit).
  - Frontend dashboard assembling cards per block, with links into the relevant screens.
- **Accept**
  - A teacher's response contains no finance or school-wide data; an accountant's contains no marks data.
  - The endpoint stays within a fixed query budget and responds under 500 ms on the demo dataset.

### P8-02 · Lists, certificates and ID cards · L
- [x] Done 2026-12-08
- **Depends on:** P3-05, P2-05
- **Refs:** FR-RPT-1…3; NFR-UX-2; ARCH §8
- **Scope**
  - Reports hub listing every printable or exportable report the user may open.
  - Student list builder: choose columns and filters → print or XLSX.
  - Certificates: enrollment certificate and leaving / transfer letter, from templates stored in settings with placeholders (`{{student_name}}`, `{{father_name}}`, `{{grade}}`, `{{admission_no}}`, `{{date}}` …) editable by admins per language; issue number from a sequence; each issue audited.
  - ID cards: card layout with photo, name, father's name, class, admission number, year; batch print for a section, 8 per A4 page.
- **Accept**
  - Templates reject unknown placeholders on save; rendered values are escaped.
  - Certificates and cards print correctly in Dari and Pashto.
  - A missing photo shows a neutral placeholder, not a broken image.

### P8-03 · Announcements · S
- [x] Done 2026-12-08
- **Depends on:** P8-01
- **Refs:** FR-ANN-1; DATA_MODEL announcements
- **Scope**
  - CRUD `/announcements` (`announcements:manage`), `GET /announcements/active` for the caller's audience.
  - Management screen and a dashboard card.
- **Accept**
  - Unpublished and expired announcements are not returned by `/active`; teacher-only ones are hidden from non-teachers.
  - Body is plain text with line breaks, rendered escaped.

---

# Phase 9 — Hardening and production

### P9-01 · PostgreSQL support and data migration · L
- [x] Done 2026-12-08
- **Depends on:** P8-03
- **Refs:** NFR-PORT-1, NFR-PORT-2; ARCH §5
- **Scope**
  - Add `psycopg`; `docker-compose.dev.yml` with PostgreSQL; test configuration that runs the suite against `TEST_DATABASE_URL`.
  - CI matrix: SQLite and PostgreSQL.
  - Fix every dialect difference found (ordering of nulls, case sensitivity, sequence resets, batch-mode migrations, locking in `next_sequence`).
  - `scripts/sqlite_to_postgres.py`: copies all tables in dependency order through the ORM metadata, resets identity sequences, verifies row counts and control totals (sum of invoice totals, payments, marks).
  - `docs/POSTGRES_MIGRATION.md`.
- **Accept**
  - The whole suite passes on both databases in CI; `alembic upgrade head` works on empty PostgreSQL.
  - The script migrates the demo dataset with matching counts and totals, and inserting a new row afterwards gets a non-colliding id.
  - Two concurrent `next_sequence` calls on PostgreSQL never return the same number (test with two sessions).

### P9-02 · Security hardening · M
- [x] Done 2026-12-08
- **Depends on:** P9-01
- **Refs:** NFR-SEC-1…6
- **Scope**
  - Rate limit on `/auth/login` and `/auth/refresh` per IP and per username.
  - Security headers (CSP suitable for the bundled SPA, `X-Content-Type-Options`, `Referrer-Policy`, frame denial, HSTS in production); strict CORS from settings.
  - Production configuration checks at startup (secret key strength, `Secure` cookies, docs disabled).
  - Dependency audit (`pip-audit` or `uv` equivalent, `npm audit`) as a CI job that reports high-severity issues.
  - A written review in `docs/SECURITY_REVIEW.md` walking every router for permission, scope, and mass-assignment (fields a caller should not be able to set).
- **Accept**
  - Exceeding the login rate returns 429 with the envelope.
  - The app runs under the CSP with no violations in the browser console on every main screen.
  - Every issue found by the review is fixed in this task or logged as a follow-up with severity.

### P9-03 · Backup, restore and system page · M
- [x] Done 2026-12-08
- **Depends on:** P9-01
- **Refs:** FR-SYS-1, FR-SYS-2; NFR-REL-1; DATA_MODEL backups
- **Scope**
  - CLI `backup` producing one timestamped archive of the database (SQLite online backup API, or `pg_dump`) plus uploads; retention of the newest N; `restore` command with confirmation.
  - `POST /system/backups`, `GET /system/backups`, `GET /system/backups/{id}/download`, `GET /system/info` (version, database type and size, uploads size, last backup). All `system:manage`.
  - System screen for admins; `docs/BACKUP_RESTORE.md` including scheduling with cron and Windows Task Scheduler.
- **Accept**
  - A backup of the demo dataset restores into an empty environment and the app runs with identical counts.
  - A failed backup is recorded with status `failed` and a message, and shown on the system page.
  - Backup downloads are admin-only and audited.

### P9-04 · Deployment packaging and guide · L
- [x] Done 2026-12-08
- **Depends on:** P9-02, P9-03
- **Refs:** NFR-OFF-1, NFR-SEC-4; A8
- **Scope**
  - Production Dockerfiles (backend; frontend built and served by a reverse proxy) and `docker-compose.yml` with PostgreSQL, volumes for data, uploads and backups, health checks, and migrations run on start.
  - Reverse-proxy configuration for HTTPS, including a documented option for a LAN-only server with a locally trusted certificate.
  - `docs/DEPLOYMENT.md`: requirements, first install, creating the admin, upgrade procedure, offline installation from saved images, troubleshooting.
- **Accept**
  - A clean machine reaches a working login page by following the guide alone.
  - With the network cable unplugged after installation, every screen and printout still works.
  - An upgrade from the previous image keeps data and runs migrations.

### P9-05 · End-to-end smoke tests · M
- [x] Done 2026-12-08
- **Depends on:** P9-01
- **Refs:** NFR-MNT-2
- **Scope**
  - Playwright project with a seeded database, run in CI.
  - Flows: sign in and forced password change; admit and enroll a student; teacher takes attendance and cannot open another class; enter, submit and lock marks, compute results, open a report card; generate invoices, take a payment, open the receipt, void as admin; switch to Dari and check direction and a Jalali date.
- **Accept**
  - All flows pass headless in CI against the built frontend and real backend.
  - Failures attach a trace and screenshot as CI artefacts.

### P9-06 · Demo data, user manual, translation review · M
- [x] Done 2026-12-08
- **Depends on:** P9-05
- **Refs:** FR-SYS-3, FR-I18N-1
- **Scope**
  - CLI `seed-demo`: one academic year with 12 grades, about 24 sections, 600 students with guardians, 40 staff, timetable, two months of attendance, midterm marks, three months of invoices and payments, expenses and one payroll run. Deterministic from a seed value; refuses to run on a non-empty database unless forced.
  - `docs/USER_MANUAL.md` by role with step-by-step tasks, written so it can be translated.
  - A report (`docs/TRANSLATION_REVIEW.md`) listing every Dari and Pashto string flagged as uncertain during the project, for a native-speaker review.
- **Accept**
  - `seed-demo` completes in under two minutes and the resulting data passes every reconciliation check (ledger balances, result totals).
  - NFR-PERF-1 is measured on the demo dataset and the numbers recorded.
  - The manual covers every screen reachable from the sidebar.

---

# Backlog — not scheduled

Do not build these unless they are moved into a phase above.

- Parent and student portal (read-only attendance, results, fee balance)
- SMS or messaging notifications for absence, fees due and announcements
- Online or mobile-money payment integration
- Late fees and automatic reminders
- Second currency and credit balances
- Monthly tests and per-term report cards
- Library, transport routes, hostel, inventory
- Homework and learning content
- Biometric or card-based attendance
- Server-side PDF generation and emailed documents
- Custom roles editable by admins
- Multi-campus or multi-school deployment

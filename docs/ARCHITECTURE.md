# Architecture and Conventions

This document holds the conventions and domain rules that tasks rely on. `CLAUDE.md` has the short list of hard rules; this file has the detail.

---

## 1. Overview

```
Browser (React SPA, TypeScript)
   │  JSON over HTTP, /api/v1, access token in Authorization header,
   │  refresh token in httpOnly cookie
   ▼
FastAPI application
   routers → services → SQLAlchemy 2.0 ORM → SQLite now, PostgreSQL later
   local file storage for uploads
```

- Monorepo: `backend/`, `frontend/`, `docs/`, `scripts/`.
- In development Vite proxies `/api` to the backend. In production a reverse proxy serves the built frontend and forwards `/api`.
- One process, synchronous SQLAlchemy sessions. No background workers in v1; long operations are plain transactional requests.

## 2. Backend structure

```
backend/
  app/
    main.py              create_app(); `app` for uvicorn is built on first access, so importing main does not read the environment
    models.py            imports every module's models (used by Alembic and the migration test)
    cli.py               create-admin, seed-reference, seed-demo, export-openapi, backup
    core/
      config.py          Settings (pydantic-settings)
      deps.py            shared FastAPI dependencies (get_app_settings, …)
      logging.py         JSON-lines log formatter, configure_logging()
      middleware.py      request id (X-Request-ID) and one log line per request
      db.py              engine, SessionLocal, Base, mixins, get_db
      types.py           UTCDateTime, enum helpers
      errors.py          AppError hierarchy and handlers
      security.py        password hashing, JWT
      languages.py       Language enum (en, fa, ps)
      permissions.py     Role, Permission, ROLE_PERMISSIONS, require()
      scope.py           teacher row-scope helpers
      pagination.py      Page[T], paginate()
      sequences.py       next_sequence()
      audit.py           AuditLog, AuditAction, record(), diff(), snapshot()
      request_context.py client IP for the request (context variable set by the middleware)
      calendar.py        Jalali/Gregorian helpers
      clock.py           now_utc(), today() in school time zone
      storage.py         Storage protocol, LocalStorage
      files.py           detect_type() by content, size limits
      images.py          prepare_photo(): student and staff photos checked and re-encoded
      fields.py          shared request field types (names, phones, ID and running numbers, past dates)
      text.py            normalize_digits(), normalize_search_text()
    modules/
      <feature>/
        models.py  schemas.py  service.py  router.py
      academics/         academic years and terms; ensure_year_open()
      classes/           grade levels, shifts, sections; seed_reference()
      subjects/          subjects and each grade's curriculum
      system/            health check, system info, backups (backup.py: archive and restore)
  alembic/
  tests/
    conftest.py
    <feature>/test_*.py
```

Rules:

- **Routers** parse input, check permission, call one service function, return a response model. No queries in routers.
- **Services** hold all business logic. They take `db: Session` and the acting user, call `db.flush()` when they need ids, and never commit.
- **Unit of work**: `get_db` opens a session per request, commits when the request succeeds and rolls back on any exception — except an `AppError` raised with `keep_changes=True`, which commits first (used where the failure itself must be recorded: a failed sign-in counter, sessions revoked after token replay). A service call is therefore atomic with its audit record. Routers take the session as `db: DbSession` (from `core/db.py`), which ends the unit of work *before* the response is sent, so a failed commit becomes an error response. Sessions use `expire_on_commit=False`; load what the response needs inside the handler.
- **Engine**: each app owns its engine and session factory (`app.state.engine`, `app.state.session_factory`), built in `create_app()` from `DATABASE_URL`. The engine uses `hide_parameters=True` so bound values never appear in error messages or logs.
- **Lists**: `paginate(db, stmt, params).map(XRead.model_validate)` with `params: Pagination`; `paginate` refuses an unordered statement.
- **Schemas**: `XCreate`, `XUpdate` (all fields optional, `PATCH` semantics), `XRead`. Every route sets `response_model`.
- A module may import another module's service, never its router. Shared helpers go in `core/`.

## 3. API conventions

- Base path `/api/v1`. JSON keys are `snake_case`. Resource names are plural kebab-case (`/academic-years`).
- Verbs: `GET` list/read, `POST` create or action (`/payments/{id}/void`), `PATCH` partial update, `PUT` replace a whole collection (`/sections/{id}/attendance`), `DELETE` only where deletion is allowed.
- **Lists** accept `page` (default 1), `page_size` (default 25, max 100), `q`, `sort` (`field` or `-field`), plus named filters. Response:

  ```json
  { "items": [], "total": 0, "page": 1, "page_size": 25 }
  ```

  Every list has a deterministic order (the requested sort, then `id`). Services build it with `sort_order(sort, allowed_fields, default)` from `core/pagination.py`; an unknown field is 422 on `sort`. Text filters use `contains_pattern()` from `core/text.py` with `escape=LIKE_ESCAPE`, so `%` and `_` in a search are literal.
- **Dates** are `YYYY-MM-DD` Gregorian. **Datetimes** are ISO 8601 UTC with `Z`. **Money** and **marks** are integers.
- **Errors** always use this envelope:

  ```json
  { "error": { "code": "section_full", "message": "Section is at capacity.", "details": {} } }
  ```

  `code` is a stable snake_case identifier that the frontend translates; `message` is English for developers. Validation errors use code `validation_error` with `details.fields = [{ "field": "phone", "code": "too_short" }]`. An id in a request body that points to no row (e.g. `grade_level_id` on a new section) is such a field error with code `not_found`, not a 404, which is kept for the resource in the URL.

| HTTP | Used for | Example codes |
|---|---|---|
| 400 | Malformed request | `bad_request` |
| 401 | Not signed in, token expired | `not_authenticated`, `invalid_credentials`, `account_locked` |
| 403 | Signed in but not allowed | `forbidden`, `out_of_scope`, `password_change_required`, `edit_window_closed` |
| 404 | Missing resource | `not_found` |
| 405 | Wrong HTTP method for the route | `method_not_allowed` |
| 409 | Business rule conflict | `duplicate`, `section_full`, `year_closed`, `sheet_locked`, `has_dependents`, `timetable_conflict`, `last_admin`, `cannot_deactivate_self`, `date_overlap`, `year_is_current`, `terms_outside_year`, `primary_required`, `too_many`, `still_teaching`, `in_timetable`, `already_enrolled`, `student_not_active`, `gender_mismatch`, `enrollment_not_active`, `enrollment_rejected`, `invalid_transition`, `marks_exist`, `exam_not_open`, `sheet_submitted`, `sheets_not_locked`, `results_finalized`, `no_results`, `results_not_final`, `invoice_has_payments`, `exceeds_outstanding`, `payroll_locked` |
| 422 | Field validation | `validation_error` |
| 429 | Too many sign-in or refresh attempts (`Retry-After`) | `rate_limited` |

The frontend client adds three codes of its own when there is no envelope to read: `network_error` (status 0, no response), `server_unavailable` (5xx without an envelope, e.g. a proxy with the backend down) and `unexpected_response` (anything else it cannot read). Every code the UI may show has an `errors:<code>` translation; unknown codes fall back to `errors:unknown`.
| 500 | Unexpected server error (no details or stack trace in the body) | `internal_error` |

Every response carries an `X-Request-ID` header (a safe incoming value is reused), and the same id appears in the request's log line.

## 4. Authentication and authorisation

### 4.1 Tokens

- Sign-in returns an **access token**: JWT HS256, 15 minutes, claims `sub`, `roles`, `exp`, `iat`. The frontend keeps it in memory only.
- A **refresh token** is a random 256-bit value set as a cookie: `HttpOnly`, `SameSite=Lax`, `Secure` in production, path `/api/v1/auth`, 14 days. Only its SHA-256 hash is stored (`refresh_tokens`).
- `/auth/refresh` rotates: the old token is revoked (`revoked_reason = rotated`) and a new one issued. Presenting a *rotated* token again means it was copied: every token of that user is revoked (`reuse_detected`). A token revoked for another reason (logout, password change, deactivation) is simply refused, so a stale device cannot sign the user out of a session they just started.
- Changing or resetting a password revokes all of the user's refresh tokens.
- While `must_change_password` is true, every endpoint except `/auth/me`, `/auth/change-password`, `/auth/logout` returns 403 `password_change_required`. Endpoints take the user as `user: CurrentUser` (enforces this) or, for those three only, `CurrentUserAllowingPasswordChange` (`modules/auth/dependencies.py`).
- Sign-in: wrong username and wrong password give the same 401 `invalid_credentials` (an unknown username is still checked against a dummy hash, so timing matches). Five consecutive failures lock the account for 15 minutes (401 `account_locked`, with `details.locked_until`); success resets the counter. A user manager can lift a lockout at once (`POST /users/{id}/unlock`, the Users screen's **Unlock**; audited), and so can the server's operator with `python -m app.cli unlock-user --username …` (for a locked-out only admin). The sign-in message says so. The number of attempts left is not shown, because it would tell whether a username exists. Inactive users get `invalid_credentials`.
- Access-token expiry is checked against `clock.now_utc()`, not the system clock.
- Sign-in is rate-limited (NFR-SEC-6, `core/ratelimit.py`): `/auth/login` per client IP (`LOGIN_ATTEMPTS_PER_IP`, default 30) and per normalised username (`LOGIN_ATTEMPTS_PER_USERNAME`, 10), `/auth/refresh` per IP (`REFRESH_ATTEMPTS_PER_IP`, 120), each in a sliding `RATE_LIMIT_WINDOW_SECONDS` (300). Every attempt counts, successful or not; a refused one does not. Over the limit: 429 `rate_limited` with `details.retry_after` and a `Retry-After` header (seconds). Counts are kept in memory in the process.

### 4.1a HTTP security

- `SecurityHeadersMiddleware` (`core/middleware.py`) adds to every API response: `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'` (the interactive docs, development only, get a policy that lets them load), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy: same-origin`, and in production `Strict-Transport-Security`. Headers a route set itself are kept.
- The SPA's headers are defined once in `frontend/security-headers.ts` (CSP: everything from `'self'`; inline styles allowed for Radix UI and sonner; images also `data:`/`blob:`; no eval, so Zod runs `jitless`). `npm run preview` serves the build with them, and the production web server (`frontend/Caddyfile`) sends the same, checked by `scripts/caddyfile.test.mjs`.
- CORS is off unless `CORS_ORIGINS` is set (frontend and API normally share one origin). Origins must be exact (`scheme://host[:port]`), `https` in production; methods and request headers are listed, credentials allowed.
- With `ENV=production` the app refuses to start with a default, known or short (< 32 characters) `SECRET_KEY` or a plain-HTTP origin; API docs and the OpenAPI schema are off and the refresh cookie is `Secure`.
- Request bodies refuse unknown fields (`extra="forbid"` on every request model; `tests/test_request_models.py`). Exported spreadsheets never contain formulas (`core.spreadsheet.never_formulas`).
- `docs/SECURITY_REVIEW.md` is the route-by-route review and the list of findings.

### 4.2 Permissions

Permissions are strings checked with `Depends(require("students:write"))`. The role → permission map lives in code (`core/permissions.py`), not in the database.

| Permission | admin | registrar | accountant | teacher |
|---|:-:|:-:|:-:|:-:|
| `users:manage` | ✓ | | | |
| `audit:read` | ✓ | | | |
| `settings:manage` | ✓ | | | |
| `system:manage` | ✓ | | | |
| `academics:read` | ✓ | ✓ | ✓ | ✓ |
| `academics:manage` | ✓ | ✓ | | |
| `students:read` | ✓ | ✓ | ✓ | |
| `students:read_own` | ✓ | ✓ | ✓ | ✓ |
| `students:write` | ✓ | ✓ | | |
| `enrollment:manage` | ✓ | ✓ | | |
| `staff:read` | ✓ | ✓ | ✓ | |
| `staff:read_salary` | ✓ | | ✓ | |
| `staff:write` | ✓ | ✓ | | |
| `timetable:read` | ✓ | ✓ | | ✓ |
| `timetable:manage` | ✓ | ✓ | | |
| `attendance:read` | ✓ | ✓ | | ✓ (own) |
| `attendance:mark` | ✓ | ✓ | | ✓ (own) |
| `attendance:manage` | ✓ | ✓ | | |
| `staff_attendance:manage` | ✓ | ✓ | | |
| `exams:manage` | ✓ | | | |
| `marks:enter` | ✓ | | | ✓ (own) |
| `marks:lock` | ✓ | | | |
| `results:read` | ✓ | ✓ | | ✓ (own) |
| `results:compute` | ✓ | | | |
| `promotion:manage` | ✓ | ✓ | | |
| `fees:setup` | ✓ | | ✓ | |
| `invoices:read` | ✓ | ✓ | ✓ | |
| `invoices:manage` | ✓ | | ✓ | |
| `payments:collect` | ✓ | | ✓ | |
| `payments:void` | ✓ | | | |
| `expenses:manage` | ✓ | | ✓ | |
| `payroll:manage` | ✓ | | ✓ | |
| `finance_reports:read` | ✓ | | ✓ | |
| `reports:read` | ✓ | ✓ | ✓ | |
| `announcements:manage` | ✓ | ✓ | | |

A user with several roles has the union of their permissions.

In code: `Permission` and `ROLE_PERMISSIONS` in `core/permissions.py`; endpoints use `Depends(require(Permission.X, …))` (all needed) or `Depends(require_any(…))`. Both build on `CurrentUser`, so they also authenticate and apply the password-change gate. Missing permissions give 403 `forbidden` with `details.required`. Permissions are computed from the user's roles in the database on every request, not from the token's `roles` claim, so role changes apply immediately. `tests/core/test_permissions.py` parses the table above and checks every cell against the code: change both together.

### 4.3 Teacher scope

"(own)" means row-level restriction, enforced in services through `core/scope.py`:

- A teacher's **sections** are those where they are class teacher or have a teaching assignment, in the working academic year.
- A teacher's **mark sheets** are the (section, subject) pairs of their teaching assignments.
- Attendance marking is allowed for the teacher's sections.
- Users who also hold `attendance:manage`, `marks:lock` or `students:read` are not scoped for the corresponding data.

Scope violations return 403 `out_of_scope`. Every scoped endpoint has a test proving a teacher cannot reach another teacher's section.

Implementation (`core/scope.py`): a user is a teacher through `staff.user_id`; a user with no staff record has an empty scope, not an error. The year is the one the request names, else the current year. `is_scoped(user, unscoped_permission)` decides whether to restrict; `teacher_section_ids`, `teacher_sheet_pairs`, `ensure_section_in_scope` and `ensure_student_in_scope` (an active enrollment in one of the user's current-year sections) apply it. Scoped so far: `GET /students` (list), `GET /students/{id}`, `GET /students/{id}/photo` and `GET /sections/{id}/roster`, which accept `students:read_own`. Attendance (`GET`/`PUT /sections/{id}/attendance`, the section register, a student's summary and the daily summary) is scoped unless the user holds `attendance:manage`. Mark sheets (`/exams/{id}/mark-sheets`, `/mark-sheets/{id}…`) are scoped to the teacher's (section, subject) pairs unless the user holds `marks:lock`. Results (`GET /sections/{id}/results`, `GET /enrollments/{id}/result`) are scoped to the teacher's sections unless the user holds `students:read`. A teacher's student record (`StudentTeacherRead`) leaves out tazkira numbers (the student's and the guardians') and the guardians' occupation and address; documents, siblings, guardian lists and enrollment histories stay with `students:read`.

### 4.4 Guard test

A test walks `app.routes` and fails if any route outside an explicit allowlist (`/health`, `/auth/login`, `/auth/refresh`, `/settings/public`, `GET /settings/logo`) lacks an authentication dependency. It uses FastAPI's `iter_route_contexts`, which descends into included routers and reports each route's full path and effective dependencies (router-level ones included); the allowlist is per method. The interactive docs routes are skipped (they do not exist in production). See `tests/test_auth_guard.py`.

## 5. Database portability (SQLite and PostgreSQL)

- SQLAlchemy 2.0 typed ORM only (`Mapped[...]`, `mapped_column`, `select()`). No raw SQL in application code.
- Allowed column types: `Integer`, `BigInteger`, `String(n)`, `Text`, `Boolean`, `Date`, `Time`, `UTCDateTime`, `JSON`. Enumerations are Python `StrEnum` stored as strings (`Enum(..., native_enum=False)`).
- `UTCDateTime` is a `TypeDecorator` over `DateTime(timezone=True)` that rejects naive values and re-attaches UTC on read, because SQLite drops time-zone information.
- `Base.metadata` uses a naming convention so every constraint and index has a stable name:

  ```python
  {"ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s",
   "ck": "ck_%(table_name)s_%(constraint_name)s",
   "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
   "pk": "pk_%(table_name)s"}
  ```
- Foreign keys always state `ondelete` (default `RESTRICT`; `CASCADE` only for pure child rows such as invoice lines). Foreign-key columns are indexed.
- On SQLite connections: `PRAGMA foreign_keys=ON` and `journal_mode=WAL`, set in an engine event listener guarded by dialect. The same listener applies the SQLAlchemy recipe that takes transaction control away from pysqlite (`isolation_level=None` plus an explicit `BEGIN`), so SAVEPOINTs and transactional DDL work as they do on PostgreSQL.
- Alembic: `render_as_batch=True` for SQLite, `compare_type=True`. Autogenerate, then read and fix the migration by hand. Migrations never import application code: `alembic/env.py` renders `UTCDateTime` as `sa.DateTime(timezone=True)`. Boolean server defaults must be written as `sa.true()` / `sa.false()` (autogenerate on SQLite renders `text("1")`, which PostgreSQL rejects); check with `DATABASE_URL=postgresql://u:p@localhost/x uv run alembic upgrade head --sql`. Merged migrations are never edited. Every migration has a working `downgrade`.
- Nothing may depend on SQLite behaviour: loose typing, `rowid`, lax foreign keys, `AUTOINCREMENT` gaps, or its date functions. Date arithmetic happens in Python.
- Text search uses `ilike` on a normalised `search_text` column, not full-text extensions.
- Human-facing running numbers come from the `sequences` table through `next_sequence(db, key)`, which reads and increments inside the request transaction (`with_for_update()` so PostgreSQL locks the row). Services get a formatted number from `settings.service.next_number(db, kind)` (admission, staff, invoice, receipt): it applies the school's template, uses the current year in the school's calendar for `{year}` (a template with `{year}` counts from 1 again each year), and skips numbers already taken.
- `DATABASE_URL` selects the database. The PostgreSQL driver is `psycopg` (v3); `postgresql://` and `postgres://` URLs are turned into `postgresql+psycopg://` by `core.db.database_url` (used by the engine and by Alembic).
- `next_sequence` reads the locked counter with `populate_existing`, so a transaction that waited for the lock sees the value the previous one committed, not a copy its session already held. A test runs it from several sessions at once on PostgreSQL.
- The tests run on SQLite by default and on PostgreSQL when `TEST_DATABASE_URL` is set (its `public` schema is dropped and rebuilt, then the migrations run); the CI runs the backend job for both (a `postgres:17` service). Tests that need PostgreSQL itself live in `tests/postgres/` and are skipped on SQLite.
- Moving an installation: `scripts/sqlite_to_postgres.py` (logic in `app/dbcopy.py`), described in `docs/POSTGRES_MIGRATION.md`.

## 6. Calendar, time and localisation

- Storage is Gregorian `Date`. The school's calendar setting (`jalali` or `gregorian`) decides display, date entry and what "month" means for attendance registers, fee periods and payroll.
- Backend `core/calendar.py` (library: `jdatetime`): `to_jalali`, `from_jalali`, `month_range(year, month, calendar) -> (first_date, last_date)`, `period_of(date, calendar) -> (year, month)`.
- Frontend `src/lib/calendar` (library: `jalaali-js`): `toJalali`, `fromJalali`, `formatDate`, `monthName`, and a `<DateField>` component that shows the configured calendar and emits ISO Gregorian strings.
- `core/clock.py` gives `today()` in the school time zone (default `Asia/Kabul`). Never call `date.today()` or `datetime.now()` directly; tests inject the clock. The zone is the school setting `timezone`, applied at start-up and whenever settings are saved; until a school setting is saved, the server setting `TIMEZONE` is used (D-032).
- Jalali month names:

  | # | Dari | Pashto | English label |
  |---|---|---|---|
  | 1 | حمل | وری | Hamal |
  | 2 | ثور | غویی | Sawr |
  | 3 | جوزا | غبرګولی | Jawza |
  | 4 | سرطان | چنګاښ | Saratan |
  | 5 | اسد | زمری | Asad |
  | 6 | سنبله | وږی | Sunbula |
  | 7 | میزان | تله | Mizan |
  | 8 | عقرب | لړم | Aqrab |
  | 9 | قوس | لیندۍ | Qaws |
  | 10 | جدی | مرغومی | Jadi |
  | 11 | دلو | سلواغه | Dalw |
  | 12 | حوت | کب | Hoot |

- Reference conversions for tests: 1405-01-01 = 2026-03-21; 1403-12-30 = 2025-03-20 (1403 is a leap year).
- Week starts on Saturday. `day_of_week`: 0 = Saturday … 6 = Friday.
- Languages: `en`, `fa` (Dari, shown as "دری"), `ps` (Pashto, "پښتو"). `fa` and `ps` are RTL.
- Translation files: `src/i18n/locales/<lang>/<namespace>.json`, one namespace per feature plus `common` and `errors`. A test fails if any key exists in one language and not the others (`npm run check:i18n`, which also rejects empty values). A new namespace is registered in `src/i18n/index.ts`; keys are type-checked against the English files (`src/i18n/i18next.d.ts`).
- Language state: `src/i18n/languages.ts` lists the languages with their direction and Intl locale (`en`, `fa-AF`, `ps-AF`). The choice is stored under `sayeq.language` and mirrored onto `<html lang dir>`; components read it with `useLanguage()`. Until settings exist (P2-05) the default is `fa`.
- Text normalisation, same rules in backend `core/text.py` and frontend `src/lib/text.ts`: Persian digits ۰–۹ and Arabic digits ٠–٩ become 0–9; `ي` → `ی`; `ك` → `ک`; zero-width non-joiner removed for search; whitespace collapsed.
- User-entered data (names, addresses, subject names) is stored as typed, in one language. Only UI labels are translated.

## 7. Frontend structure

```
frontend/src/
  app/            providers, router (routes.tsx), layouts (AppShell), navigation config, app-level pages (NotFound)
  assets/fonts/   bundled woff2 fonts + OFL licence
  styles/         fonts.css (@font-face for "Sayeq Sans")
  components/ui/  shadcn/ui primitives (style radix-nova, rtl: true in components.json)
  components/     shared: DataTable (+ useTableState), FormField, DateField, NumberInput, LanguageSwitcher, ConfirmDialog, LeaveGuard, PageHeader, SchoolBrand, PrintLayout
  features/<feature>/
    api.ts        query and mutation hooks
    schemas.ts    zod form schemas
    components/   pages/
  i18n/           setup and locales
  lib/            api client, auth, calendar, text, format, permissions
  types/api.d.ts  generated from OpenAPI — never edited by hand
```

- shadcn/ui is set up with the Radix base and `rtl: true`, so components added with `npx shadcn add …` are generated with logical classes. Notifications use the `sonner` component (shadcn's `toast` is not offered for Radix). Class merging uses `cn` from the `cn` package, as the generated components do.
- The app shell (`app/layouts/AppShell.tsx`) puts the sidebar on the inline-start side; from `md` up it is always shown and collapsible to icons, below `md` it opens as an overlay. Sidebar entries come from `app/navigation.ts`.
- Server state lives in TanStack Query. Components never call `fetch`. Query keys are arrays starting with the feature name; mutations invalidate the affected keys.
- API types come from `npm run gen:api` (openapi-typescript against the backend's exported schema). When a backend task changes the API, regenerate in the same pull request.
- Requests go through `api.get/post/put/patch/delete(path, { path, query, body, signal })` from `src/lib/api/client.ts`. Paths, parameters, bodies and responses are typed from `paths` in `api.d.ts`, so a wrong path or field is a compile error. The client sends cookies (`credentials: "include"`), adds `Authorization: Bearer` from `setAccessTokenProvider` (P1-06), and throws `ApiError` (`status`, `code`, `message`, `details`, `fieldErrors`, `requestId`).
- Error handling: queries are not retried on 4xx; network and 5xx errors are retried twice. Unexpected errors (no response, 5xx, unreadable response, non-API errors) raise one translated toast from the global query and mutation caches. Expected errors (validation, conflict, forbidden, not found) are shown by the screen or form. A query or mutation with its own error UI sets `meta: { silentErrors: true }`. `errorMessage(error)` gives the translated text.
- Development: `npm run dev` proxies `/api` to `VITE_API_PROXY_TARGET` (default `http://localhost:8000`); the built app calls `VITE_API_BASE_URL` (default: same origin).
- Forms use React Hook Form with Zod. Server field errors from the 422 envelope are mapped back onto fields.
- Styling is Tailwind with shadcn/ui. Only logical utilities are allowed (`ms-`, `me-`, `ps-`, `pe-`, `start-`, `end-`, `text-start`, `text-end`). `npm run check:rtl` fails on physical ones (`ml-`, `mr-`, `pl-`, `pr-`, `left-`, `right-`, `text-left`, `text-right`, and also `border-l/r`, `rounded-l/r`, `float-`, `scroll-m/p l/r`, plus `margin-left`-style properties in `.css`). A line may opt out with a comment containing `rtl-ignore` and the reason.
- Direction-implying icons (chevrons, arrows) flip under RTL (`rtl:-scale-x-100`).
- Dates: `<DateField>` (day / month / year selects in the configured calendar, value an ISO Gregorian string or `null` while incomplete or impossible) and `formatDate(iso, { calendar, lang })` from `src/lib/calendar`. Numbers: `<NumberInput>` (whole numbers, Latin/Persian/Arabic digits, parser in `src/lib/number.ts`), `formatNumber` and `formatMoney` from `src/lib/format.ts`. Both inputs are controlled (`value`, `onChange`) and plug into React Hook Form through `<Controller>`.
- School settings: `SettingsProvider` (`src/app/providers`) reads `GET /settings/public` before sign-in and `GET /settings` after, and exposes them through `useSchoolSettings()` (`src/lib/settings/context.ts`). Components format through `useFormat()` (`src/lib/settings/useFormat.ts`: `date`, `dateTime`, `number`, `money`, `today`), which binds the UI language and the school's calendar, time zone and currency; `<DateField>` takes the school's calendar unless given one. Saving settings updates the cached query, so every date and field follows without a reload. The school's default language applies on a device where no language has been chosen yet. `<SchoolBrand>` shows the logo and name (the app title while no name is set).
- Files behind authentication (student and staff photos, documents) are fetched with `getBlob(url)` from `src/lib/api/client.ts`, which sends the access token like any request; a plain `<img src>` cannot. Photos are shown from a `data:` URL (`usePhotoUrl`), cached per versioned URL, and changed through `PhotoDialog`, which takes the upload and remove calls as props so students and staff share it.
- Forms with unsaved work use `<LeaveGuard when={dirty}>`: it asks before navigating away inside the app (React Router `useBlocker`) and before closing the tab. Navigate after a successful save from an effect, once the guard has let go.
- Student profile tabs come from `PROFILE_TABS` in `src/features/students/profileTabs.ts`: `{ id, permission?, Component }`; a later phase adds Attendance, Results or Fees by appending an entry (and its `profile.tabs.<id>` label). The selected tab is kept in `?tab=`.
- Working year (FR-ACA-8): `useWorkingYear()` (`src/features/academics/workingYear.ts`) gives the year that year-scoped screens show and `setWorkingYear(id)`. It defaults to the current year; a choice is remembered on the device (`sayeq.workingYear`) and ignored once that year no longer exists. The selector sits in the top bar.
- UI permission checks use `useCan("perm")`, fed from `/auth/me`.
- Session (`src/lib/auth/session.ts`): the access token is kept in module memory only. On load, `AuthProvider` calls `/auth/refresh` (the httpOnly cookie restores the session after a reload). On a 401 the API client asks the session for a new token once and retries the request; the refresh is single-flight, so simultaneous 401s share one `/auth/refresh`. Login, refresh and logout are never retried.
- Routes: `/login` is public; everything else is inside `<RequireAuth>`, which sends anonymous users to `/login` (and back afterwards) and a user who must change their password to `/change-password` until they do. `<RequirePermission permission=…>` guards a route; sidebar entries with a `permission` are hidden from users without it. The user's saved language is applied at sign-in and on reload, not on every token refresh.
- Lists: `<DataTable>` with `useTableState()`; the parent passes the query result (`useXxx(query)` with `placeholderData: keepPreviousData` and `meta: { silentErrors: true }`, since the table shows its own loading, empty and error states). Search is debounced (300 ms); changing search, sort or a filter returns to page 1. Row actions go in a menu per row; destructive ones ask first through `<ConfirmDialog>`, which shows a refusal (e.g. 409 `has_dependents`) inside the dialog, next to its button, translated by `errorMessage()` or the screen's own `describeError`. Success messages, and failures of actions without a dialog, use `notifySuccess()` / `notifyError()` (`src/lib/toast.ts`); the global "unexpected error" toast uses the same helper. Small reference lists (grades, shifts, a year's sections) are read whole, page by page, and shown without paging.
- Forms: React Hook Form with Zod schemas built inside the component (`useMemo` on `t`), so validation messages follow the UI language; `applyServerFieldErrors()` (`src/lib/forms.ts`) puts a 422's field errors, and a 409 `duplicate` naming a field, onto the form, translating server codes through `fieldErrorMessage()` (`common:validation.*`); other errors are shown above the form. `FormField` (`src/components/FormField.tsx`) wires label, control and error for screen readers.
- Fonts are bundled in the repository. The font must cover Dari and Pashto, including ټ ډ ړ ږ ښ ڼ ګ ې ۍ (for example Noto Sans Arabic). The family "Sayeq Sans" (`src/styles/fonts.css`) combines Noto Sans Arabic (Arabic script, Persian/Arabic digits, ؋, ZWNJ) and Noto Sans (Latin) by `unicode-range`. `npm run build` fails if built HTML or CSS references an external host.
- Browser storage is used only for language choice and UI preferences, wrapped in try/catch. Tokens are never stored there.

## 8. Printing

Printouts are HTML pages rendered by the frontend under `/print/...` routes inside `PrintLayout`, printed with the browser. No server-side PDF in v1.

- `@page` sizes: A4 portrait by default; A4 landscape for timetables and attendance registers (`<PrintLayout orientation="landscape">`, the named page `landscape` in `src/index.css`); the receipt prints on A5 (`.print-a5`, the named page `a5`), on A4, or twice on one A4 sheet (`/print/receipt/:id?paper=a5|a4|a4x2`).
- The header (school name, logo, address) comes from settings.
- Print pages follow the UI language and direction, hide all navigation, and avoid page breaks inside table rows and cards.
- `<PrintLayout title subtitle>` (`src/components/PrintLayout.tsx`) gives the A4 sheet, the school header from settings (logo, name, document header, address, phone), a "printed on" line, and a screen-only toolbar (Back, Print). Print routes live under `/print/...` outside the app shell, inside `RequireAuth` and the same permission guard as the screen they print. `@page` (A4 portrait, 12 mm margins) is in `src/index.css`. First use: the class list, `/print/roster/:sectionId`.
- Batch prints (report cards) put each item on its own page (`break-after-page`); ID cards (85.6 × 54 mm) go eight to an A4 page, two across and four down (`/print/id-cards/:sectionId`), with a neutral silhouette where a photo is missing or cannot be loaded; certificates print on A4 in their own language and direction (`/print/certificate`); payslips go two to an A4 page, each in a half-page box (`/print/payslips/:runId`). A page that is a stack of items, rather than one sheet, uses `PrintToolbar` and `SchoolHeader` (exported from `PrintLayout.tsx`) instead of `PrintLayout`, so each item carries its own school header; first use: report cards, `/print/report-cards/:sectionId`.

## 9. Files

- `Storage` protocol with `save`, `open`, `delete`; `LocalStorage` writes under `UPLOAD_DIR` using random file names in dated sub-folders (`YYYY/MM/<32 hex>.<ext>`). The original name is kept in the database only. Paths are checked to stay inside `UPLOAD_DIR`. The app's instance is `app.state.storage`, injected with `Depends(get_storage)`.
- Images: JPEG, PNG, WebP up to 2 MB. Documents: PDF, JPEG, PNG up to 5 MB. Type is checked by content sniffing (`core/files.py` `detect_type`), not by extension or the browser's content type; SVG is never accepted (it can carry scripts). Field-error codes: `required`, `file_too_large`, `unsupported_file_type`.
- Student photos are decoded and re-encoded as JPEG of at most 600 px on the longer side (`core/images.py`, library Pillow): turned upright from EXIF, transparency flattened onto white, metadata dropped; an image claiming more than 40 million pixels is refused before decoding. Documents are stored as uploaded. The original file name is cleaned (last path part, no control characters, at most 255 characters) and used only for display and the download's `Content-Disposition`.
- Spreadsheets: XLSX is read and written with `openpyxl` (`modules/student_io`); the shared writing helpers (`workbook_bytes`, `date_text`, `export_filename`, `xlsx_response`) are in `core/spreadsheet.py`, which the student export and the finance report exports (`/finance/outstanding/export`, `/finance/defaulters/export`) use. The student export takes `columns` (a chosen, ordered subset); `GET /students/list-report` returns the same rows and labels as JSON for printing. Imports accept XLSX (recognised by content) or UTF-8 CSV, at most 5 MB and 2,000 rows; a dry run reports per-row errors (`{row, field, code}`, rows counted as in the sheet, from 2) and warnings; a real import of a file with any error stores nothing (422, report in `details.report`). Exports are XLSX with labels in the requested language and a right-to-left sheet for Dari and Pashto.
- Files are downloaded through authenticated endpoints that apply the same permissions as the owning record (`private` caching, `nosniff`). The upload directory is never served statically. Replacing or deleting a photo or document deletes its file; deleting a student deletes their files.
- Backups (`modules/system/backup.py`, `docs/BACKUP_RESTORE.md`): one ZIP `sayeq-backup-YYYYMMDD-HHMMSS[-n].zip` (UTC) in `BACKUP_DIR` with `manifest.json` (format, app version, database kind, migration revision, rows per table, number of uploads), the database (`database.sqlite3` from SQLite's online backup API, or `database.pgdump` from `pg_dump --format=custom --schema=<the app's schema>` taken from an exported snapshot in the same REPEATABLE READ transaction that counted the rows) and `uploads/…`. The archive is written as a hidden `.partial` file and renamed when complete, so a failure leaves no archive. After a successful backup only the newest `BACKUP_KEEP` archives stay. `POST /system/backups` and the `backup` command record every attempt in `backups` (status `ok`, or `failed` with a message; the command's have no user) and audit it (`backup`); one backup runs at a time per process (409 `backup_running`). `GET /system/backups/{id}/download` serves only file names matching the archive pattern from `BACKUP_DIR` (404 `backup_file_missing` once pruned) and audits a `download`. `restore` (CLI only, confirmation or `--yes`) refuses an archive with unsafe member names, of another database kind or with a migration revision the code does not know; restores SQLite with the backup API and PostgreSQL with `pg_restore --clean --if-exists --single-transaction`; replaces the upload folder by extracting beside it and swapping; then compares every table's row count with the manifest. `pg_dump`/`pg_restore` (paths `PG_DUMP`/`PG_RESTORE`) get the connection through libpq environment variables, so the password is never on a command line.

## 10. Results rules

Inputs: the section's active enrollments, the grade's curriculum, locked midterm and final mark sheets, attendance, assessment settings.

For each student and each subject that counts toward the total:

- `subject_total = midterm_marks + final_marks`. An exam absence counts as 0 and is flagged.
- The subject is passed when `subject_total >= subject_pass_mark`.

Per student:

- `total` = sum of subject totals; `max_total` = number of counted subjects × (midterm_max + final_max).
- `percentage = total / max_total × 100`, rounded half-up to two decimals with `Decimal`, stored as an integer of hundredths.
- `absence_percent` = days absent ÷ days on which attendance was taken for the section while the student was enrolled.
- Outcome, in this order:
  1. `deprived` when `absence_percent > max_absence_percent`
  2. `pass` when no subject is failed
  3. `conditional` when failed subjects ≤ `max_failed_subjects_for_conditional`
  4. `fail` otherwise
- Rank: standard competition ranking (1, 1, 3) by `total` descending among students whose outcome is `pass`. Others are unranked.

Computation refuses to run (409 `sheets_not_locked`, listing them) unless every required mark sheet is locked. Results are stored as a snapshot (`annual_results`, `annual_result_subjects`) and can be recomputed until finalised.

Retake: a conditional student's retake mark (out of midterm_max + final_max) replaces the subject total for each failed subject. All passed → `final_outcome = pass`; otherwise `fail`. Ranks do not change. A retake sheet lists only the conditional students who failed its subject and is offered only for such subjects, once the section's results are final; `POST /sections/{id}/results/apply-retake` stores `retake_marks` and `final_outcome` (an absence or a missing mark is a fail) and leaves other students' results untouched (`engine.retake_outcome`).

The engine is a pure module (`modules/results/engine.py`) taking plain data classes and returning plain data classes, with no database access, so every rule is unit-tested directly.

## 11. Finance rules

- All amounts are non-negative integers in the school currency.
- **Invoice**: `total = Σ line.net_amount`; `line.net_amount = amount − discount_amount`. Percentage discounts round half-up to a whole unit and never exceed the line amount. When several discounts apply to a line, those for its fee type come before those for every fee type, percentages before fixed amounts, then by id; each takes from what is left of the line, so together they never exceed it.
- `paid_total = Σ valid allocations`. Status is stored and recomputed by the service in the same transaction: `unpaid` (0), `partial`, `paid` (= total), `void`.
- **Batch generation** for period (year, month): for each active enrollment in scope, one invoice containing every active monthly fee type with a fee plan for the student's grade. Idempotency key `batch_key = "M:{enrollment_id}:{year}:{month}"`, unique. Re-running reports created and skipped counts. Voiding an invoice clears its `batch_key` so it can be regenerated.
- **Payment**: amount > 0 and ≤ the student's total outstanding (no credit balances in v1; to prepay, generate the future invoices first). Allocation defaults to oldest due date first; the cashier may allocate by hand. Payment and allocations are written in one transaction.
- **Void payment**: `payments:void` only, reason required. Allocations are reversed, affected invoices recomputed, the receipt number is never reused.
- **Void invoice**: only when it has no valid allocations.
- Invoices, lines, payments and allocations are never updated after creation except for status, void fields and `paid_total`.
- Numbers: `INV-{year}-{seq:06d}`, `RCP-{year}-{seq:06d}`, where `year` is the period year in the school calendar and the prefix comes from settings.
- **Payroll**: one run per (year, month). `net = base_salary + allowances − deductions − advance_deduction`, never negative. Draft runs are editable; finalised runs are locked; paid runs record date and method. Finalising reduces the outstanding balance of the related salary advances. Advances are settled in the order they were recorded, oldest first, and a reopened run gives its deductions back newest first, which restores the balances exactly.
- **Income/expense report**: income = valid payments by payment date; expense = valid expenses by date plus paid payroll by payment date. Months are the school calendar's.
- **Collections by fee type**: within an invoice, valid allocations (in the order they were made) fill its lines in line order, each up to its net amount; a payment's share of each fee type is what its allocations filled, so the fee-type amounts add up to the payments exactly.

## 12. Audit

`audit.record(db, actor, action, entity_type, entity_id, summary, changes=None)` is called by services for every mutation. `changes` is `{field: [old, new]}` with secrets and file contents excluded.

- Build `changes` with `audit.diff(audit.snapshot(obj, FIELDS) before, … after)`. Secret fields (passwords, tokens, anything ending `_hash`, `_token`, `_secret`) are dropped at any depth by both `diff()` and `record()`; `must_change_password` and similar flags are kept.
- The record joins the request's transaction: a failed request leaves no record, except errors raised with `keep_changes=True` (failed sign-ins keep their `login_failed` record).
- A change that changes nothing (a PATCH with the same values, deactivating an inactive user) records nothing.
- `actor` is the signed-in user; `None` for the command line and for failed sign-ins with an unknown username. A failed sign-in for a known account is recorded with that account as actor (the account that was tried) and the reason in `summary`.
- `ip_address` comes from the request (`core/request_context.py`); behind a reverse proxy it is the proxy's address unless uvicorn trusts forwarded headers (P9-04). Actions are verbs: `create`, `update`, `delete`, `void`, `lock`, `unlock`, `override`, `login`, `login_failed`, `logout`, `password_change`, `generate`, `finalize`, `promote`, `import`, `backup`, `download` (a backup archive downloaded).

## 13. Testing strategy

- Backend tests run against a fresh SQLite database per test session (built by running the migrations) with a transaction rolled back per test. Fixtures in `tests/conftest.py`: `db_session` (the per-test session), `client` (app with `get_db` overridden to that session; commits become savepoint releases), `frozen_clock`, and `make_settings()` / `make_alembic_config()` helpers. From Phase 9 CI runs the same suite on PostgreSQL.
- Factories in `tests/factories.py` build users (one per role), years, sections, students, enrollments and so on. Tests do not depend on seed data.
- Each endpoint has at least: success, validation failure, permission denied for a role that lacks access, not found. Scoped endpoints also have an out-of-scope test.
- Rule engines (results, invoicing, allocation, promotion, payroll) are tested as units with tables of cases.
- A migration test upgrades an empty database to head, downgrades to base, and checks that models and migrations match.
- Frontend: Vitest and React Testing Library for shared components, form validation and logic in `lib/`.
- Demo data and reconciliation (P9-06): `app/demo.py` (`seed-demo`) builds a whole school year through the services, deterministic from a seed and a reference date (`DemoSize` scales it; tests use a small one); `--with-results` adds, as its last step so the rest is unchanged, the final exam's marks, every class's results computed and finalised, and next year in planning, for trying results, report cards and promotion; `app/reconcile.py` (`reconcile`, also run at the end of `seed-demo`) checks that stored totals agree with their rows: invoices against lines and allocations, payments fully allocated, per-student ledgers, marks within range and complete on locked sheets, result totals and percentages, payroll nets, and the finance reports against the tables. Performance (NFR-PERF-1) is measured with `scripts/measure_performance.py`; results in `docs/PERFORMANCE.md`.
- End-to-end (`frontend/e2e/`, Playwright, `npm run e2e`, CI job `e2e`): the built frontend (`vite preview`) against the real backend on a new SQLite database (`e2e/start-backend.sh`: migrations, `create-admin`, `seed-reference`). `e2e/global-setup.ts` seeds the rest through the API (English default, no weekly day off, a current year around today, grade 7 with sections A and B, a teacher of A, two students, a fee plan, an open midterm with locked marks and an open final) and writes `e2e/.data/seed.json` for the flows. Browsers start as a device where English was chosen. The flows run one after another in headless Chromium: the forced password change; admission with a guardian and enrollment; a teacher taking attendance and being refused another class; marks entered, submitted, locked, results computed and a report card; invoices generated, a payment and its receipt, voided by an admin; switching to Dari (right-to-left, Solar Hijri dates). They assert through the UI and, where the UI cannot show it, through the API. A failure keeps a trace and a screenshot (`test-results/`, uploaded by CI).

## 14. Deployment

Production runs as the Docker Compose stack in `docker-compose.yml` (`docs/DEPLOYMENT.md`):

- `web`: `frontend/Dockerfile` builds the app (`npm run build`, including the offline check) and serves `dist/` with Caddy (`frontend/Caddyfile`): HTTPS for `SITE_ADDRESS`, with `TLS_MODE` either `internal` (Caddy's local certificate authority, for a LAN with no internet; its root certificate is installed on the school's devices) or an e-mail address (Let's Encrypt); HTTP redirects to HTTPS; `/api/*` is proxied to `backend:8000`; any other path falls back to `index.html`; hashed `/assets/*` are cached for a year, everything else revalidated; the SPA's security headers and HSTS are added (API responses keep the backend's own).
- `backend`: `backend/Dockerfile` (Python slim on Debian trixie, dependencies from `uv.lock` with uv, `postgresql-client-17` for backups, non-root user 10001). `docker/entrypoint.sh serve` runs `alembic upgrade head` and then a single uvicorn process (one process: the rate limits and backup lock are in memory) with `--proxy-headers`. Volumes `/data/uploads` and `/data/backups`.
- `backup`: the same image running `scheduled-backup`, which runs `python -m app.cli backup` daily at `BACKUP_TIME` in `TIMEZONE`.
- `db`: `postgres:17.12`.
- `db`, `backend` and `backup` are only on an internal network (no route out); `web` is also on `edge`, which publishes ports 80/443. Settings come from `.env` (`.env.example`). Images are tagged `sayeq-backend:<SAYEQ_VERSION>` and `sayeq-web:<SAYEQ_VERSION>`; for an offline server they are moved with `docker save`/`docker load`.
- `scripts/deploy-smoke.sh` (CI job `deploy`) builds the images, starts a throwaway stack and checks the login page and headers over HTTPS, the first admin, sign-in with a `Secure` cookie, that the API has no internet route, and a backup.

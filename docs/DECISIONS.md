# Decisions Log

Short records of decisions that shape the build. The coding agent appends an entry whenever a task forces a choice not already covered here or in `ARCHITECTURE.md`, and lists it in the handoff report. Entries are never rewritten; a changed decision gets a new entry that names the one it replaces.

Format:

```
## D-NNN · Title · YYYY-MM-DD · task id
Decision: …
Why: …
Revisit when: …
```

---

## D-001 · One school per installation · 2026-12-03 · planning
Decision: No multi-tenancy. School identity is configuration.
Why: Simpler schema, simpler permissions, safer data isolation. Another school gets its own deployment and database.
Revisit when: A hosted offering for many schools is wanted.

## D-002 · Synchronous SQLAlchemy 2.0 with a per-request unit of work · 2026-12-03 · planning
Decision: Sync sessions; `get_db` commits on success and rolls back on error; services never commit.
Why: The workload is small and transactional. Sync code is easier to write, test and review, and behaves the same on SQLite and PostgreSQL.
Revisit when: Long-running jobs or high concurrency appear.

## D-003 · Money and marks are integers · 2026-12-03 · planning
Decision: Money is whole currency units in one currency per installation. Marks are whole numbers.
Why: SQLite has no exact decimal type. Integers are exact on both databases and match how Afghani amounts are used.
Revisit when: The school needs a second currency, sub-units, or half marks. The migration would be to minor units (×100).

## D-004 · Dates stored Gregorian, shown in the configured calendar · 2026-12-03 · planning
Decision: `Date` columns are Gregorian. Jalali conversion happens in `core/calendar.py` and `src/lib/calendar` only. Fee, payroll and register periods are (year, month) in the school calendar.
Why: Databases, libraries and exports all understand Gregorian dates; the calendar remains a setting.
Revisit when: Never expected.

## D-005 · Permissions defined in code · 2026-12-03 · planning
Decision: Four fixed roles with a static role → permission map. Users may hold several roles.
Why: Reviewable, testable, no admin UI needed for a matrix that rarely changes.
Revisit when: A school needs custom roles.

## D-006 · Printing through the browser · 2026-12-03 · planning
Decision: Receipts, report cards, registers and certificates are print-styled HTML routes. No server-side PDF.
Why: The browser shapes Dari and Pashto text correctly with bundled fonts and needs no system libraries on the server.
Revisit when: Documents must be generated without a user present (for example emailed).

## D-007 · Access token in memory, refresh token in an httpOnly cookie · 2026-12-03 · planning
Decision: As described in `ARCHITECTURE.md` §4.1, with rotation and server-side revocation.
Why: Keeps tokens away from scripts and lets an admin end sessions.
Revisit when: A mobile app or third-party API clients are added.

## D-008 · No credit balances · 2026-12-03 · planning
Decision: A payment cannot exceed what the student owes. To prepay, generate the future invoices first.
Why: Keeps the ledger simple and every receipt tied to invoices.
Revisit when: The school routinely takes deposits.

## D-009 · One midterm, one final and one retake exam per academic year · 2026-12-03 · planning
Decision: `exams` is unique on (academic year, kind).
Why: Matches the assumed assessment model (A5) and keeps result computation unambiguous.
Revisit when: The school runs monthly tests or per-term results that must appear on the report card.

## D-010 · Assessment defaults are placeholders · 2026-12-03 · planning
Decision: Defaults are midterm 40, final 60, pass mark 40, conditional up to 2 failed subjects, deprived above 25% absence, competition ranking among passing students. All are settings.
Why: Reasonable starting values so development can proceed.
Revisit when: Before Phase 6 starts. Confirm every value with the school (see `REQUIREMENTS.md` §7).

## D-011 · Minimum tool versions · 2026-12-03 · P0-01
Decision: README prerequisites are git 2.39, Python 3.12, uv 0.13, Node.js 26 (current LTS) and npm 11 (bundled with Node 26).
Why: Python 3.12 is fixed by `CLAUDE.md` §3; Node "current LTS" is 26 as of this date; the other minimums are the versions the project was first set up with, so nothing older has been tested.
Revisit when: A new Node.js LTS line starts, or a dependency raises its own minimum.

## D-012 · Backend is an installable package; version comes from pyproject.toml · 2026-12-03 · P0-02
Decision: `backend/pyproject.toml` uses the `uv_build` backend with `module-name = "app"` and `module-root = ""`, so `uv sync` installs `app` in editable mode. The version reported by `/health` and OpenAPI is read with `importlib.metadata.version("sayeq-backend")`.
Why: One place to bump the version; keeps the `backend/app/` layout from `CLAUDE.md` §4 instead of uv's default `src/` layout.
Revisit when: The backend is distributed in a way that does not install package metadata.

## D-013 · Structured logs as JSON lines with a request id · 2026-12-03 · P0-02
Decision: `app.*` loggers write JSON lines to stderr through a standard-library formatter (no logging dependency). A pure-ASGI middleware assigns `X-Request-ID` and logs one `request` event per request with method, path (without query string), status and duration.
Why: Machine-readable logs with no extra package; omitting the query string keeps anything sensitive in a URL out of the logs (CLAUDE.md rule 26). Pure ASGI rather than `BaseHTTPMiddleware` so streaming responses and errors pass through unchanged.
Revisit when: Logs need shipping to a central system with its own format.

## D-014 · The unit of work ends before the response is sent · 2026-12-03 · P0-03
Decision: Routers use `DbSession = Annotated[Session, Depends(get_db, scope="function")]`. Sessions are created with `expire_on_commit=False` and `autoflush=False`.
Why: With FastAPI's default dependency scope, the code after `yield` (the commit) runs after the response has been sent, so a commit failure would reach the client as a success while nothing was saved (demonstrated by `test_failed_commit_is_reported_as_an_error_not_a_success`). Ending first means the session is closed before serialisation, so loaded attributes must survive the commit. `autoflush=False` keeps flushes explicit (services call `db.flush()` when they need ids, ARCHITECTURE.md §2).
Revisit when: Responses need lazy loading after the handler returns (they should not; see CLAUDE.md rule 16).

## D-015 · Engine and session factory per app instance · 2026-12-03 · P0-03
Decision: `create_app(settings)` builds the engine and session factory and keeps them on `app.state`; there is no module-level `SessionLocal` bound at import. The engine is created with `hide_parameters=True`.
Why: Settings are injected per app (D-012 tests create apps with their own settings), so the database must follow the same settings rather than whatever was read at import. Hiding parameters keeps values such as password hashes and tokens out of error messages and logs (CLAUDE.md rule 26).
Revisit when: Code outside a request (CLI, scheduled backups) needs a session; it should build one from `Settings` with `create_db_engine` / `create_session_factory`, not add a global.

## D-016 · Frontend tooling and shadcn/ui setup · 2026-12-03 · P0-04
Decision: Vite `react-ts` template with ESLint (the template now defaults to Oxlint; `CLAUDE.md` §3 names ESLint) plus `eslint-config-prettier`, lint run with `--max-warnings=0`. shadcn/ui initialised with `--base radix --preset nova --rtl` (style `radix-nova`). Notifications use shadcn's `sonner` component because `toast` is offered only for Base UI projects; its `next-themes` dependency was removed and the theme defaults to light. The `@/` alias uses `paths` without `baseUrl` (deprecated in TypeScript 6).
Why: Radix is the long-standing shadcn base; `rtl: true` makes the CLI generate logical classes, which the RTL rules (CLAUDE.md rule 21) need. Sonner is shadcn's notification component for Radix.
Revisit when: A dark theme is added (restore a theme source for `Toaster`), or the team prefers Base UI.

## D-017 · Bundled font "Sayeq Sans" from Noto Sans Arabic + Noto Sans · 2026-12-03 · P0-04
Decision: The woff2 files are committed in `frontend/src/assets/fonts/` with the SIL OFL licence (Noto Sans Arabic, Arabic subset; Noto Sans, Latin subset; both variable weight 100–900, from Fontsource 5.3.0) and joined into one family by `unicode-range`.
Why: `ARCHITECTURE.md` §7 requires fonts in the repository covering Dari and Pashto. Coverage was checked with fontTools: every Pashto letter listed in §7 plus ځ څ, Dari letters, Persian and Arabic digits, ؋ and ZWNJ are in the Arabic file; Latin is in the Noto Sans file. Neither file alone covers both scripts.
Revisit when: Printouts need a bold/italic cut that the variable font renders poorly, or more Latin (latin-ext) characters are needed.

## D-018 · i18n wiring: bundled resources, typed keys, language on <html> · 2026-12-03 · P0-05
Decision: Translations are imported statically into the bundle (no HTTP backend, no language-detector package). The chosen language is stored in browser storage (`sayeq.language`, wrapped in try/catch) and, on every change, written to `<html lang dir>`; Radix gets the direction through shadcn's `DirectionProvider` and Sonner through its `dir` prop. Keys are type-checked against the English files. Until P2-05 reads the school's default language from settings, a first visit starts in Dari (`fa`), matching the settings default planned in P2-01. Dari and Pashto format with the `fa-AF` and `ps-AF` locales (Persian digits, Afghan Gregorian month names).
Why: Works offline (NFR-OFF-1), adds no dependency beyond i18next/react-i18next, and putting `dir` on `<html>` makes portals (menus, dialogs, toasts) mirror too.
Revisit when: Translation files become large enough to want lazy loading per namespace.

## D-019 · DateField as three selects; NumberInput for whole numbers only · 2026-12-03 · P0-05
Decision: `<DateField>` uses native day / month / year selects (not a calendar popup). Day options follow the chosen year and month, so an impossible date such as Jalali 1404-12-30 cannot be picked; if it arises because the day was chosen first, the field shows an error and reports `null`. `<NumberInput>` accepts whole numbers only (money and marks are integers, D-003), with Latin, Persian or Arabic digits and common grouping separators; text that is not a whole number stays visible, is marked `aria-invalid`, and reports `null`. Money is displayed with the symbol after the amount, separated by a no-break space.
Why: Native selects work well on phones (NFR-UX-1), need no picker library, and read correctly in RTL. Integers only matches every numeric field in the data model.
Revisit when: A field needs decimals (half marks, D-003), or users ask for a calendar popup.

## D-020 · API types: openapi-typescript with a TypeScript peer override · 2026-12-03 · P0-06
Decision: `npm run gen:api` runs the backend CLI (`export-openapi`, keys sorted for stable output) into `frontend/openapi.json` (git-ignored) and openapi-typescript 7.13 into `src/types/api.d.ts` (committed). openapi-typescript declares a peer dependency on TypeScript 5 and no release supports 6, so `package.json` has `overrides: { "openapi-typescript": { "typescript": "$typescript" } }`. The client derives request and response types from `paths` itself; no `openapi-fetch` dependency.
Why: The generator only uses TypeScript to print the declaration file; the output is checked by the project's TypeScript 6 like any other file, and probing showed wrong paths, methods and field types fail to compile. A small typed wrapper keeps the error envelope, token and cookie handling in one place.
Revisit when: openapi-typescript supports TypeScript 6 (drop the override), or the hand-written path typing becomes hard to maintain (consider `openapi-fetch`).

## D-021 · Client error codes and the "unexpected error" toast · 2026-12-03 · P0-06
Decision: Besides the server's codes, the client produces `network_error` (no response), `server_unavailable` (5xx without an envelope, e.g. Vite's 502 when the backend is down) and `unexpected_response`. Queries are not retried on 4xx. Only unexpected errors raise a global toast; expected ones (4xx with an envelope) are the screen's job; `meta.silentErrors` opts out. `app.main:app` is built lazily (PEP 562) so the CLI and tests can import the module without building an app from the environment.
Why: A form can map a 422 onto fields and a list can show "not found", but a dropped connection needs telling wherever the user is. The lazy app keeps `python -m app.cli export-openapi` working on a server whose environment would refuse to start the app (tested).
Revisit when: Offline queueing or a connection banner replaces per-error toasts.

## D-022 · Backend test client uses httpx2 instead of httpx · 2026-12-03 · P0-06
Decision: The dev dependency `httpx` is replaced by `httpx2` (Pydantic's successor to httpx), and `CLAUDE.md` §3 is updated. pytest turns `StarletteDeprecationWarning` into an error so a fallback to plain httpx fails the suite.
Why: Starlette's `TestClient` (used through FastAPI's) now prefers `httpx2` and warns that using `httpx` is deprecated. The application itself makes no HTTP calls, so only the tests are affected. httpx2 also brings `truststore` (system certificate store), which matters only for outgoing HTTPS.
Revisit when: The backend needs an HTTP client at runtime; use httpx2 there too.

## D-023 · CI layout and pinning · 2026-12-03 · P0-07
Decision: One workflow, two jobs (backend, frontend) on `ubuntu-latest`, triggered by pull requests and pushes to `main`, with read-only permissions and older runs of the same pull request cancelled. Official actions use their major tags (`actions/checkout@v7`, `actions/setup-node@v7`, `actions/upload-artifact@v7`); `astral-sh/setup-uv` publishes no moving major tag, so it is pinned to `v10.4.2`. Node's version comes from `frontend/.nvmrc` (26). Caches: uv keyed on `backend/uv.lock`, npm on `frontend/package-lock.json`. The API-types check runs in the frontend job (it needs both npm and uv) and also catches a missing `api.d.ts`, not only a changed one. Coverage is reported (terminal + `coverage.xml` artifact) but not enforced yet. `scripts/ci.sh` runs the same steps locally.
Why: Matches P0-07; two jobs give separate, readable results. Checking with `git status` rather than `git diff` also flags the file when it was never committed.
Revisit when: The PostgreSQL matrix arrives (P9-01), the dependency audit job is added (P9-02), or the 80% coverage floor from NFR-MNT-2 should be enforced (`--cov-fail-under=80`).

## D-024 · Users: username normalisation, password policy codes, create-admin · 2026-12-03 · P1-01
Decision: Usernames are trimmed and lower-cased by the model (`@validates`) and the service, and the unique constraint on the stored value makes them unique regardless of case. `validate_password_policy` returns codes (`password_too_short`, `password_same_as_username`; the username comparison ignores case) that the API will use as field-error codes; `create_user` raises `ValidationFailed` / `Conflict(code="duplicate")` and never commits. `create-admin` reads `ADMIN_PASSWORD` or prompts twice without echo, creates an active admin with `must_change_password = false`, and on a duplicate or invalid input exits 1 with a message and no change. `user_roles.user_id` is indexed even though `UQ(user_id, role)` leads with it, to follow CLAUDE.md rule 5 literally.
Why: Case-insensitive uniqueness without database-specific collations; policy codes keep messages translatable and keep the plaintext out of errors and logs.
Revisit when: The password policy grows (breached-password list, maximum length), or usernames need a character whitelist (P1-04 schemas).

## D-025 · Errors that keep their changes · 2026-12-03 · P1-02
Decision: `AppError(keep_changes=True)` makes the unit of work commit before the error response is sent. `core.db.unit_of_work` implements this once and is used by `get_db` and by the test fixture.
Why: Some failures must be recorded: the failed sign-in counter and lockout, and revoking every session when a rotated refresh token is replayed. Rolling those back would let an attacker retry forever. Returning error responses without raising would break CLAUDE.md rule 13.
Revisit when: Audit records for failed sign-ins arrive (P1-05); they should use the same mechanism.

## D-026 · Refresh-token revocation reasons · 2026-12-03 · P1-02
Decision: `refresh_tokens.revoked_reason` (rotated, logout, password_change, reuse_detected, user_inactive) was added to the data model. Only a token revoked as `rotated` triggers revoke-all when presented again. Changing the password revokes every session and then issues a fresh one to the current browser, satisfying both "revokes all refresh tokens" (ARCHITECTURE.md §4.1) and "revokes other sessions" (P1-02). Logout requires an access token (it is not on the public allowlist) and only revokes a refresh token that belongs to the caller. A failed refresh does not clear the cookie; the cookie is simply useless.
Why: Without the reason, an old device presenting a token revoked by a password change looked like theft and signed the user out of the new session too (found by test).
Revisit when: P1-04 adds admin reset and deactivation: use reasons `password_reset` / `user_inactive`.

## D-027 · Permissions: matrix checked against the document; require() in core · 2026-12-03 · P1-03
Decision: The matrix test reads the table in ARCHITECTURE.md §4.2 rather than a copy in the test, so code and document cannot drift. `require()`/`require_any()` stay in `core/permissions.py` as documented; they import `CurrentUser` inside the function because `users/models.py` imports `Role` from that module (a top-level import would be circular). Permissions come from the database on every request, not from the token's `roles` claim (the claim is informational). 403 responses name the required permissions in `details`. `/auth/me` returns `permissions` as the `Permission` enum, so the frontend gets the full list of values in its generated types. The guard test walks routes with FastAPI's public `iter_route_contexts` (FastAPI 0.165 nests included routers inside `app.routes`).
Why: A copied matrix in a test would only prove the code matches itself. Reading roles from the database makes a demotion or deactivation effective on the next request instead of after the 15-minute token lifetime.
Revisit when: The permission table changes (edit the code and ARCHITECTURE.md §4.2 in the same pull request), or custom roles are introduced (D-005).

## D-028 · User administration rules · 2026-12-03 · P1-04
Decision: Usernames are 3 to 50 Latin letters, digits, `.`, `_` or `-` (stored lower-case). Temporary passwords are three groups of four characters without look-alikes (`k7Qm-xP4n-Hc9t`, about 70 bits), returned once in the create and reset responses and never stored or logged in plaintext. Resetting a password also clears any lockout and ends the user's sessions (`password_reset`); deactivating ends them too (`user_inactive`). "Last active admin" counts other *active* admins and locks those rows (`FOR UPDATE`) so two admins cannot remove each other at the same moment; removing the admin role and deactivating both check it. Self-deactivation is refused (`cannot_deactivate_self`); an admin may remove their own admin role while another active admin exists. Activate and deactivate are idempotent. Session revocation moved to `modules/auth/sessions.py` so `users.service` can use it without importing the sign-in service (which imports `users.service`).
Why: Latin usernames are easy to type on any keyboard at the sign-in screen; names in Dari or Pashto go in `full_name`. Unlocking on reset is what an admin resetting a locked-out user expects.
Revisit when: The school wants usernames in Dari or Pashto script, or emailed/SMS password resets (out of scope for v1).

## D-029 · Audit log recording rules · 2026-12-03 · P1-05
Decision: `AuditLog` lives in `core/audit.py` beside `record()` (like `sequences`). Recorded so far: sign-in (`login`), every failed attempt with its reason (`login_failed`: wrong password n of 5, lockout, locked, deactivated, unknown username), sign-out, own password change, own profile update, and every P1-04 change: create, update, activate/deactivate (`update` with `is_active`), and admin password reset (`password_change` by the admin on the target user). `create-admin` records a `create` with no actor. Token refreshes are not recorded (routine, every 15 minutes per user). No-op changes record nothing. Secret fields are recognised by exact name or by the suffixes `_hash`, `_token`, `_secret`; a substring rule was tried first and wrongly dropped `must_change_password` (caught by test). The list endpoint reads newest first; date filters are whole days in the school time zone.
Why: One record per real change keeps the log readable; recording unknown usernames shows password-guessing attempts.
Revisit when: Reuse-detected token replays should be visible to admins (record them as a security event), or the log grows enough to need archiving (P9-03).

## D-030 · Frontend session handling · 2026-12-03 · P1-06
Decision: The access token lives in a module (`lib/auth/session.ts`), not in React state or browser storage; React learns about the session through a subscription. The API client retries a request once after a 401 using a single-flight refresh (`refreshSession()` shares one in-flight promise). A failed refresh (401) ends the session and every guarded route redirects to `/login`, remembering where the user was. A network failure during the initial refresh is treated as "signed out" (the sign-in page then reports the server as unreachable). The saved `preferred_language` is applied at sign-in and on reload only, so a language picked on this device is not overwritten every 15 minutes. Forms use Zod 4 with `@hookform/resolvers` (the adapter between React Hook Form and Zod, both in CLAUDE.md §3).
Why: Keeps tokens away from scripts and storage (D-007) while surviving reloads; one refresh for a burst of 401s avoids racing rotations, which the server would treat as token replay (D-026).
Revisit when: The app needs to work offline with a cached session, or tokens move to a cookie-only design.

## D-031 · Shared list and form building blocks · 2026-12-03 · P1-07
Decision: `DataTable` is presentational: the parent owns paging, sort and search state (`useTableState`) and passes the TanStack Query result, so each feature keeps its query in `features/<feature>/api.ts` (CLAUDE.md rule 18). Search is debounced in the table (300 ms, `useEffectEvent`). Filters are native `<select>`s and `<DateField>`s in the filters slot. Temporary passwords are shown in a dialog with a copy button and are gone once it closes. The audit detail opens in a side sheet on the inline-end side; shadcn's `sheet` was edited to use logical sides (`start-0`/`end-0`, `slide-in-from-start/end`), which `check:rtl` had flagged. Field names in the audit change table are shown as recorded (e.g. `must_change_password`), not translated.
Why: One table component for every list in later phases; keeping state in the page makes filters and URL state easy to add later. Native selects are reliable on phones and in RTL.
Revisit when: Lists need state in the URL (shareable filtered views), or bulk selection.

## D-032 · Which time zone counts · 2026-12-03 · P2-01
Decision: The school setting `timezone` is authoritative. `clock.today()` uses it once it has been saved: it is loaded at start-up and applied immediately when settings are saved. Until the school saves one, the server setting `TIMEZONE` (environment) is used. Resolves the "time zone set in two places" question from the planning review.
Why: The school changes its settings through the app; the environment value only has to be right for a fresh installation.
Revisit when: The backend runs as several processes (each would need to reload the setting, e.g. on a short cache), or one installation serves several time zones (out of scope, D-001).

## D-033 · Settings storage, numbering templates and logo · 2026-12-03 · P2-01
Decision: One `settings` row per top-level field of `SchoolSettings`, validated on every read; PUT replaces the whole document (omitted fields return to defaults, unknown keys are rejected). Profile text fields default to empty: the school name is never hard-coded, and the frontend falls back to the app title. Running-number formats are Python format templates with `{seq}` (required) and `{year}`, e.g. `INV-{year}-{seq:06d}`; anything else, or a result longer than 30 characters, is rejected. Defaults: admission `{seq:05d}`, staff `S-{seq:04d}`, invoice `INV-{year}-{seq:06d}`, receipt `RCP-{year}-{seq:06d}`. The logo lives in a reserved `_logo` row and is served with a versioned URL (`?v=`) so it can be cached for a day. Field-error codes added: `unknown_timezone`, `pass_mark_above_max_total`, `invalid_number_format`, `number_too_long`, `duplicate_days`, `invalid_email`, `file_too_large`, `unsupported_file_type`. New dependency `python-multipart` (FastAPI needs it for file uploads).
Why: Typed settings catch bad values at the door; templates let the school keep its existing numbering (REQUIREMENTS.md §7 question 7) without code changes.
Revisit when: The school answers open question 7 (admission number format), or settings need history beyond the audit log.

## D-034 · Academic year rules · 2026-12-03 · P2-02
Decision: "Admin only" for closing and reopening a year is enforced as `academics:manage` plus `settings:manage`, which only the admin role holds in the matrix (ARCHITECTURE.md §4.2); no new permission was added. The first year created becomes current and active; making a planned year current also activates it. The current year cannot be closed, and cannot be deleted while other years exist, so exactly one year is current once any year exists; a partial unique index on `is_current` (rows where it is true) backs this in the database. Dates are inclusive: two years (or two terms of a year) overlap when one starts on or before the other's last day, so adjacent ranges are fine. Changing a year's dates may not leave any of its terms outside it. A closed year is read-only: it and its terms cannot be edited or deleted until reopened. Close and reopen are audited as `lock` and `unlock`. New 409 codes: `date_overlap` (details name the other year or term), `year_is_current`, `terms_outside_year`; new field codes `end_before_start` and `outside_year`.
Why: The rest of the system reads "the current year" in many places (enrollment, attendance, fees); refusing the calls that would leave zero or two current years is simpler than repairing it later. Reusing existing permissions keeps the matrix unchanged.
Revisit when: A role other than admin needs to close years (add `academics:close` to the matrix), or the school wants overlapping years (e.g. a summer session).

## D-035 · Grade levels, shifts, sections and reference seeding · 2026-12-03 · P2-03
Decision: Grade levels, shifts and sections live in a new `classes` module beside `academics` (years and terms), so neither module grows too large; `classes` calls `academics.service.ensure_year_open`. Reads need `academics:read` and writes `academics:manage`, for all three resources; sections are not teacher-scoped here (scope applies to attendance and marks). A section keeps the academic year it was created in (`academic_year_id` cannot be changed); its grade, shift, name, gender, capacity and room can, while the year is open. Section responses carry `academic_year_name`, `grade_level_name`, `grade_level_number` and `shift_name`, loaded in the same query. Default order is by grade, then name. Grade `level_number` accepts 1..20 so the school can add grades beyond 12 (FR-ACA-3 "extendable"). An id in a request body that points to nothing is a 422 field error `not_found`. `seed-reference` names grades and shifts in the school's default language (`صنف ۱`, `ټولګی ۱`, `Grade 1`; morning and afternoon shifts without times); it adds a grade only when its level number is missing and a shift only when none of its three names exists, so re-running it, even after the language changes, adds nothing. Seeded rows are audited with no actor, like `create-admin`. The `_delete_or_conflict` helper moved to `core/db.py` as `delete_or_conflict` so both modules share it.
Why: The seed gives a usable start in the school's language without hard-coding it; keeping each section in its year preserves past years' records.
Revisit when: The school uses grades below 1 (pre-school) or wants shift times seeded, or sections need moving between years (promotion, P3).

## D-036 · Subjects and curriculum · 2026-12-03 · P2-04
Decision: Subjects and grade curricula live in a new `subjects` module. Subject codes are letters (any script), digits, `-` and `_`, and are stored in upper case, so the ordinary unique constraint makes them unique regardless of case on SQLite and PostgreSQL alike. Subjects are switched on and off with `POST /subjects/{id}/activate` and `/deactivate` (as users are); `DELETE` removes only a subject nothing refers to and otherwise returns 409 `has_dependents`, so the client deactivates it instead. A deactivated subject stays in existing curricula (shown with `subject_is_active: false`) but cannot be put into one. `PUT /grade-levels/{id}/subjects` takes the whole list as a JSON array, checks every item first (field errors `N.subject_id` with `duplicate`, `not_found` or `inactive`) and changes nothing if any fails; rows are matched by subject, so a subject that stays keeps its row. The `PUT` returns the full list in `sort_order` (ties by code), while the `GET` is paginated like every other list (rule 14). A curriculum change is audited once on the grade, as the list before and after; an unchanged list records nothing. `grade_subjects` uses ON DELETE RESTRICT on both sides, so a grade with a curriculum cannot be deleted until the list is emptied.
Why: Upper-casing avoids a case-insensitive index that SQLite and PostgreSQL express differently; checking the whole list first keeps the replace atomic.
Revisit when: Teaching assignments or marks start referring to curriculum rows (P4, P6): deleting a row then needs the same `has_dependents` handling.

## D-037 · Settings in the frontend, working year · 2026-12-03 · P2-05
Decision: One `SettingsProvider` holds the school's settings for the whole UI: public settings (name, logo, default language, calendar) before sign-in, all settings after. Components never pass a calendar or currency themselves; they use `useFormat()` and `<DateField>`, which read the provider, so a saved change re-renders every date and amount without a reload. Until settings arrive the calendar is Jalali, the time zone Kabul and the currency symbol empty (amounts show without one). The school's default language is applied only on a device where no language has been chosen yet (by the user, or from their profile at sign-in); once applied it is remembered there like a choice, so changing the default later affects new devices only. The settings screen is one form over four tabs, saved with one `PUT` (the API replaces the whole document); a field error switches to the tab that holds the field. The logo is uploaded on its own and saved at once. The API client sends a `FormData` body as multipart for upload endpoints. The working year lives in the signed-in shell: it defaults to the current year, a choice is kept in browser storage (a per-device convenience), and a stored year that no longer exists is ignored. Close and reopen appear only for users with `academics:manage` and `settings:manage` (D-034); a closed year opens read-only, its terms without edit controls.
Why: A single source for calendar, language and currency keeps every screen consistent and makes the acceptance check (change the calendar, every date follows) hold for screens added later.
Revisit when: The school wants its default language to override users' device choices, or the working year should be stored per user on the server.

## D-038 · Class structure and curriculum screens · 2026-12-03 · P2-06
Decision: Grades and shifts share one screen (two short lists); sections, subjects and the curriculum have their own. The sections screen shows the working year only and follows the top-bar selector; it reads the year's sections whole (page by page, 100 at a time) and groups them by grade, since a school has tens of sections, not thousands. A closed working year shows its sections without edit controls. The curriculum editor keeps changes locally and saves the whole list with one `PUT`; reordering uses "move up" and "move down" buttons on each row, which work with pointer and keyboard, plus Alt+↑ / Alt+↓ inside a row, and a polite live region announces each move; no drag-and-drop library was added. A refused subject (duplicate, missing, inactive) is shown under its row. Conflicts appear next to the action that caused them: a duplicate on the field in its form, `has_dependents` inside the delete dialog (with screen-specific text such as "deactivate it instead" for subjects). `<ConfirmDialog>` now shows any failure inline, so the users and academic-years screens no longer raise a toast for a refused confirmation.
Why: Buttons meet the keyboard requirement without a dependency, and an inline message stays visible where the user is looking, unlike a toast.
Revisit when: Drag-and-drop reordering is requested, or a school's sections outgrow a single screen.

## D-039 · Students and guardians · 2026-12-03 · P3-01
Decision: Deleting a student is admin only, enforced as `students:write` plus `settings:manage` (as D-034). `search_text` holds the normalised first, last, father's, grandfather's and Latin names, admission number and phone; a search matches when every word of the query appears in it (ILIKE on the normalised text, so case is ignored for Latin and ي/ك and Persian or Arabic digits match their standard forms). Admission numbers, phones and tazkira numbers are stored with Latin digits; optional text left blank is stored as null. The admission number comes from `next_number("admission")` unless one is given; a given number must be unused, and generated numbers skip numbers entered by hand. `{year}` in a number template is the current year in the school's calendar, and a template with `{year}` restarts at 1 each year (sequence key `admission:1405`). A student's first guardian is primary; making another primary clears the old flag first (a partial unique index allows one primary per student); unsetting the primary directly is refused (409 `primary_required`); removing the primary promotes the next guardian in link order. A guardian left with no student is deleted. A guardian's details are shared by all their students; the relation belongs to each link. `GET /guardians?phone=` matches part of the phone or the second phone. A status change needs the new status (different from the current one), a date and a reason; it is audited with the old and new values. At most 10 guardians per student. New 409 codes: `primary_required`, `too_many`; field codes `in_future`, `unchanged`, `multiple_primary`, `guardian_required`. Ruff's ambiguous-character rules are off for tests, which type Persian and Arabic digits on purpose.
Why: Normalising when writing keeps searches simple and index-friendly on both databases; promoting the next guardian keeps "exactly one primary" true without asking the user to pick first.
Revisit when: Guardian phones should be searchable from the student list, or status changes need a history table rather than the audit log (P3 reports).

## D-040 · Enrollment rules · 2026-12-03 · P3-02
Decision: Enrolling checks, in this order: the section exists (422 `not_found` on `section_id`), its year is open (409 `year_closed`), the student exists, is active (409 `student_not_active`), has no enrollment in that year (409 `already_enrolled`, any status) and fits a boys or girls section (409 `gender_mismatch`); then the enrolled date lies inside the year (422 `outside_year`), then capacity. Capacity counts active enrollments; over it is 409 `section_full` with `details {capacity, enrolled, adding}` unless `force`, and a forced enrollment or transfer is audited with `over_capacity` and says so in the summary. Roll numbers are unique among a section's active enrollments (409 `duplicate` on `roll_no`); new and transferred enrollments get the next number after the last. Bulk enrollment checks every student first (unknown, repeated in the request, not active, already enrolled, wrong gender) and, if any fails, stores nothing and returns 409 `enrollment_rejected` with `details.errors = [{student_id, code}]`; capacity is checked for the whole group. A transfer stays in the same year (422 `other_year`, `same_section`) and keeps the enrollment id. Withdrawing needs a date on or after the enrolled date (422 `before_enrolled`) and a reason, sets the enrollment to withdrawn and, through the students service, the student to withdrawn with the same date and reason (both audited). Only active enrollments can be changed (409 `enrollment_not_active`). Rosters list active enrollments only. A student's "current enrollment" in responses is their enrollment in the current academic year, of any status. Section responses gain `enrolled_count` (active enrollments). The year, grade and section filters on `GET /students` match enrollments of any status. Reading histories and rosters needs `students:read` for now.
Why: Checking every student before writing makes bulk enrollment all-or-nothing and lets the screen show each problem at once; keeping the enrollment on transfer keeps attendance, marks and fees attached (FR-ENR-3).
Revisit when: Teachers need their own sections' rosters (P4-02), or a student withdrawn in one year should be enrollable again the same year.

## D-041 · Student photo and documents · 2026-12-03 · P3-03
Decision: Photo and documents live in a new `documents` module (`/students/{id}/photo`, `/students/{id}/documents`). A photo is re-encoded as JPEG (quality 85) of at most 600 px with Pillow, which proves the content is an image and strips EXIF data such as GPS position; images larger than 40 million pixels are refused before decoding. Documents accept PDF, JPEG and PNG up to 5 MB, as ARCHITECTURE.md §9 says: `core/files.py` `DOCUMENT_TYPES` no longer includes WebP. Read and download need `students:read`, upload and delete `students:write`. Uploads and removals are audited on the student (kind and file name, never contents). The photo URL carries part of the random file name as a version, so a new photo gets a new URL. Deleting a student removes their photo and document files after the rows are gone. New dependency: Pillow (resizing and re-encoding images; CLAUDE.md §3 has no image library).
Why: Re-encoding is the reliable way to accept only real images and to keep photos small for screens and printed rosters.
Revisit when: Documents should be scanned for malware, or thumbnails of document images are needed.

## D-042 · Student list and admission screens · 2026-12-03 · P3-04
Decision: The student list shows the working year's students by default (`academic_year_id` = working year) with a switch to all students, so admitted but unenrolled students can still be found; grade and section filters apply within the working year. Admission is one form over four steps (details, guardian, class, review) whose steps all stay mounted, so a server error can be put on any field; it creates the student (with the guardian) in one request and then enrolls in a second. If the enrollment fails after the student exists, the screen says the student is admitted, keeps only the class step editable, and offers to retry or finish without a class; a full section (409 `section_full`) asks for confirmation and retries with `force`. Sections show free places; sections of the other gender cannot be chosen. Phone and search fields accept Persian and Arabic digits; they are sent as typed and normalised by the server (the client normalises only to validate and to search guardians). The guardian step finds an existing guardian by at least three digits of the phone. Student responses gained `photo_url` (null without a photo), so the list asks only for photos that exist; photos are loaded with the user's token through the API client. A `LeaveGuard` asks before leaving a form with unsaved changes. The edit screen sends only changed fields.
Why: Two requests keep the student and enrollment APIs as they are; keeping the created student and retrying only the enrollment means a failed enrollment never creates a duplicate student.
Revisit when: The student profile (P3-05) becomes the place to go after admission instead of the list.

## D-043 · Student profile, roster and printing · 2026-12-03 · P3-05
Decision: The profile (`/students/:id`) has a header (photo, name, father, admission number, class linking to its roster, status) and tabs from a registry (`PROFILE_TABS`), each with an optional permission; the open tab is in `?tab=`. Admission and the edit screen now end on the student's profile. Guardians can be added (new, or found by phone), made primary and removed; sibling names link to their profiles. Transfer and withdraw act on the active enrollment from the history tab (`enrollment:manage`); a transfer into a full section asks before forcing. A photo is previewed before it is saved. Documents are downloaded through the API client with the user's token and saved with their original name. Every action is shown only with its permission (`students:write`, `enrollment:manage`), and the profile, roster and print routes need `students:read`. The roster (`/sections/:id/roster`) lists active students by roll number, renumbers by name or admission number after confirmation (not in a closed year), and links to the printable class list, the first page built on `PrintLayout`. Section names on the Sections screen link to their rosters. `SchoolSettingsView` gained `address`, `phone` and `documentHeader` for printed headers; the "fetch every page" helper moved to `src/lib/api/allPages.ts`.
Why: A registry lets later phases add tabs without touching the profile page; printing from HTML keeps the school's language, direction and fonts without a PDF service (ARCHITECTURE.md §8).
Revisit when: A tab needs data for its label (counts), or printouts need page headers repeated on every page of long lists.

## D-044 · Student import and export · 2026-12-03 · P3-06
Decision: Import and export live in a `student_io` module whose router is registered before the students router (so `/students/export` is not read as a student id). Import columns are the field names (`first_name`, …, `guardian_name`, `guardian_relation`, `guardian_phone`, `grade`, `section`); `first_name`, `father_name` and `gender` are required, other columns may be left out, and unknown columns are ignored. Gender and relation accept the English codes and common Dari and Pashto words. Dates follow the format chosen in the wizard (ISO Gregorian or Jalali `YYYY/MM/DD`), digits in any script; real spreadsheet date cells are always accepted; an empty admission date means today. Each row is checked like `POST /students`, plus admission numbers repeated in the file, and the grade (name or level number) and section in the chosen year (default: the current year); a row with a class needs `enrollment:manage`. Warnings never stop an import: a possible duplicate (same first name, father's name and date of birth as a student or an earlier row) and a section over capacity (enrolled anyway, which `enroll()` audits as over capacity). A guardian with the same phone (digits only) and name as an existing guardian or an earlier row is linked, so siblings share one guardian. The real import re-checks the file and, if anything fails, stores nothing and returns 422 (`file`/`import_rejected`) with the report; otherwise every student, guardian and enrollment is created through the normal services in the request's one transaction, with one extra `import` audit record. Imported enrollments start today, kept inside the year. Export uses the list's filters (`students_query`, shared with `GET /students`), up to 20,000 rows, with labels and gender and status in the requested language, dates in the school's calendar as text, the current class and the primary guardian. New dependencies: `openpyxl` (named by the task) and the dev-only `types-openpyxl` (mypy runs in strict mode). The frontend's import strings are in a new `imports` namespace.
Why: Reusing the services keeps imported records identical to ones entered by hand (numbers, audit, search text); checking the whole file first makes the import all or nothing and lets the wizard show every problem at once.
Revisit when: Schools need to update existing students from a file, or imports grow beyond a few thousand rows (then a background job).

## D-045 · Staff records · 2026-12-04 · P4-01
Decision: The salary is answered and accepted only for callers with `staff:read_salary`: the list and detail return `StaffReadWithSalary` for them and `StaffRead` (no `base_salary` key at all) for everyone else, and a request that sets `base_salary` without that permission is refused with 403 `forbidden`, `details.field = "base_salary"`, rather than ignored; audit records written by such users leave the salary out. Staff numbers come from `next_number("staff")` unless an unused one is given (409 `duplicate`). Staff get a normalised `search_text` (names, staff number, phone) like students, so search treats digit and letter variants alike (FR-I18N-4); the column is added to DATA_MODEL.md. `POST /staff/{id}/user` (`users:manage`) creates an account named after the staff member, with their email and phone, the given roles and a temporary password, and links it; a staff member with an account gets 409 `already_linked`, and the unique `staff.user_id` keeps one account to one staff record. Unlinking leaves the account as it is. Status changes (`active`, `on_leave`, `left`, with an optional reason in the audit summary) refuse the current status (422 `unchanged`); `left` deactivates the linked account (ending its sessions). Staff photos are checked and re-encoded like student photos, through `core/images.py` `prepare_photo()`; shared request field types moved from the students schemas to `core/fields.py`.
Why: Returning a different model instead of a nullable salary means a client without the permission cannot even tell the field exists; refusing a salary write makes a mistaken form fail loudly instead of silently dropping data.
Revisit when: P4-02 adds the check that refuses `left` while the person teaches in the current year.


# CLAUDE.md — Sayeq Private School Management System

Instructions for the coding agent. Read this file at the start of every session.

## 1. Project

A web application that runs one private school (grades 1–12) in Afghanistan: students, enrollment, staff, class structure, timetable, attendance, exams and results, fees and finance. Trilingual (English, Dari, Pashto), right-to-left capable, Solar Hijri calendar, usable with no internet.

One installation serves one school. School name, logo, currency, calendar and language come from settings and are never hard-coded.

## 2. Where the truth is

| File | What it holds |
|---|---|
| `TASKS.md` | The backlog. Your assigned task: scope and acceptance criteria |
| `docs/ARCHITECTURE.md` | Conventions, API rules, permission matrix, domain rules |
| `docs/DATA_MODEL.md` | Tables, columns, constraints |
| `docs/REQUIREMENTS.md` | What the system must do (`FR-…`, `NFR-…`) |
| `docs/DECISIONS.md` | Decision log; append when you make a choice |
| `docs/PHASES.md` | Phase goals and exit checks |

Before starting a task, read its entry in `TASKS.md` and the sections of the documents it refers to. If two documents disagree, or the task cannot be met as written, stop and report it. Do not pick a side silently.

## 3. Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic v2, pydantic-settings |
| ORM / migrations | SQLAlchemy 2.0 (synchronous, typed), Alembic |
| Database | SQLite in development; PostgreSQL (psycopg 3) in Phase 9. Code must run on both from day one |
| Auth | PyJWT, `pwdlib[argon2]` |
| Backend tooling | uv, ruff (lint and format), mypy, pytest, httpx2 (test client) |
| Frontend | React, TypeScript (strict), Vite, React Router |
| Data and forms | TanStack Query, React Hook Form, Zod, openapi-typescript |
| UI | Tailwind CSS, shadcn/ui, i18next |
| Frontend tooling | npm, ESLint, Prettier, Vitest, React Testing Library |
| Calendar | `jdatetime` (backend), `jalaali-js` (frontend) |

Use the latest stable release of each when a package is first added, pin it in the lockfile, and follow the tool's current official setup documentation instead of setup steps from memory. Adding any dependency not in this table needs a line of justification in the handoff report.

## 4. Repository layout

```
CLAUDE.md  TASKS.md  README.md  docker-compose.yml  .env.example (production)
docs/
backend/
  pyproject.toml  alembic.ini  alembic/  Dockerfile  docker/
  app/  main.py  cli.py  core/  modules/<feature>/{models,schemas,service,router}.py
  tests/
frontend/
  package.json  vite.config.ts  Dockerfile  Caddyfile  security-headers.ts
  src/  app/  components/  features/<feature>/  i18n/  lib/  types/
scripts/
```

Details are in `docs/ARCHITECTURE.md` §2 and §7.

## 5. Commands

Backend (run in `backend/`):

```
uv sync                                        install
uv run uvicorn app.main:app --reload           dev server on :8000
uv run pytest                                  tests
uv run ruff check . && uv run ruff format --check .
uv run mypy app
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "message"
uv run python -m app.cli <command>             create-admin, unlock-user, seed-reference, seed-demo, reconcile, export-openapi, backup, restore
uv run python ../scripts/measure_performance.py <url> <user> <password>   NFR-PERF-1 timings (docs/PERFORMANCE.md)
TEST_DATABASE_URL=postgresql://… uv run pytest   tests on PostgreSQL (the database is emptied first)
uv run python ../scripts/sqlite_to_postgres.py <sqlite-url> <postgres-url>   copy SQLite into PostgreSQL (docs/POSTGRES_MIGRATION.md)
```

Frontend (run in `frontend/`):

```
npm install
npm run dev            dev server on :5173, proxies /api to :8000
npm run test           vitest run (npm run test:watch for watch mode)
npm run lint           eslint, zero warnings allowed
npm run typecheck
npm run build          type-check, vite build, then check:offline
npm run check:offline  fail if built HTML/CSS references an external host
npm run format         prettier --write (format:check to verify only)
npm run gen:api        regenerate src/types/api.d.ts from the backend OpenAPI schema (runs the backend CLI through uv)
npm run check:rtl      fail on physical-direction CSS utilities
npm run check:i18n     fail on missing translation keys
npm run e2e            end-to-end flows (Playwright; builds, starts both servers on a new database; `npx playwright install chromium` once)
npm run preview        serve the build on :4173 with the production security headers (CSP)
```

Whole repository (same checks as CI, `.github/workflows/ci.yml`):

```
scripts/ci.sh [backend|frontend|audit|deploy]   backend and frontend checks, coverage, API types up to date
scripts/audit.sh [backend|frontend]      dependency audit: pip-audit (uv.lock), npm audit --audit-level=high
docker compose -f docker-compose.dev.yml up -d   PostgreSQL for development (databases sayeq and sayeq_test)
scripts/deploy-smoke.sh [--no-build]   build the production images and smoke-test the stack (Docker)
docker compose up -d --wait            production stack (docker-compose.yml, .env; docs/DEPLOYMENT.md)
```

If a task adds or changes a command, update this section in the same pull request.

## 6. Hard rules

### Database and portability
1. SQLAlchemy 2.0 typed ORM and `select()` only. No raw SQL in application code.
2. Every schema change is an Alembic migration that upgrades and downgrades on SQLite. Never edit a migration that has been merged.
3. Use only the column types listed in `ARCHITECTURE.md` §5. Enumerations are string-backed. Datetimes are UTC and time-zone aware. Dates are Gregorian.
4. Money and marks are integers. No floats for either, anywhere.
5. Every foreign key states `ondelete` and is indexed. Constraints get their names from the metadata naming convention.
6. Nothing may rely on SQLite-only behaviour. Date arithmetic is done in Python.
7. Running numbers (admission, staff, invoice, receipt) come only from `next_sequence()`.
8. Use `clock.today()` and `clock.now_utc()`, never `date.today()` or `datetime.now()`.

### Backend
9. Routers are thin; business logic lives in services. Services never commit: the request-scoped session commits or rolls back.
10. Every endpoint declares a permission with `require(...)`, except the allowlist in `ARCHITECTURE.md` §4.4.
11. Teacher row-scope is enforced in services and tested.
12. Every mutation writes an audit record in the same transaction.
13. Errors are raised as `AppError` subclasses with a stable `code`. Responses always use the error envelope.
14. Every route has a `response_model`. List endpoints are paginated with a deterministic order.
15. Financial records are never edited or deleted after issue. Corrections are voids.
16. Avoid N+1 queries: load relationships explicitly.

### Frontend
17. TypeScript strict. No `any`, no `@ts-ignore`, no non-null assertions to silence errors.
18. Server data goes through TanStack Query hooks in `features/<feature>/api.ts`. No `fetch` in components.
19. API types come from `src/types/api.d.ts`. Regenerate it when the backend API changes; never hand-write or hand-edit response types.
20. Every user-visible string is an i18n key present in `en`, `fa` and `ps`, added in the same pull request. Dari and Pashto text must be real translations. List any you are unsure of in the handoff report.
21. Logical Tailwind utilities only (`ms-`, `pe-`, `text-start`, …). Direction-implying icons flip in RTL.
22. Dates are shown with `formatDate` and entered with `<DateField>`. Numbers and money go through `formatNumber` and `formatMoney`. Numeric inputs accept Persian and Arabic digits.
23. No resource is loaded from the internet at runtime. Fonts and assets are bundled.
24. Every data screen has loading, empty and error states.

### Security
25. Secrets come from environment variables. Never commit `.env`, databases, uploads or tokens.
26. Never log or audit passwords, tokens or file contents.
27. Uploads are validated by content type and size and served only through authenticated endpoints.

### Tests
28. Each endpoint has tests for success, validation failure, a role without permission, and not found. Rule engines have unit tests for edge cases.
29. Never delete, skip or weaken a test to make the suite pass. Fix the code, or stop and report.
30. A task is not done while any check in §8 fails.

## 7. Task protocol

One task per session, one branch per task, one pull request per task.

1. **Read** the task entry, its dependencies' status, and the referenced document sections. If a dependency is not marked done, stop and say so.
2. **Branch** from up-to-date `main`: `task/<ID>-<short-slug>`, for example `task/P3-02-enrollment-api`.
3. **Plan** in a few lines: files to add or change, migration (yes/no), new dependencies. Then proceed without waiting, unless something is ambiguous or conflicts with the documents; in that case ask and stop.
4. **Implement only the task's scope.** Do not start later tasks, refactor unrelated code or add features that were not asked for. If you notice a problem outside scope, put it under "Follow-ups" in the handoff report.
5. **Verify**: run every check in §8 and fix what fails.
6. **Update documents**: tick the task in `TASKS.md` (`- [x]`) and add the completion date; update `DATA_MODEL.md`, `ARCHITECTURE.md`, `DECISIONS.md` and §5 of this file if the work changed them.
7. **Commit** with Conventional Commits and the task id: `feat(enrollment): add transfer endpoint [P3-02]`.
8. **Open a pull request** to `main` titled `<ID> · <task title>` (or leave the branch ready if no remote exists).
9. **Post the handoff report** (§9) and **stop**. The orchestrator reviews, and either approves or returns fixes. Apply fixes on the same branch and post an updated report.

## 8. Definition of done

- [ ] Every acceptance criterion of the task is met and demonstrable
- [ ] `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app`, `uv run pytest` pass
- [ ] `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`, `npm run check:rtl`, `npm run check:i18n` pass (once the frontend exists)
- [ ] Migration included when the schema changed; upgrade and downgrade both run
- [ ] `src/types/api.d.ts` regenerated when the API changed
- [ ] New strings translated in all three languages
- [ ] Permissions, teacher scope and audit records are in place and tested for new endpoints
- [ ] Documents updated; task ticked in `TASKS.md`
- [ ] No leftover debug output, commented-out code, or `TODO` standing in for required behaviour

## 9. Handoff report

Post this at the end of every task, filled in:

```
## Handoff: <ID> · <title>
Branch: task/<ID>-<slug>      PR: <link or "none">

### What was built
- …

### Files changed
- path — one line each (group if many)

### Schema / API changes
- Migration: <revision id and summary, or "none">
- Endpoints added or changed: …

### How to verify by hand
1. …

### Check results
ruff: … | mypy: … | pytest: N passed | lint: … | typecheck: … | vitest: N passed | build: … | check:rtl: … | check:i18n: …

### Acceptance criteria
- [x] criterion — where it is covered (test name or step)

### Decisions and deviations
- … (and the DECISIONS.md entry, if any)

### New dependencies
- name — why

### Translations to review
- key — language — concern

### Questions for the orchestrator
- …

### Follow-ups noticed, out of scope
- …
```

## 10. Do not

- Work on more than one task, or continue to the next task after the handoff.
- Mark a task done with failing checks or unmet criteria.
- Change requirements, the permission matrix or domain rules on your own; raise them.
- Hard-code the school's name, logo, currency, language or calendar.
- Introduce a second way of doing something the codebase already does one way.

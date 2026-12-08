# Sayeq Private School Management System

A web application that runs one private school (grades 1–12): students, enrollment, staff, class structure, timetable, attendance, exams and results, fees and finance. It is trilingual (English, Dari, Pashto), right-to-left capable, uses the Solar Hijri calendar, and works with no internet access.

One installation serves one school. The school's name, logo, currency, calendar and language are settings, not code.

## Prerequisites

| Tool | Minimum version | Notes |
|---|---|---|
| git | 2.39 | |
| Python | 3.12 | Backend runtime; `uv` selects it automatically |
| uv | 0.13 | Python package and project manager |
| Node.js | 26 (LTS) | Frontend toolchain |
| npm | 11 | Ships with Node.js 26 |

## Repository layout

```
backend/    FastAPI application (Python)
frontend/   React + TypeScript single-page app
docs/       Requirements, architecture, data model, phases, decisions
scripts/    Helper scripts
```

## Quick start

### Backend

```
cd backend
cp .env.example .env                        # optional in development; defaults work
uv sync                                     # install dependencies
uv run alembic upgrade head                 # create / update the database (SQLite by default)
uv run python -m app.cli create-admin --username admin --full-name "…"   # first admin (prompts for a password)
uv run uvicorn app.main:app --reload        # API on http://localhost:8000
```

- Health check: http://localhost:8000/api/v1/health
- API docs (not in production): http://localhost:8000/api/docs
- Checks: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app`

### Frontend

```
cd frontend
npm install                                 # install dependencies
npm run dev                                 # app on http://localhost:5173
```

- Run the backend at the same time: the dev server forwards `/api` to http://localhost:8000, and the footer shows the backend version.
- After changing the backend API: `npm run gen:api` regenerates `src/types/api.d.ts` (commit it).
- Checks: `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`, `npm run check:rtl`, `npm run check:i18n`
- `npm run build` also fails if the built HTML or CSS references any external host (the app must work offline).

## Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) runs on every pull request and on `main`:

- **Backend**: `uv sync --locked`, ruff check, ruff format check, mypy, pytest with a coverage report (uploaded as the `backend-coverage` artifact).
- **Frontend**: `npm ci`, lint, typecheck, tests, build (with the offline check), `check:rtl`, `check:i18n`, and a check that `src/types/api.d.ts` matches the backend's API.
- **End-to-end tests**: Playwright flows against the built frontend and the real backend (`npm run e2e` in `frontend/`).
- **Dependency audit** (also weekly) and a **deployment smoke test** that builds the production images and checks a fresh stack (`scripts/deploy-smoke.sh`).

Run the same checks locally with `scripts/ci.sh` (or `scripts/ci.sh backend` / `scripts/ci.sh frontend`).

## Installing at a school

The production setup is Docker Compose (`docker-compose.yml`, settings in `.env`): see
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), and [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md)
for backups.

## Documentation

- [CLAUDE.md](CLAUDE.md): stack, commands, hard rules and task protocol
- [TASKS.md](TASKS.md): the backlog, with scope and acceptance criteria per task
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md): what the system must do
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): conventions, API rules, permissions, domain rules
- [docs/DATA_MODEL.md](docs/DATA_MODEL.md): tables, columns and constraints
- [docs/PHASES.md](docs/PHASES.md): phase goals and exit checks
- [docs/DECISIONS.md](docs/DECISIONS.md): decision log
- [docs/USER_MANUAL.md](docs/USER_MANUAL.md): how to use the system, by role; [docs/TRANSLATION_REVIEW.md](docs/TRANSLATION_REVIEW.md): Dari and Pashto texts for a native-speaker review; [docs/PERFORMANCE.md](docs/PERFORMANCE.md): measured response times
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md), [docs/POSTGRES_MIGRATION.md](docs/POSTGRES_MIGRATION.md), [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md): running the system
- [START_HERE.md](START_HERE.md): how the planning pack and the review loop work

"""Application factory. Run with: uv run uvicorn app.main:app --reload"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import API_PREFIX, Settings, get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    REQUEST_ID_HEADER,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.ratelimit import RateLimiter
from app.core.storage import LocalStorage
from app.modules.academics.router import router as academics_router
from app.modules.announcements.router import router as announcements_router
from app.modules.attendance.router import router as attendance_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.certificates.router import router as certificates_router
from app.modules.classes.router import router as classes_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.documents.router import router as documents_router
from app.modules.enrollments.router import router as enrollments_router
from app.modules.exams.router import router as exams_router
from app.modules.expenses.router import router as expenses_router
from app.modules.fees.router import router as fees_router
from app.modules.finance.router import router as finance_router
from app.modules.invoices.router import router as invoices_router
from app.modules.marks.router import router as marks_router
from app.modules.payments.router import router as payments_router
from app.modules.payroll.router import router as payroll_router
from app.modules.promotion.router import router as promotion_router
from app.modules.results.router import router as results_router
from app.modules.settings import service as settings_service
from app.modules.settings.router import router as settings_router
from app.modules.staff.router import router as staff_router
from app.modules.student_io.router import router as student_io_router
from app.modules.students.router import router as students_router
from app.modules.subjects.router import router as subjects_router
from app.modules.system.router import router as system_router
from app.modules.system.service import app_version
from app.modules.teaching.router import router as teaching_router
from app.modules.timetable.router import router as timetable_router
from app.modules.users.router import router as users_router

logger = logging.getLogger("app.startup")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start-up: apply the saved school time zone (D-032). A database that is not migrated
    yet is not an error here; the app still starts and the server TIMEZONE is used."""
    try:
        with app.state.session_factory() as db:
            settings_service.load_timezone(db)
    except SQLAlchemyError:
        logger.warning("school settings not loaded at start-up (is the database migrated?)")
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    docs_enabled = not settings.is_production
    app = FastAPI(
        title="Sayeq School Management API",
        version=app_version(),
        debug=False,  # debug=True would return stack traces in 500 responses
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    # The engine connects lazily, so creating the app does not touch the database.
    app.state.engine = create_db_engine(settings.DATABASE_URL)
    app.state.session_factory = create_session_factory(app.state.engine)
    app.state.storage = LocalStorage(settings.UPLOAD_DIR)
    app.state.rate_limiter = RateLimiter()

    register_error_handlers(app)

    if settings.CORS_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "Accept-Language", REQUEST_ID_HEADER],
            expose_headers=[REQUEST_ID_HEADER],
        )
    app.add_middleware(
        SecurityHeadersMiddleware,
        hsts=settings.is_production,
        docs_prefix="/api/docs" if docs_enabled else None,
    )
    # Added last so it is the outermost middleware and sees every response.
    app.add_middleware(RequestContextMiddleware)

    api = APIRouter(prefix=API_PREFIX)
    api.include_router(system_router)
    api.include_router(auth_router)
    api.include_router(users_router)
    api.include_router(audit_router)
    api.include_router(settings_router)
    api.include_router(academics_router)
    api.include_router(classes_router)
    api.include_router(subjects_router)
    api.include_router(student_io_router)  # before students: /students/export is not an id
    api.include_router(students_router)
    api.include_router(documents_router)
    api.include_router(enrollments_router)
    api.include_router(staff_router)
    api.include_router(teaching_router)
    api.include_router(timetable_router)
    api.include_router(attendance_router)
    api.include_router(exams_router)
    api.include_router(marks_router)
    api.include_router(results_router)
    api.include_router(fees_router)
    api.include_router(invoices_router)
    api.include_router(payments_router)
    api.include_router(expenses_router)
    api.include_router(payroll_router)
    api.include_router(finance_router)
    api.include_router(dashboard_router)
    api.include_router(certificates_router)
    api.include_router(announcements_router)
    api.include_router(promotion_router)
    app.include_router(api)

    return app


_app: FastAPI | None = None


def __getattr__(name: str) -> FastAPI:
    """`app.main:app` for uvicorn, built on first access (PEP 562).

    Importing this module (tests, the CLI) does not build an app from the environment, so a
    production environment without a secret does not break `python -m app.cli`.
    """
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

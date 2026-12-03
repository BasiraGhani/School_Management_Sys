"""Roles and permissions (ARCHITECTURE.md §4.2, D-005).

P1-01 defines the roles only; the permission constants, `ROLE_PERMISSIONS` and `require()`
arrive in P1-03.
"""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    REGISTRAR = "registrar"
    ACCOUNTANT = "accountant"
    TEACHER = "teacher"

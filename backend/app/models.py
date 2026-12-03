"""Imports every ORM model so `Base.metadata` is complete.

Alembic (`alembic/env.py`) and the model/migration consistency test import this module.
When a task adds a `models.py`, import it here.
"""

from app.core.db import Base
from app.core.sequences import SequenceCounter

__all__ = ["Base", "SequenceCounter"]

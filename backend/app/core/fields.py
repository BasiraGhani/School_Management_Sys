"""Field types shared by request schemas (FR-I18N-4).

Persian and Arabic digits become Latin in the numbers people search by (phones, ID and
running numbers); optional text left blank becomes null.
"""

from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, StringConstraints
from pydantic_core import PydanticCustomError

from app.core import clock
from app.core.text import normalize_digits


def blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


def latin_digits(value: object) -> object:
    return normalize_digits(value) if isinstance(value, str) else value


def not_in_future(value: date | None) -> date | None:
    if value is not None and value > clock.today():
        raise PydanticCustomError("in_future", "This date is in the future.")
    return value


Blank = BeforeValidator(blank_to_none)
Digits = BeforeValidator(latin_digits)

Text100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Text150 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Opt100 = Annotated[Text100 | None, Blank]
Opt200 = Annotated[Text200 | None, Blank]
OptLong = Annotated[LongText | None, Blank]

PhoneText = Annotated[
    str,
    Digits,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=30, pattern=r"^[0-9+()\- ]+$"
    ),
]
OptPhone = Annotated[PhoneText | None, Blank]
IdNumber = Annotated[
    Annotated[str, Digits, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    | None,
    Blank,
]
RunningNo = Annotated[
    str, Digits, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)
]
PastDate = Annotated[date | None, AfterValidator(not_in_future)]

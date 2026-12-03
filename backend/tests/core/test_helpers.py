"""Small shared helpers: LIKE escaping, sort parameter, temporary passwords."""

import re

import pytest

from app.core.errors import ValidationFailed
from app.core.pagination import sort_order
from app.core.security import generate_temporary_password, validate_password_policy
from app.core.text import contains_pattern
from app.modules.users.models import User


@pytest.mark.parametrize(
    ("text", "pattern"),
    [("ali", "%ali%"), ("50%", r"%50\%%"), ("a_b", r"%a\_b%"), ("back\\slash", r"%back\\slash%")],
)
def test_contains_pattern_escapes_wildcards(text: str, pattern: str) -> None:
    assert contains_pattern(text) == pattern


def test_sort_order_ascending_descending_and_default() -> None:
    allowed = {"username": User.username, "full_name": User.full_name}

    assert str(sort_order(None, allowed, default="username")[0]) == "users.username ASC"
    assert str(sort_order("-full_name", allowed, default="username")[0]) == "users.full_name DESC"


@pytest.mark.parametrize("bad", ["password_hash", "--username", "", "-"])
def test_sort_order_rejects_unknown_fields(bad: str) -> None:
    allowed = {"username": User.username}

    with pytest.raises(ValidationFailed) as excinfo:
        sort_order(bad or "nope", allowed, default="username")

    assert excinfo.value.details == {"fields": [{"field": "sort", "code": "invalid_choice"}]}


def test_temporary_passwords_are_random_readable_and_pass_the_policy() -> None:
    passwords = {generate_temporary_password() for _ in range(200)}

    assert len(passwords) == 200
    for password in passwords:
        assert re.fullmatch(r"[a-zA-Z2-9]{4}-[a-zA-Z2-9]{4}-[a-zA-Z2-9]{4}", password)
        assert not set(password) & set("0O1lI")
        assert validate_password_policy(password, "someone") == []

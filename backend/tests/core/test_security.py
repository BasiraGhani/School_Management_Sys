import pytest

from app.core.security import (
    PASSWORD_SAME_AS_USERNAME,
    PASSWORD_TOO_SHORT,
    hash_password,
    validate_password_policy,
    verify_password,
)


def test_hash_is_argon2id_and_not_the_plaintext() -> None:
    hashed = hash_password("s3cret-passphrase")

    assert hashed.startswith("$argon2id$")
    assert "s3cret-passphrase" not in hashed


def test_hash_verifies_only_the_right_password() -> None:
    hashed = hash_password("s3cret-passphrase")

    assert verify_password("s3cret-passphrase", hashed)
    assert not verify_password("s3cret-passphrasE", hashed)
    assert not verify_password("", hashed)


def test_equal_passwords_get_different_hashes() -> None:
    first, second = hash_password("same-password"), hash_password("same-password")

    assert first != second
    assert verify_password("same-password", first)
    assert verify_password("same-password", second)


@pytest.mark.parametrize("bad_hash", ["", "plaintext", "$argon2id$broken", "$2b$12$notbcrypt"])
def test_malformed_hash_never_verifies(bad_hash: str) -> None:
    assert verify_password("anything", bad_hash) is False


@pytest.mark.parametrize(
    ("password", "username", "expected"),
    [
        ("longenough", "ahmad", []),
        ("12345678", "ahmad", []),
        ("short", "ahmad", [PASSWORD_TOO_SHORT]),
        ("", "ahmad", [PASSWORD_TOO_SHORT]),
        ("1234567", "ahmad", [PASSWORD_TOO_SHORT]),
        ("ahmadkarimi", "ahmadkarimi", [PASSWORD_SAME_AS_USERNAME]),
        ("AhmadKarimi", "ahmadkarimi", [PASSWORD_SAME_AS_USERNAME]),
        ("ahmad", "ahmad", [PASSWORD_TOO_SHORT, PASSWORD_SAME_AS_USERNAME]),
    ],
)
def test_password_policy(password: str, username: str, expected: list[str]) -> None:
    assert validate_password_policy(password, username) == expected


def test_policy_counts_characters_not_bytes() -> None:
    # Eight Dari letters are long enough even though they are 16 bytes in UTF-8.
    assert validate_password_policy("رمزعبور۱۲", "ahmad") == []

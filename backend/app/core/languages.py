"""UI languages (ARCHITECTURE.md §6). Mirrors frontend/src/i18n/languages.ts."""

from enum import StrEnum


class Language(StrEnum):
    EN = "en"
    FA = "fa"  # Dari
    PS = "ps"  # Pashto

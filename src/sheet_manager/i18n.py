"""Translate literal English UI messages using the packaged LibreOffice UI locale.

The UNO adapter selects the effective office locale before constructing a panel. Pure callers
and sessions without a packaged catalogue use English. No process environment variables or
system gettext directories participate in the lookup.
"""

from functools import cache
from gettext import GNUTranslations, NullTranslations
from pathlib import Path

LOCALE_DIR = Path(__file__).with_name("locale")
_translation = NullTranslations()


def translations(locale: str, directory: Path = LOCALE_DIR) -> NullTranslations:
    return _translations(locale.lower().replace("_", "-"), directory)


@cache
def _translations(locale: str, directory: Path) -> NullTranslations:
    """Load catalogues from most specific to least specific, then fall back to source text."""
    parts = locale.split("-")
    if not all(part.isascii() and part.isalnum() for part in parts) or parts[0] == "en":
        return NullTranslations()

    result = NullTranslations()
    for length in range(1, len(parts) + 1):
        name = "-".join(parts[:length])
        try:
            with (directory / f"{name}.mo").open("rb") as catalogue:
                current = GNUTranslations(catalogue)
        except FileNotFoundError:
            continue
        current.add_fallback(result)
        result = current
    return result


def use_locale(locale: str) -> None:
    global _translation
    _translation = translations(locale)


def tr(message: str) -> str:
    """Return a translated message or its English source text."""
    return _translation.gettext(message)

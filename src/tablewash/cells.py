"""Cell-level cleaning: invisible characters, whitespace and null markers."""

from __future__ import annotations

import re
import unicodedata

# Characters that sneak in from Excel, web copy-paste and 1C exports.
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_SPACES = re.compile(r"[\s\u00a0\u2007\u202f]+")

NULL_MARKERS = frozenset(
    {
        "",
        "-",
        "\u2013",  # en dash
        "\u2014",  # em dash
        "n/a",
        "na",
        "nan",
        "null",
        "none",
        "nil",
        "#n/a",
        "#value!",
        "#ref!",
        "#div/0!",
        "#\u043d/\u0434",  # "#н/д" - Russian Excel N/A
        "\u043d/\u0434",  # "н/д"
    }
)


def clean_cell(value: str) -> str:
    """Normalise unicode, drop invisible characters and collapse whitespace."""
    value = unicodedata.normalize("NFC", value).translate(_INVISIBLE)
    return _SPACES.sub(" ", value).strip()


def is_null(value: str) -> bool:
    return value.lower() in NULL_MARKERS

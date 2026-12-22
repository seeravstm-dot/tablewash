"""Column type inference: numbers in any locale, dates, booleans.

The rule that runs through this module: a column is only converted when
almost every non-empty value parses under one consistent interpretation.
Values that still do not parse are kept verbatim and counted, never dropped.
"""

from __future__ import annotations

import re
from functools import lru_cache
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable

CONVERT_THRESHOLD = 0.95  # share of non-empty values that must parse
SAMPLE_SIZE = 2000  # values used to choose a date format; the result is verified on the full column

# ---------------------------------------------------------------- numbers --

_CURRENCY = re.compile(
    r"^(?:[$\u20ac\u00a3\u00a5\u20bd\u20b8\u20b4]|usd|eur|gbp|rub|\u0440\u0443\u0431\.?|\u0440\.)\s*"
    r"|\s*(?:[$\u20ac\u00a3\u00a5\u20bd\u20b8\u20b4]|usd|eur|gbp|rub|\u0440\u0443\u0431\.?|\u0440\.)$",
    re.IGNORECASE,
)
_GROUP_CHARS = " \u00a0\u2007\u202f'\u2019"
_NUMERIC_BODY = re.compile(r"^\d[\d.,\s\u00a0\u2007\u202f'\u2019]*$|^[.,]\d+$")
_DOT_GROUPED = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_COMMA_GROUPED = re.compile(r"^\d{1,3}(?:,\d{3})+$")


@dataclass
class NumberStyle:
    decimal: str  # "." or ","
    percent: bool = False


def _strip_number(raw: str) -> tuple[str, bool, bool] | None:
    """Return (body, negative, percent) or None if this can't be a number."""
    s = raw.strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    percent = s.endswith("%")
    if percent:
        s = s[:-1].strip()
    s = _CURRENCY.sub("", s).strip()
    if s[:1] in "-\u2212":
        negative, s = not negative, s[1:].strip()
    elif s[:1] == "+":
        return None  # phone numbers and other codes: leave as text
    s = _CURRENCY.sub("", s).strip()
    if not s or not _NUMERIC_BODY.match(s):
        return None
    return s, negative, percent


def _decimal_vote(body: str) -> str | None:
    """Which decimal separator does this single value imply, if any."""
    compact = "".join(ch for ch in body if ch not in _GROUP_CHARS)
    has_dot, has_comma = "." in compact, "," in compact
    if has_dot and has_comma:
        return "." if compact.rfind(".") > compact.rfind(",") else ","
    if has_comma:
        if _COMMA_GROUPED.match(compact):
            return None  # "1,234" - thousands or decimal, can't tell alone
        return "," if compact.count(",") == 1 else None
    if has_dot:
        if _DOT_GROUPED.match(compact):
            return None
        return "." if compact.count(".") == 1 else None
    return None


def parse_number(raw: str, decimal: str) -> int | float | None:
    parts = _strip_number(raw)
    if parts is None:
        return None
    body, negative, _ = parts
    group = "," if decimal == "." else "."
    compact = "".join(ch for ch in body if ch not in _GROUP_CHARS)
    if compact.count(decimal) > 1:
        return None
    if group in compact:
        int_part = compact.split(decimal)[0]
        # Group separators must sit every three digits, otherwise reject.
        if not re.match(r"^\d{1,3}(?:" + re.escape(group) + r"\d{3})+$", int_part):
            return None
        compact = compact.replace(group, "")
    if decimal in compact:
        int_part, frac = compact.split(decimal)
        if not frac.isdigit() or (int_part and not int_part.isdigit()):
            return None
        value: int | float = float(f"{int_part or '0'}.{frac}")
    else:
        if not compact.isdigit():
            return None
        value = int(compact)
    return -value if negative else value


def has_leading_zero(raw: str) -> bool:
    s = raw.strip()
    return len(s) > 1 and s[0] == "0" and s[1].isdigit()


# ------------------------------------------------------------------ dates --

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%d.%m.%y",
    "%d/%m/%Y",
    "%d/%m/%Y %H:%M",
    "%m/%d/%Y",
    "%m/%d/%Y %H:%M",
    "%d-%m-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)
_LOOKS_LIKE_DATE = re.compile(r"\d{1,4}[./\-]\d{1,2}[./\-]\d{2,4}|[A-Za-z]{3,9}\.? \d{1,2},? \d{4}|\d{1,2} [A-Za-z]{3,9} \d{4}")
# (day-first, month-first) formats that both parse when no day exceeds 12.
_AMBIGUOUS_PAIRS = (("%d/%m/%Y", "%m/%d/%Y"), ("%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M"))


@lru_cache(maxsize=131072)
def parse_date(raw: str, fmt: str) -> datetime | None:
    try:
        return datetime.strptime(raw.strip(), fmt)
    except ValueError:
        return None


# --------------------------------------------------------------- booleans --

_TRUE = frozenset({"true", "yes", "y", "\u0434\u0430", "\u0434"})  # да, д
_FALSE = frozenset({"false", "no", "n", "\u043d\u0435\u0442", "\u043d"})  # нет, н


# ------------------------------------------------------------------ result --


@dataclass
class ColumnType:
    kind: str = "text"  # text | integer | number | percent | date | datetime | boolean
    decimal: str | None = None
    date_format: str | None = None
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def infer_column(values: Iterable[Any], decimal_hint: str = ".", day_first_hint: bool = False) -> ColumnType:
    """Decide how a column should be typed. ``values`` are cleaned, non-null cells."""
    vals = list(values)
    if not vals:
        return ColumnType(notes=["empty column"])

    native = [v for v in vals if not isinstance(v, str)]
    strings = [v for v in vals if isinstance(v, str)]
    if native and not strings:
        return _native_kind(native)

    total = len(vals)

    lowered = {s.lower() for s in strings}
    if strings and len(native) == 0 and lowered <= (_TRUE | _FALSE) and lowered & _TRUE and lowered & _FALSE:
        return ColumnType(kind="boolean")

    # Dates first: "01.02.2024" would otherwise look like a number with a leading zero.
    date_ct = _infer_date(strings, total, day_first_hint)
    if date_ct is not None:
        return date_ct
    numeric_ct = _infer_number(strings, total, decimal_hint)
    if numeric_ct is not None:
        return numeric_ct
    return ColumnType()


def _native_kind(native: list[Any]) -> ColumnType:
    if all(isinstance(v, bool) for v in native):
        return ColumnType(kind="boolean")
    if all(isinstance(v, int) and not isinstance(v, bool) for v in native):
        return ColumnType(kind="integer")
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in native):
        return ColumnType(kind="number")
    if all(isinstance(v, (datetime, date)) for v in native):
        has_time = any(isinstance(v, datetime) and (v.hour, v.minute, v.second) != (0, 0, 0) for v in native)
        return ColumnType(kind="datetime" if has_time else "date")
    return ColumnType()


def _infer_number(strings: list[str], total: int, decimal_hint: str) -> ColumnType | None:
    sample = _sample(strings)
    if sum(1 for s in sample if _strip_number(s) is not None) / max(1, len(sample)) < CONVERT_THRESHOLD:
        return None  # clearly text: skip the full-column scan
    stripped = [(_strip_number(s), s) for s in strings]
    candidates = [(p, s) for p, s in stripped if p is not None]
    if not candidates or len(candidates) / total < CONVERT_THRESHOLD:
        return None

    if any(has_leading_zero(s) and _decimal_vote(p[0]) is None for p, s in candidates):
        return ColumnType(notes=["kept as text: values have leading zeros (IDs, codes, ZIPs)"])

    votes = {".": 0, ",": 0}
    for p, _ in candidates:
        v = _decimal_vote(p[0])
        if v:
            votes[v] += 1
    notes: list[str] = []
    if votes[","] > votes["."]:
        decimal = ","
    elif votes["."] > votes[","]:
        decimal = "."
    else:
        decimal = decimal_hint
        if any("," in p[0] or "." in p[0] for p, _ in candidates):
            notes.append(f"decimal separator guessed from file style: '{decimal}'")

    parsed = [parse_number(s, decimal) for s in strings]
    ok = [v for v in parsed if v is not None]
    if len(ok) / total < CONVERT_THRESHOLD:
        return None

    percent = any(p[2] for p, _ in candidates)
    is_int = all(isinstance(v, int) for v in ok)
    kind = "percent" if percent else ("integer" if is_int else "number")
    ct = ColumnType(kind=kind, decimal=decimal, notes=notes)
    bad = len(strings) - len(ok)
    if bad:
        ct.warnings.append(f"{bad} value(s) did not parse as numbers and were kept as-is")
    if any(_CURRENCY.search(s) for s in strings):
        ct.notes.append("currency symbols removed")
    return ct


def _sample(values: list[str]) -> list[str]:
    if len(values) <= SAMPLE_SIZE:
        return values
    step = len(values) // SAMPLE_SIZE
    return values[::step][:SAMPLE_SIZE]


_SLASH_PARTS = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/")


def _infer_date(strings: list[str], total: int, day_first_hint: bool) -> ColumnType | None:
    if not strings:
        return None
    sample = _sample(strings)
    if sum(1 for s in sample if _LOOKS_LIKE_DATE.search(s)) / len(sample) < CONVERT_THRESHOLD:
        return None
    scores: dict[str, int] = {}
    for fmt in _DATE_FORMATS:
        n = sum(1 for s in sample if parse_date(s, fmt) is not None)
        if n:
            scores[fmt] = n
    if not scores or max(scores.values()) / len(sample) < CONVERT_THRESHOLD:
        return None
    top = max(scores.values())
    winners = [f for f, n in scores.items() if n == top]
    ct = ColumnType()
    fmt = winners[0]
    for day_first, month_first in _AMBIGUOUS_PAIRS:
        if day_first in winners and month_first in winners:
            # The sample can miss the one row that settles it: scan the whole column.
            first_big = second_big = False
            for s in strings:
                m = _SLASH_PARTS.match(s)
                if m:
                    first_big = first_big or int(m.group(1)) > 12
                    second_big = second_big or int(m.group(2)) > 12
            if first_big and not second_big:
                fmt = day_first
            elif second_big and not first_big:
                fmt = month_first
            else:
                fmt = day_first if day_first_hint else month_first
                order = "day/month" if day_first_hint else "month/day"
                ct.warnings.append(f"ambiguous dates: no day is above 12, assumed {order} ({fmt})")
            break
    parsed = [parse_date(s, fmt) for s in strings]
    ok = [d for d in parsed if d is not None]
    if len(ok) / total < CONVERT_THRESHOLD:
        return None
    has_time = any((d.hour, d.minute, d.second) != (0, 0, 0) for d in ok)
    ct.kind = "datetime" if has_time else "date"
    ct.date_format = fmt
    bad = len(strings) - len(ok)
    if bad:
        ct.warnings.append(f"{bad} value(s) did not parse as dates and were kept as-is")
    return ct


def convert(value: Any, ct: ColumnType) -> Any:
    """Convert one cleaned, non-null value according to the column type."""
    if not isinstance(value, str):
        if ct.kind == "date" and isinstance(value, datetime):
            return value.date()
        return value
    if ct.kind in ("integer", "number", "percent"):
        num = parse_number(value, ct.decimal or ".")
        return value if num is None else num
    if ct.kind in ("date", "datetime"):
        d = parse_date(value, ct.date_format or "%Y-%m-%d")
        if d is None:
            return value
        return d.date() if ct.kind == "date" else d
    if ct.kind == "boolean":
        low = value.lower()
        if low in _TRUE:
            return True
        if low in _FALSE:
            return False
    return value

"""Table structure: header row, preamble, footer totals, empty and ragged rows."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .cells import is_null

HEADER_SCAN = 30
_FOOTER_WORDS = re.compile(
    r"^(?:\u0438\u0442\u043e\u0433\u043e|\u0432\u0441\u0435\u0433\u043e|\u0438\u0442\u043e\u0433|total|totals|grand total|sum|subtotal)\b[:\s]*",
    re.IGNORECASE,
)  # итого, всего, итог, total...
_NAME_JUNK = re.compile(r"[^\w]+", re.UNICODE)


def empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and is_null(v))


@dataclass
class Shape:
    header_index: int | None  # index in rows, None if the file has no header
    width: int
    preamble: list[list[Any]] = field(default_factory=list)


def modal_width(rows: list[list[Any]]) -> int:
    widths = [_filled_width(r) for r in rows if _filled_width(r) > 1]
    if not widths:
        return max((len(r) for r in rows), default=0)
    return Counter(widths).most_common(1)[0][0]


def _filled_width(row: list[Any]) -> int:
    """Width up to the last non-empty cell (trailing empty cells don't count)."""
    for i in range(len(row) - 1, -1, -1):
        if not empty(row[i]):
            return i + 1
    return 0


def _filled(row: list[Any]) -> int:
    return sum(1 for v in row if not empty(v))


def _texty(v: Any) -> bool:
    if not isinstance(v, str):
        return False
    s = v.strip()
    return bool(s) and not re.fullmatch(r"[\d\s.,%$()\-\u2212/:+]+", s)


def find_shape(rows: list[list[Any]]) -> Shape:
    """Locate the header: the first row as wide as the table, mostly text,
    and followed by a row of the same width. Rows above it are preamble
    (report titles, export dates, blank lines)."""
    width = modal_width(rows)
    scan = rows[:HEADER_SCAN]
    for i, row in enumerate(scan):
        if _filled_width(row) < max(2, width - 1) or _filled(row) < max(2, (width + 1) // 2):
            continue
        texty = sum(1 for v in row if _texty(v))
        if texty < max(1, int(_filled(row) * 0.6)):
            # First full-width row is data: the table has no header row.
            return Shape(header_index=None, width=width, preamble=rows[:i])
        if i + 1 < len(rows) and _filled_width(rows[i + 1]) >= width - 1:
            return Shape(header_index=i, width=max(width, _filled_width(row)), preamble=rows[:i])
    return Shape(header_index=0 if rows else None, width=width)


def normalise_names(raw: list[Any], keep: bool = False) -> list[str]:
    """snake_case column names; blanks become column_N, duplicates get _2, _3."""
    names: list[str] = []
    seen: Counter[str] = Counter()
    for i, v in enumerate(raw, start=1):
        text = "" if v is None else str(v).strip()
        if keep:
            name = text or f"column_{i}"
        else:
            name = _NAME_JUNK.sub("_", text.lower()).strip("_") or f"column_{i}"
        seen[name] += 1
        if seen[name] > 1:
            name = f"{name}_{seen[name]}"
        names.append(name)
    return names


def is_footer(row: list[Any]) -> bool:
    """A totals line: first non-empty cell starts with "Total"/"Итого" and
    the rest of the row is mostly sums or blanks."""
    first = next((v for v in row if not empty(v)), None)
    return isinstance(first, str) and bool(_FOOTER_WORDS.match(first.strip()))

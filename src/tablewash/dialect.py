"""Delimiter detection and CSV parsing."""

from __future__ import annotations

import csv
import io
from collections import Counter

CANDIDATES = (",", ";", "\t", "|")
_NAMES = {",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe"}
SAMPLE_LINES = 200


def delimiter_name(delimiter: str) -> str:
    return _NAMES.get(delimiter, repr(delimiter))


def detect_delimiter(text: str) -> str:
    """Pick the delimiter that splits most sample rows into the same width.

    Each candidate is scored by how many rows share the most common width
    (preamble and footer lines are naturally outvoted), multiplied by that
    width so a delimiter that never appears (width 1) cannot win.
    """
    lines = [ln for ln in text.splitlines() if ln.strip()][:SAMPLE_LINES]
    if not lines:
        return ","
    sample = "\n".join(lines)
    best, best_score = ",", -1.0
    for delim in CANDIDATES:
        widths = [len(row) for row in csv.reader(io.StringIO(sample), delimiter=delim) if row]
        if not widths:
            continue
        width, count = Counter(widths).most_common(1)[0]
        if width < 2:
            continue
        score = count * (1 + min(width, 50) / 100)
        if score > best_score:
            best, best_score = delim, score
    return best


def parse_rows(text: str, delimiter: str) -> list[list[str]]:
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    return [row for row in reader]

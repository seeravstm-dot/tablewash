"""Write a washed table as CSV, JSON or JSON Lines."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, TextIO

from .pipeline import Table

FORMATS = ("csv", "json", "jsonl")


def _csv_value(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return _plain_float(v)
    return str(v)


def _plain_float(v: float) -> str:
    """Shortest round-trip repr without scientific notation."""
    text = repr(v)
    if "e" in text or "E" in text:
        text = f"{v:.15f}".rstrip("0").rstrip(".")
    return text


def _json_value(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    return v


def write_table(table: Table, out: TextIO, fmt: str = "csv") -> None:
    if fmt == "csv":
        w = csv.writer(out, lineterminator="\n")
        w.writerow(table.columns)
        for r in table.rows:
            w.writerow([_csv_value(v) for v in r])
    elif fmt == "json":
        records = [{c: _json_value(v) for c, v in zip(table.columns, r)} for r in table.rows]
        json.dump(records, out, ensure_ascii=False, indent=2)
        out.write("\n")
    elif fmt == "jsonl":
        for r in table.rows:
            out.write(json.dumps({c: _json_value(v) for c, v in zip(table.columns, r)}, ensure_ascii=False))
            out.write("\n")
    else:
        raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")


def to_string(table: Table, fmt: str = "csv") -> str:
    buf = io.StringIO()
    write_table(table, buf, fmt)
    return buf.getvalue()


def save(table: Table, path: str | Path, fmt: str = "csv") -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        write_table(table, fh, fmt)

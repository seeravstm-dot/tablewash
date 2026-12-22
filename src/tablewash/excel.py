"""Read the first (or a named) worksheet of an .xlsx file into rows."""

from __future__ import annotations

from datetime import datetime, time
from pathlib import Path
from typing import Any


def read_workbook(path: Path, sheet: str | None = None) -> tuple[list[list[Any]], str]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise RuntimeError("Reading Excel files needs openpyxl: pip install openpyxl") from exc

    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet is None:
            ws = wb.worksheets[0]
        elif sheet in wb.sheetnames:
            ws = wb[sheet]
        else:
            raise ValueError(f"sheet {sheet!r} not found; available: {', '.join(wb.sheetnames)}")
        rows: list[list[Any]] = []
        for row in ws.iter_rows(values_only=True):
            rows.append([_cell(v) for v in row])
        return rows, ws.title
    finally:
        wb.close()


def _cell(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, time):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer() and abs(v) < 2**53:
        return int(v)
    if isinstance(v, datetime):
        return v
    if isinstance(v, (int, float, bool)):
        return v
    return str(v)

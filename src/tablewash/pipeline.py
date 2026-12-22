"""The washing pipeline: bytes or workbook in, typed table plus a report out."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cells import clean_cell, is_null
from .dialect import delimiter_name, detect_delimiter, parse_rows
from .encoding import decode_bytes
from .infer import ColumnType, convert, infer_column
from .structure import empty, find_shape, is_footer, normalise_names

EXCEL_SUFFIXES = {".xlsx", ".xlsm"}


@dataclass
class ColumnReport:
    name: str
    original: str
    type: ColumnType
    nulls: int = 0
    values: int = 0


@dataclass
class Report:
    source: str
    file_format: str = "csv"
    encoding: str | None = None
    encoding_confidence: str | None = None
    delimiter: str | None = None
    sheet: str | None = None
    header_row: int | None = None  # 1-based line/row number in the source
    rows_in: int = 0
    rows_out: int = 0
    columns: list[ColumnReport] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.warnings

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "format": self.file_format,
            "encoding": self.encoding,
            "encoding_confidence": self.encoding_confidence,
            "delimiter": delimiter_name(self.delimiter) if self.delimiter else None,
            "sheet": self.sheet,
            "header_row": self.header_row,
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "columns": [
                {
                    "name": c.name,
                    "original": c.original,
                    "type": c.type.kind,
                    "decimal": c.type.decimal,
                    "date_format": c.type.date_format,
                    "values": c.values,
                    "nulls": c.nulls,
                    "notes": c.type.notes,
                    "warnings": c.type.warnings,
                }
                for c in self.columns
            ],
            "fixes": self.fixes,
            "warnings": self.warnings,
        }


@dataclass
class Table:
    columns: list[str]
    rows: list[list[Any]]
    report: Report


@dataclass
class Options:
    encoding: str | None = None
    delimiter: str | None = None
    sheet: str | None = None
    header: bool | None = None  # None = detect, False = file has no header row
    keep_names: bool = False
    keep_footer: bool = False
    dedupe: bool = False
    day_first: bool | None = None  # None = guess from file style


def wash_file(path: str | Path, options: Options | None = None) -> Table:
    path = Path(path)
    opts = options or Options()
    if path.suffix.lower() in EXCEL_SUFFIXES:
        from .excel import read_workbook

        rows, sheet = read_workbook(path, opts.sheet)
        report = Report(source=str(path), file_format="xlsx", sheet=sheet)
        return _wash_rows(rows, report, opts, decimal_hint=".", day_first_hint=_day_first(opts, True))
    return wash_bytes(path.read_bytes(), source=str(path), options=opts)


def wash_bytes(data: bytes, source: str = "<bytes>", options: Options | None = None) -> Table:
    opts = options or Options()
    decoded = decode_bytes(data, opts.encoding)
    report = Report(source=source, encoding=decoded.encoding, encoding_confidence=decoded.confidence)
    if decoded.encoding == "utf-8-sig":
        report.fixes.append("removed the UTF-8 byte order mark (BOM)")
    elif decoded.encoding not in ("utf-8", "ascii"):
        report.fixes.append(f"re-encoded from {decoded.encoding} to utf-8")
    delimiter = opts.delimiter or detect_delimiter(decoded.text)
    report.delimiter = delimiter
    rows: list[list[Any]] = parse_rows(decoded.text, delimiter)
    # Semicolon files come from locales that write "1 234,56" and "31.12.2024".
    european = delimiter == ";" or decoded.encoding in ("cp1251", "cp1252", "koi8-r")
    return _wash_rows(rows, report, opts, decimal_hint="," if european else ".", day_first_hint=_day_first(opts, european))


def _day_first(opts: Options, default: bool) -> bool:
    return default if opts.day_first is None else opts.day_first


def _wash_rows(rows: list[list[Any]], report: Report, opts: Options, decimal_hint: str, day_first_hint: bool) -> Table:
    report.rows_in = len(rows)
    invisible_fixed = 0
    cleaned: list[list[Any]] = []
    for row in rows:
        out = []
        for v in row:
            if isinstance(v, str):
                c = clean_cell(v)
                if c != v.strip():
                    invisible_fixed += 1
                out.append(c)
            else:
                out.append(v)
        cleaned.append(out)
    if invisible_fixed:
        report.fixes.append(f"removed invisible characters / extra whitespace in {invisible_fixed} cell(s)")

    shape = find_shape(cleaned)
    if opts.header is False:
        shape.header_index = None
    start = 0 if shape.header_index is None else shape.header_index
    if shape.preamble:
        report.fixes.append(f"skipped {len(shape.preamble)} line(s) above the header (titles, export notes)")

    if shape.header_index is None:
        header_raw: list[Any] = [None] * shape.width
        body = cleaned[len(shape.preamble):]
        report.header_row = None
        reason = "header row disabled" if opts.header is False else "no header row found"
        report.fixes.append(f"{reason}: columns named column_1..column_N")
    else:
        header_raw = cleaned[start]
        body = cleaned[start + 1:]
        report.header_row = start + 1

    width = max(shape.width, len(header_raw))
    header_raw = list(header_raw) + [None] * (width - len(header_raw))

    # Drop fully empty rows.
    before = len(body)
    body = [r for r in body if any(not empty(v) for v in r)]
    if before - len(body):
        report.fixes.append(f"dropped {before - len(body)} empty row(s)")

    # Footer totals at the end of the table.
    if not opts.keep_footer:
        footers = []
        while body and is_footer(body[-1]):
            footers.append(body.pop())
        if footers:
            labels = ", ".join(repr(next(v for v in r if not empty(v))) for r in reversed(footers))
            report.fixes.append(f"removed {len(footers)} totals row(s) at the end: {labels}")

    # Ragged rows: pad short rows, report rows that are too long.
    long_rows = 0
    fixed_rows: list[list[Any]] = []
    for r in body:
        if len(r) < width:
            r = r + [None] * (width - len(r))
        elif len(r) > width:
            extra = [v for v in r[width:] if not empty(v)]
            if extra:
                long_rows += 1
                width_needed = len(r)
                header_raw += [None] * (width_needed - width)
                fixed_rows = [x + [None] * (width_needed - width) for x in fixed_rows]
                width = width_needed
            else:
                r = r[:width]
        fixed_rows.append(r)
    body = fixed_rows
    if long_rows:
        report.warnings.append(f"{long_rows} row(s) had more cells than the header (unquoted delimiter inside a value?) - extra columns added")

    # Drop columns that are empty everywhere, header included.
    keep_idx = [i for i in range(width) if not empty(header_raw[i]) or any(not empty(r[i]) for r in body)]
    if len(keep_idx) < width:
        report.fixes.append(f"dropped {width - len(keep_idx)} empty column(s)")
    header_raw = [header_raw[i] for i in keep_idx]
    body = [[r[i] for i in keep_idx] for r in body]

    names = normalise_names(header_raw, keep=opts.keep_names)
    renamed = sum(1 for n, raw in zip(names, header_raw) if raw is not None and n != str(raw).strip())
    if renamed and not opts.keep_names:
        report.fixes.append(f"normalised {renamed} column name(s) to snake_case")

    # Nulls to None, then infer and convert each column.
    for r in body:
        for i, v in enumerate(r):
            if isinstance(v, str) and is_null(v):
                r[i] = None

    for ci, name in enumerate(names):
        column = [r[ci] for r in body]
        present = [v for v in column if v is not None]
        ct = infer_column(present, decimal_hint=decimal_hint, day_first_hint=day_first_hint)
        if ct.kind != "text":
            for r in body:
                if r[ci] is not None:
                    r[ci] = convert(r[ci], ct)
        original = "" if header_raw[ci] is None else str(header_raw[ci])
        report.columns.append(ColumnReport(name=name, original=original, type=ct, nulls=len(column) - len(present), values=len(present)))
        report.warnings.extend(f"{name}: {w}" for w in ct.warnings)

    if opts.dedupe:
        seen: set[tuple] = set()
        unique = []
        for r in body:
            key = tuple(map(repr, r))
            if key not in seen:
                seen.add(key)
                unique.append(r)
        if len(unique) < len(body):
            report.fixes.append(f"removed {len(body) - len(unique)} duplicate row(s)")
        body = unique

    report.rows_out = len(body)
    return Table(columns=names, rows=body, report=report)

"""Human-readable report: rich tables when available, plain text otherwise."""

from __future__ import annotations

import sys
from typing import Any

from .dialect import delimiter_name
from .pipeline import Report, Table

_TYPE_STYLE = {
    "integer": "cyan",
    "number": "cyan",
    "percent": "cyan",
    "date": "magenta",
    "datetime": "magenta",
    "boolean": "yellow",
    "text": "white",
}


def _detected(report: Report) -> list[tuple[str, str]]:
    items = [("source", report.source)]
    if report.file_format == "xlsx":
        items.append(("sheet", report.sheet or ""))
    else:
        items.append(("encoding", f"{report.encoding} ({report.encoding_confidence})"))
        items.append(("delimiter", delimiter_name(report.delimiter or ",")))
    items.append(("header row", str(report.header_row) if report.header_row else "none"))
    items.append(("rows", f"{report.rows_in} in -> {report.rows_out} out"))
    return items


def _detail(col: Any) -> str:
    bits = []
    if col.type.decimal and col.type.kind in ("number", "percent"):
        bits.append(f"decimal '{col.type.decimal}'")
    if col.type.date_format:
        bits.append(col.type.date_format)
    bits.extend(col.type.notes)
    return "; ".join(bits)


def print_report(table: Table, stream: Any = None) -> None:
    stream = stream or sys.stderr
    try:
        from rich.console import Console
        from rich.table import Table as RichTable
    except ImportError:  # pragma: no cover - rich is a declared dependency
        _print_plain(table, stream)
        return

    console = Console(file=stream, highlight=False)
    r = table.report
    head = RichTable.grid(padding=(0, 2))
    head.add_column(style="bold")
    head.add_column()
    for k, v in _detected(r):
        head.add_row(k, v)
    console.print()
    console.print("[bold]tablewash[/bold] - detected", style="green")
    console.print(head)

    cols = RichTable(show_edge=False, header_style="bold", pad_edge=False)
    cols.add_column("column")
    cols.add_column("from")
    cols.add_column("type")
    cols.add_column("values", justify="right")
    cols.add_column("empty", justify="right")
    cols.add_column("details")
    for c in r.columns:
        style = _TYPE_STYLE.get(c.type.kind, "white")
        original = c.original if c.original != c.name else ""
        cols.add_row(c.name, original, f"[{style}]{c.type.kind}[/{style}]", str(c.values), str(c.nulls), _detail(c))
    console.print()
    console.print(cols)

    if r.fixes:
        console.print()
        console.print("[bold green]fixed[/bold green]")
        for f in r.fixes:
            console.print(f"  [green]+[/green] {f}")
    if r.warnings:
        console.print()
        console.print("[bold yellow]needs a look[/bold yellow]")
        for w in r.warnings:
            console.print(f"  [yellow]![/yellow] {w}")
    console.print()


def _print_plain(table: Table, stream: Any) -> None:
    r = table.report
    print("tablewash - detected", file=stream)
    for k, v in _detected(r):
        print(f"  {k:<11} {v}", file=stream)
    print("", file=stream)
    for c in r.columns:
        print(f"  {c.name:<24} {c.type.kind:<9} {c.values:>7} values {c.nulls:>5} empty  {_detail(c)}", file=stream)
    for f in r.fixes:
        print(f"  + {f}", file=stream)
    for w in r.warnings:
        print(f"  ! {w}", file=stream)

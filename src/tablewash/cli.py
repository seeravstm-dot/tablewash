"""Command line interface: ``tablewash INPUT [options]``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .pipeline import Options, wash_file
from .render import print_report
from .writers import FORMATS, save, write_table

EXIT_OK, EXIT_WARN, EXIT_ERROR = 0, 1, 2

_DELIMS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tablewash",
        description="Turn a messy CSV or Excel export into clean, typed data - and tell you exactly what changed.",
    )
    p.add_argument("input", help="CSV/TSV/TXT or .xlsx file")
    p.add_argument("-o", "--output", help="output file (default: <input>.clean.<format>; '-' for stdout)")
    p.add_argument("-f", "--format", choices=FORMATS, default=None, help="output format (default: from -o extension, else csv)")
    p.add_argument("--report-json", metavar="FILE", help="also write the full report as JSON ('-' for stdout)")
    p.add_argument("--check", action="store_true", help="don't write data; exit 1 if anything needs a human look (CI mode)")
    p.add_argument("--dry-run", action="store_true", help="show the report without writing output")
    p.add_argument("-q", "--quiet", action="store_true", help="no report on stderr")
    g = p.add_argument_group("overrides")
    g.add_argument("--encoding", help="force input encoding, e.g. cp1251")
    g.add_argument("--delimiter", choices=sorted(_DELIMS), help="force delimiter")
    g.add_argument("--sheet", help="worksheet name for .xlsx (default: first)")
    g.add_argument("--no-header", action="store_true", help="file has no header row")
    g.add_argument("--keep-names", action="store_true", help="keep column names as they are (no snake_case)")
    g.add_argument("--keep-footer", action="store_true", help="keep 'Total'/'Итого' rows at the end")
    g.add_argument("--dedupe", action="store_true", help="remove exact duplicate rows")
    dates = g.add_mutually_exclusive_group()
    dates.add_argument("--day-first", dest="day_first", action="store_const", const=True, help="read 03/04/2024 as 3 April")
    dates.add_argument("--month-first", dest="day_first", action="store_const", const=False, help="read 03/04/2024 as March 4")
    p.add_argument("--version", action="version", version=f"tablewash {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    src = Path(args.input)
    if not src.exists():
        print(f"tablewash: no such file: {src}", file=sys.stderr)
        return EXIT_ERROR

    opts = Options(
        encoding=args.encoding,
        delimiter=_DELIMS.get(args.delimiter) if args.delimiter else None,
        sheet=args.sheet,
        header=False if args.no_header else None,
        keep_names=args.keep_names,
        keep_footer=args.keep_footer,
        dedupe=args.dedupe,
        day_first=args.day_first,
    )
    try:
        table = wash_file(src, opts)
    except (OSError, ValueError, UnicodeDecodeError, LookupError, RuntimeError) as exc:
        print(f"tablewash: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if not args.quiet:
        print_report(table)

    if args.report_json:
        payload = json.dumps(table.report.to_dict(), ensure_ascii=False, indent=2)
        if args.report_json == "-":
            print(payload)
        else:
            Path(args.report_json).write_text(payload + "\n", encoding="utf-8")

    if args.check:
        return EXIT_OK if table.report.ok else EXIT_WARN
    if args.dry_run:
        return EXIT_OK

    fmt = args.format
    out = args.output
    if fmt is None:
        fmt = Path(out).suffix.lstrip(".").lower() if out and out != "-" and Path(out).suffix.lstrip(".").lower() in FORMATS else "csv"
    if out == "-":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        write_table(table, sys.stdout, fmt)
    else:
        target = Path(out) if out else src.with_name(f"{src.stem}.clean.{fmt}")
        save(table, target, fmt)
        if not args.quiet:
            print(f"wrote {table.report.rows_out} rows -> {target}", file=sys.stderr)
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

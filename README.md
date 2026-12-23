<h1 align="center">tablewash</h1>

<p align="center">
  <b>Messy CSV or Excel export in. Clean, typed data out. And a report of every single change.</b>
</p>

<p align="center">
  <a href="https://github.com/seeravstm-dot/tablewash/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/seeravstm-dot/tablewash/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Tests" src="https://img.shields.io/badge/tests-54%20passing-brightgreen">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

```bash
pip install git+https://github.com/seeravstm-dot/tablewash
tablewash export.csv          # -> export.clean.csv + a report of what was fixed
```

---

## Why this exists?

Every data job starts the same way. Someone sends you "just a CSV" and you spend the next hour on things that have nothing to do with the actual job:

- It is in **cp1251 / Windows-1252 / UTF-16**, so the first open shows `ÐŸÑ€Ð¾Ð´Ð°Ð¶Ð¸`.
- The delimiter is `;`, because the exporting machine had a European locale.
- Numbers look like `1 234,56`, `$1,234.50` or `(250.00)` - and a naive parser reads them as text or, worse, as the wrong number.
- The first three lines are a **report title**, an export date and a blank line. The real header is on line 4.
- The last line is **"Total"** (or "Итого"), which will happily double your sums.
- Dates are `03.12.2024` in one file and `03/12/2024` in another - and you can't tell if that's March or December.
- Article numbers like `00123` silently become `123` the moment you load them.
- Invisible non-breaking spaces and zero-width characters make `"Acme Corp" != "Acme Corp"`.

`tablewash` fixes all of that in one command, **without guessing silently**. Every conversion is either certain or reported, and anything that doesn't parse is kept exactly as it was and counted - nothing is ever dropped without a line in the report.

### How is it different?

| | `tablewash` | `pandas.read_csv` | CleverCSV | csvkit `csvclean` |
|---|---|---|---|---|
| Detects encoding (cp1251, UTF-16, BOM) | yes | you pass it | partial | you pass it |
| Detects delimiter | yes | you pass it | **yes** (its focus) | no |
| Skips report titles above the header | yes | you pass `skiprows` | no | no |
| Removes "Total" rows at the end | yes, and says so | no | no | no |
| Decimal comma, thousands spaces, `$`, `(neg)`, `%` | yes, per column | one global setting | no | no |
| Day/month order | detected, ambiguity reported | you pass `dayfirst` | no | no |
| Keeps `00123` as text | yes | no, becomes `123` | n/a | n/a |
| Excel `.xlsx` input | yes | separate function | no | separate tool |
| Report of every change + CI exit code | yes | no | no | partial |

`tablewash` doesn't replace pandas - it gets the file into a state where `pd.read_csv("x.clean.csv")` just works.

---

## Quick start

```bash
pip install git+https://github.com/seeravstm-dot/tablewash

tablewash export.csv                    # writes export.clean.csv
tablewash report.xlsx -o clean.json     # Excel in, JSON out
tablewash data.csv --check              # CI mode: exit 1 if something needs a human look
```

Try it on the bundled messy files:

```bash
git clone https://github.com/seeravstm-dot/tablewash && cd tablewash
pip install -e .
tablewash examples/accounting_export.csv -o -
```

---

## What it looks like

`examples/accounting_export.csv` is a typical ERP export: cp1251, semicolons, a title block on top, decimal commas with non-breaking-space thousands, a dash for "no value" and a totals row at the bottom.

```text
Отчет по продажам;;;;;;
Период: 01.12.2024 - 31.12.2024;;;;;;
;;;;;;
Дата;Артикул;Товар;Кол-во;Цена, руб;Сумма, руб;Оплачено
03.12.2024;00123;Кабель ВВГ 3х2,5;12;1 250,50;15 006,00;да
21.12.2024;01002;Розетка двойная;25;-;-;нет
...
Итого;;;180;;44 742,00;
```

```text
$ tablewash examples/accounting_export.csv

tablewash - detected
source      examples/accounting_export.csv
encoding    cp1251 (high)
delimiter   semicolon
header row  4
rows        11 in -> 5 out

column    │ from       │ type    │ values │ empty │ details
──────────┼────────────┼─────────┼────────┼───────┼────────────────────────────────────────
дата      │ Дата       │ date    │      5 │     0 │ %d.%m.%Y
артикул   │ Артикул    │ text    │      5 │     0 │ kept as text: values have leading zeros
товар     │ Товар      │ text    │      5 │     0 │
кол_во    │ Кол-во     │ integer │      5 │     0 │
цена_руб  │ Цена, руб  │ number  │      4 │     1 │ decimal ','
сумма_руб │ Сумма, руб │ number  │      4 │     1 │ decimal ','
оплачено  │ Оплачено   │ boolean │      5 │     0 │

fixed
  + re-encoded from cp1251 to utf-8
  + removed invisible characters / extra whitespace in 7 cell(s)
  + skipped 3 line(s) above the header (titles, export notes)
  + dropped 1 empty row(s)
  + removed 1 totals row(s) at the end: 'Итого'
  + normalised 7 column name(s) to snake_case

wrote 5 rows -> examples/accounting_export.clean.csv
```

The output is plain UTF-8 CSV with ISO dates, dot decimals and real booleans:

```csv
дата,артикул,товар,кол_во,цена_руб,сумма_руб,оплачено
2024-12-03,00123,"Кабель ВВГ 3х2,5",12,1250.5,15006.0,true
2024-12-03,00124,Автомат 16А,40,389.9,15596.0,true
2024-12-14,00977,Щиток ЩРН-12,3,2100.0,6300.0,false
2024-12-21,01002,Розетка двойная,25,,,false
2024-12-28,01003,Кабель-канал 25х16,100,78.4,7840.0,true
```

A US-style file with a BOM, dollar amounts, accounting negatives and percentages:

```text
$ tablewash examples/us_sales.csv -o -
...
amount     │ Amount     │ number  │ 5 │ 0 │ decimal '.'; currency symbols removed
discount   │ Discount   │ percent │ 5 │ 0 │ decimal '.'
notes_2    │ Notes      │ text    │ 1 │ 4 │

order_id,order_date,customer,amount,discount,notes,notes_2
A-1001,2024-03-14,Acme Corp,1234.5,10,rush,
A-1003,2024-03-15,Initech,-250.0,12.5,refund,
```

When it can't be sure, it tells you instead of guessing quietly:

```text
$ tablewash dates.csv --check
needs a look
  ! when: ambiguous dates: no day is above 12, assumed month/day (%m/%d/%Y)
$ echo $?
1
```

Fix it with `--day-first` or `--month-first`.

---

## Use it from Python

```python
from tablewash import wash_file, save

table = wash_file("export.csv")
print(table.columns)                 # ['дата', 'артикул', ...]
print(table.rows[0])                 # [datetime.date(2024, 12, 3), '00123', ...]
print(table.report.to_dict())        # everything that was detected and changed

save(table, "clean.json", fmt="json")
```

Straight into pandas:

```python
import pandas as pd
from tablewash import wash_file

t = wash_file("export.xlsx")
df = pd.DataFrame(t.rows, columns=t.columns)
```

---

## Options

| Flag | What it does |
|---|---|
| `-o FILE` / `-o -` | output file, or stdout |
| `-f csv\|json\|jsonl` | output format (default: from `-o` extension, else csv) |
| `--check` | don't write data; exit 1 if anything needs a look (for CI) |
| `--dry-run` | print the report only |
| `--report-json FILE` | the full machine-readable report |
| `--encoding cp1251` | force an encoding |
| `--delimiter semicolon` | force `comma`, `semicolon`, `tab` or `pipe` |
| `--sheet NAME` | worksheet for `.xlsx` (default: first) |
| `--no-header` | the file has no header row |
| `--day-first` / `--month-first` | settle ambiguous dates |
| `--keep-footer` | keep "Total" rows |
| `--keep-names` | don't snake_case column names |
| `--dedupe` | drop exact duplicate rows |

Exit codes: `0` ok, `1` something needs a look (`--check`), `2` error.

---

## How it decides (and why you can trust it)

- **A column is converted only when at least 95% of its non-empty values parse under one interpretation.** Otherwise it stays text.
- **Values that still don't parse are kept verbatim** and counted in the report. Nothing is dropped silently.
- **Decimal separator is decided per column** from unambiguous values (`12,5` votes for comma, `1,234.50` votes for dot). Only when every value is ambiguous does it fall back to the file style (semicolon files lean to decimal comma) - and the report says so.
- **Day/month order is checked against the whole column.** A single `25/03` settles it. If nothing settles it, you get a warning and an exit code, not a coin flip.
- **Leading zeros mean an identifier**, so `00123` stays `00123`.
- **Totals rows are removed only at the very end of the table** and listed in the report.
- Washing a washed file changes nothing (tested).

Speed: about **18,000 rows per second** in pure Python (100,000-row, 4.6 MB cp1251 export in 5.4 s on a laptop). No pandas, no numpy - three small dependencies: `charset-normalizer`, `openpyxl`, `rich`.

---

## Roadmap

- [ ] **Schema lock**: `tablewash learn` saves the detected types to `tablewash.lock`; `tablewash --check` then fails CI the day a supplier changes their export format.
- [ ] **Parquet and SQLite output** for loading straight into analytics.
- [ ] **Watch mode**: `tablewash watch inbox/` washes every file dropped into a folder.
- [ ] **In-browser version** (Pyodide): drop a file on a web page, nothing leaves your machine.

Star the repo to follow along, and open an issue with the ugliest export you have - real files make the best test cases.

---

## Development

```bash
pip install -e ".[dev]"
pytest                          # 54 tests
# CI: Linux + Windows on every push (Python 3.10, 3.12, 3.13); macOS weekly and on demand
python examples/make_examples.py
```

## License

[MIT](LICENSE) - Matvei Karyakin

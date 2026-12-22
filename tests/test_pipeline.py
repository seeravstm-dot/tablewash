import codecs
from datetime import date, datetime

from tablewash import Options, to_string, wash_bytes, wash_file
from tablewash.dialect import detect_delimiter
from tablewash.encoding import decode_bytes

NBSP = "\u00a0"

ACCOUNTING = "\r\n".join(
    [
        "Отчет по продажам;;;",
        "Период: декабрь 2024;;;",
        ";;;",
        "Дата;Артикул;Сумма, руб;Оплачено",
        f"03.12.2024;00123;15{NBSP}006,00;да",
        "14.12.2024;00977;6 300,50;нет",
        "21.12.2024;01002;-;нет",
        ";;;",
        "Итого;;21 306,50;",
    ]
) + "\r\n"


def test_encoding_cp1251_detected():
    d = decode_bytes(ACCOUNTING.encode("cp1251"))
    assert d.encoding == "cp1251"
    assert "Артикул" in d.text


def test_encoding_boms():
    assert decode_bytes(codecs.BOM_UTF8 + "a,b".encode()).encoding == "utf-8-sig"
    assert decode_bytes("a\tb\n1\t2".encode("utf-16")).encoding == "utf-16"


def test_delimiter_detection():
    assert detect_delimiter("a;b;c\n1;2,5;3\n4;5;6") == ";"
    assert detect_delimiter("a\tb\n1\t2\n") == "\t"
    assert detect_delimiter('name,note\n"Smith, J","a;b"\nLee,c\n') == ","
    assert detect_delimiter("x|y|z\n1|2|3\n") == "|"


def test_accounting_export_end_to_end():
    t = wash_bytes(ACCOUNTING.encode("cp1251"), source="export.csv")
    assert t.columns == ["дата", "артикул", "сумма_руб", "оплачено"]
    assert t.rows == [
        [date(2024, 12, 3), "00123", 15006.0, True],
        [date(2024, 12, 14), "00977", 6300.5, False],
        [date(2024, 12, 21), "01002", None, False],
    ]
    r = t.report
    assert r.header_row == 4 and r.delimiter == ";" and r.encoding == "cp1251"
    assert any("totals" in f and "Итого" in f for f in r.fixes)
    assert any("above the header" in f for f in r.fixes)
    assert r.ok


def test_csv_output_is_clean_utf8():
    out = to_string(wash_bytes(ACCOUNTING.encode("cp1251")))
    assert out.splitlines()[0] == "дата,артикул,сумма_руб,оплачено"
    assert out.splitlines()[1] == "2024-12-03,00123,15006.0,true"


def test_keep_footer_option():
    t = wash_bytes(ACCOUNTING.encode("cp1251"), options=Options(keep_footer=True))
    assert t.rows[-1][0] == "Итого"


def test_duplicate_and_blank_header_names():
    t = wash_bytes(b"Name,Name,,Total Amount\nA,B,x,1\n")
    assert t.columns == ["name", "name_2", "column_3", "total_amount"]


def test_empty_columns_and_rows_dropped():
    t = wash_bytes(b"a,,c\n1,,3\n,,\n4,,6\n")
    assert t.columns == ["a", "c"]
    assert t.rows == [[1, 3], [4, 6]]


def test_named_column_without_data_is_kept():
    t = wash_bytes(b"a,b,c\n1,,3\n4,,6\n")
    assert t.columns == ["a", "b", "c"]


def test_no_header_detected_for_numeric_first_row():
    t = wash_bytes(b"1,2.5,3\n4,5.5,6\n")
    assert t.columns == ["column_1", "column_2", "column_3"]
    assert t.rows[0] == [1, 2.5, 3]


def test_ragged_long_row_is_reported_not_lost():
    t = wash_bytes(b"a,b\n1,2\n3,4,unexpected\n")
    assert t.report.warnings
    assert t.rows[1][-1] == "unexpected"


def test_invisible_characters_removed():
    t = wash_bytes("name,city\n\u200bAcme\u00a0 Corp ,Paris\n".encode())
    assert t.rows[0][0] == "Acme Corp"


def test_dedupe():
    t = wash_bytes(b"a,b\n1,2\n1,2\n3,4\n", options=Options(dedupe=True))
    assert t.rows == [[1, 2], [3, 4]]
    assert any("duplicate" in f for f in t.report.fixes)


def test_washing_is_idempotent(tmp_path):
    first = to_string(wash_bytes(ACCOUNTING.encode("cp1251")))
    second = to_string(wash_bytes(first.encode("utf-8")))
    assert first == second


def test_excel_workbook(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["Monthly report"])
    ws.append([])
    ws.append(["SKU", "Qty", "Received", "Active"])
    ws.append(["0042", 10, datetime(2024, 12, 2), "yes"])
    ws.append(["0043", 5, datetime(2024, 12, 3), "no"])
    ws.append(["Total", 15, None, None])
    path = tmp_path / "stock.xlsx"
    wb.save(path)

    t = wash_file(path)
    assert t.report.sheet == "Data" and t.report.header_row == 3
    assert t.columns == ["sku", "qty", "received", "active"]
    assert t.rows == [["0042", 10, date(2024, 12, 2), True], ["0043", 5, date(2024, 12, 3), False]]

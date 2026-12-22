from datetime import date, datetime

import pytest

from tablewash.infer import convert, infer_column, parse_number


@pytest.mark.parametrize(
    "raw, decimal, expected",
    [
        ("1 234,56", ",", 1234.56),
        ("1\u00a0234,56", ",", 1234.56),
        ("1.234.567,8", ",", 1234567.8),
        ("$1,234.50", ".", 1234.5),
        ("(1 200)", ",", -1200),
        ("\u22125,5", ",", -5.5),
        ("12,5%", ",", 12.5),
        ("1 250,50 руб.", ",", 1250.5),
        ("EUR 99.90", ".", 99.9),
        ("42", ".", 42),
        (",5", ",", 0.5),
    ],
)
def test_parse_number_locales(raw, decimal, expected):
    assert parse_number(raw, decimal) == expected


@pytest.mark.parametrize("raw", ["+7 999 123-45-67", "12:30", "1.2.3", "abc", "1,23,4", "--5"])
def test_parse_number_rejects_non_numbers(raw):
    assert parse_number(raw, ".") is None


def test_comma_decimal_column_detected_from_values():
    ct = infer_column(["12,5", "3,75", "100"], decimal_hint=".")
    assert ct.kind == "number" and ct.decimal == ","


def test_dot_decimal_with_comma_thousands():
    ct = infer_column(["1,234.50", "980.00", "12,400.00"], decimal_hint=",")
    assert ct.decimal == "."
    assert [convert(v, ct) for v in ["1,234.50", "12,400.00"]] == [1234.5, 12400.0]


def test_ambiguous_thousands_falls_back_to_file_style():
    ct = infer_column(["1,234", "5,678"], decimal_hint=",")
    assert ct.decimal == "," and any("guessed" in n for n in ct.notes)


def test_leading_zeros_stay_text():
    ct = infer_column(["00123", "00977", "01002"])
    assert ct.kind == "text"
    assert "leading zeros" in ct.notes[0]


def test_one_bad_value_in_numbers_is_kept_and_reported():
    values = [str(i) for i in range(1, 40)] + ["see note"]
    ct = infer_column(values)
    assert ct.kind == "integer"
    assert ct.warnings and "kept as-is" in ct.warnings[0]
    assert convert("see note", ct) == "see note"


def test_mostly_text_column_is_not_converted():
    assert infer_column(["12", "apple", "pear", "plum"]).kind == "text"


def test_percent_column():
    ct = infer_column(["10%", "0%", "12.5%"])
    assert ct.kind == "percent"
    assert convert("12.5%", ct) == 12.5


def test_day_first_dates():
    ct = infer_column(["03.12.2024", "14.12.2024", "28.12.2024"])
    assert ct.kind == "date" and ct.date_format == "%d.%m.%Y"
    assert convert("03.12.2024", ct) == date(2024, 12, 3)


def test_month_first_resolved_by_day_above_12():
    ct = infer_column(["03/14/2024", "04/02/2024"], day_first_hint=True)
    assert ct.date_format == "%m/%d/%Y" and not ct.warnings


def test_ambiguous_dates_warn_and_follow_hint():
    ct = infer_column(["03/04/2024", "05/06/2024"], day_first_hint=True)
    assert ct.date_format == "%d/%m/%Y"
    assert ct.warnings and "ambiguous" in ct.warnings[0]
    ct2 = infer_column(["03/04/2024", "05/06/2024"], day_first_hint=False)
    assert ct2.date_format == "%m/%d/%Y"


def test_datetime_column_keeps_time():
    ct = infer_column(["2024-12-01 09:30", "2024-12-02 18:05"])
    assert ct.kind == "datetime"
    assert convert("2024-12-01 09:30", ct) == datetime(2024, 12, 1, 9, 30)


def test_years_are_numbers_not_dates():
    assert infer_column(["2021", "2022", "2023"]).kind == "integer"


def test_booleans_ru_and_en():
    ct = infer_column(["да", "нет", "Да"])
    assert ct.kind == "boolean"
    assert [convert(v, ct) for v in ["да", "нет"]] == [True, False]
    assert infer_column(["yes", "no"]).kind == "boolean"


def test_single_word_column_is_not_boolean():
    assert infer_column(["yes", "yes", "yes"]).kind == "text"


def test_native_excel_values():
    assert infer_column([1, 2, 3]).kind == "integer"
    assert infer_column([datetime(2024, 1, 1), datetime(2024, 1, 2)]).kind == "date"
    assert infer_column([datetime(2024, 1, 1, 10, 0)]).kind == "datetime"

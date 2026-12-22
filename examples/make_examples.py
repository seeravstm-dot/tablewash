"""Regenerate the messy example files in this folder.

    python examples/make_examples.py
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
NBSP = "\u00a0"
ZWSP = "\u200b"


def accounting_export() -> None:
    """A typical accounting/ERP export: cp1251, semicolons, a report title on
    top, decimal commas with non-breaking-space thousands, a totals row."""
    lines = [
        "Отчет по продажам;;;;;;",
        "Период: 01.12.2024 - 31.12.2024;;;;;;",
        ";;;;;;",
        "Дата;Артикул;Товар;Кол-во;Цена, руб;Сумма, руб;Оплачено",
        f"03.12.2024;00123;Кабель ВВГ 3х2,5;12;1{NBSP}250,50;15{NBSP}006,00;да",
        f"03.12.2024;00124;Автомат 16А ;40;389,90;15{NBSP}596,00;да",
        f"14.12.2024;00977;Щиток ЩРН-12;3;2{NBSP}100,00;6{NBSP}300,00;нет",
        "21.12.2024;01002;Розетка двойная;25;-;-;нет",
        f"28.12.2024;01003;Кабель-канал 25х16;100;  78,40 ;7{NBSP}840,00;да",
        ";;;;;;",
        f"Итого;;;180;;44{NBSP}742,00;",
    ]
    (HERE / "accounting_export.csv").write_bytes(("\r\n".join(lines) + "\r\n").encode("cp1251"))


def us_sales() -> None:
    """UTF-8 with BOM, dollar amounts, accounting negatives, percent,
    month-first dates, invisible characters, duplicate and empty columns."""
    rows = [
        "Order ID,Order Date,Customer,Amount,Discount,Notes,Notes,",
        f'A-1001,03/14/2024,{ZWSP}Acme Corp,"$1,234.50",10%,rush,,',
        'A-1002,03/15/2024,Globex,"$980.00",0%,,gift wrap,',
        'A-1003,03/15/2024,Initech,"($250.00)",12.5%,refund,,',
        'A-1004,03/21/2024,Umbrella,"$12,400.00",5%,N/A,,',
        'A-1005,04/02/2024,Hooli,"$75.25",0%,,,',
    ]
    (HERE / "us_sales.csv").write_bytes(("\ufeff" + "\n".join(rows) + "\n").encode("utf-8"))


def inventory_xlsx() -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Stock"
    ws.append(["Warehouse stock report"])
    ws.append([f"Generated {datetime(2024, 12, 30, 9, 15):%Y-%m-%d %H:%M}"])
    ws.append([])
    ws.append(["SKU", "Item", "Qty", "Unit cost", "Last received", "Active"])
    ws.append(["0042", "Bolt M8", 1200, 0.12, datetime(2024, 12, 2), "yes"])
    ws.append(["0043", "Nut M8", 950, 0.05, datetime(2024, 12, 2), "yes"])
    ws.append(["0107", "Washer 8mm", "n/a", 0.02, datetime(2024, 11, 18), "no"])
    ws.append(["0210", "Anchor 10x60", 300, 0.48, datetime(2024, 12, 20), "yes"])
    ws.append(["Total", None, 2450, None, None, None])
    wb.save(HERE / "inventory.xlsx")


if __name__ == "__main__":
    accounting_export()
    us_sales()
    inventory_xlsx()
    print("examples written to", HERE)

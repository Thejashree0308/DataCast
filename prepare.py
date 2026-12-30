from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from contextlib import closing
import json
import hashlib

import openpyxl

workbook = Path(__file__).with_name("online_retail_II.xlsx")
expected = ("Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country")
counts = Counter()
sales = Counter()
with closing(openpyxl.load_workbook(workbook, read_only=True, data_only=True)) as book:
    if book.sheetnames != ["Year 2009-2010", "Year 2010-2011"]:
        raise ValueError("Expected the original two UCI worksheets.")
    for i, sheet in enumerate(book):
        if next(sheet.values) != expected:
            raise ValueError("Unexpected UCI header")
        for invoice, code, description, qty, stamp, price, customer, country in sheet.iter_rows(min_row=2, values_only=True):
            counts["source rows"] += 1
            if not hasattr(stamp, "date") or not invoice or qty is None or price is None:
                counts["missing required values"] += 1
                continue
            day = stamp.date()
            if (day >= date(2010, 12, 1)) != bool(i):
                counts["overlap excluded"] += 1
                continue
            if str(invoice).upper().startswith("C"):
                counts["cancellations excluded"] += 1
                continue
            if qty <= 0 or price <= 0:
                counts["nonpositive excluded"] += 1
                continue
            if customer is None:
                counts["included without customer ID"] += 1
            counts["included lines"] += 1
            sales[day] += Decimal(str(price)) * qty

out = workbook.with_name("retail.tmp")
with out.open("w") as f:
    print("date,Gross sales GBP", file=f)
    for day in sorted(sales):
        print(f"{day},{sales[day]}", file=f)
out.replace(workbook.with_name("retail.csv"))
counts["days with qualifying sales"] = len(sales)
counts["workbook SHA256"] = hashlib.sha256(workbook.read_bytes()).hexdigest()
workbook.with_name("source.json").write_text(json.dumps(counts, indent=2))
print(min(sales), max(sales), counts)

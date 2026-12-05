"""Parse an order sheet (item, model, color, quantity) from .xlsx or .csv.

Bad content never raises: problems are collected in `errors` so the user sees all of them at once.
"""
import csv
import io
import re
from collections import OrderedDict

from openpyxl import load_workbook

SYNONYMS = {
    "item": {"item", "items", "item name", "description", "product", "product name", "particulars", "series"},
    "model": {"model", "model no", "model number", "model name"},
    "color": {"color", "colour", "colors", "colours"},
    "quantity": {"quantity", "qty", "qty.", "nos", "no of units", "units", "order qty", "ordered qty"},
}


def clean(value):
    """Trim and collapse whitespace. Whole-number floats (5.0) become '5'."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = re.sub(r"[​‌‍⁠﻿]", "", str(value))  # invisible characters
    return re.sub(r"\s+", " ", text).strip()


def field_for(header):
    h = clean(header).lower()
    for field, names in SYNONYMS.items():
        if h in names:
            return field
    return None


def parse_quantity(raw):
    """Return (value, error)."""
    if raw is None or clean(raw) == "":
        return None, "Quantity is blank"
    if isinstance(raw, bool):
        return None, "Quantity is not a number"
    if isinstance(raw, (int, float)):
        n = raw
    else:
        text = clean(raw).replace(",", "")
        try:
            n = float(text)
        except ValueError:
            return None, f'Quantity "{clean(raw)}" is not a number'
    if n != n or n in (float("inf"), float("-inf")):
        return None, "Quantity is not a number"
    if not float(n).is_integer():
        return None, f"Quantity {n} is not a whole number"
    n = int(n)
    if n <= 0:
        return None, f"Quantity {n} must be greater than 0"
    if n > 1_000_000:
        return None, f"Quantity {n} is unrealistically large"
    return n, None


def _read_rows(data, filename):
    name = (filename or "").lower()
    if name.endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        return [("csv", [list(r) for r in csv.reader(io.StringIO(text))])]
    wb = load_workbook(io.BytesIO(data), data_only=True)
    return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]


def _find_header(rows):
    for i, row in enumerate(rows[:20]):
        found = {}
        for c, cell in enumerate(row):
            f = field_for(cell)
            if f and f not in found:
                found[f] = c
        if "item" in found and "quantity" in found:
            return i, found
    return -1, {}


def _key(l):
    return (l["item"].lower(), l["model"].lower(), l["color"].lower())


def parse_order_file(data, filename, mode="keep"):
    """mode='merge' sums duplicate item+model+color lines; 'keep' leaves them separate."""
    try:
        sheets = _read_rows(data, filename)
    except Exception:
        return {"lines": [], "duplicates": [], "sheet": None,
                "errors": [{"row": None, "message": "File could not be read. Upload a valid .xlsx or .csv file."}]}

    # Use the first sheet that has a recognisable header row.
    sheet, rows, header_idx, cols = sheets[0][0], sheets[0][1], -1, {}
    for title, srows in sheets:
        idx, found = _find_header(srows)
        if idx >= 0:
            sheet, rows, header_idx, cols = title, srows, idx, found
            break
    if header_idx < 0:
        seen = [clean(c) for row in sheets[0][1][:20] for c in row if clean(c)][:8]
        hint = f" Headers seen on sheet \"{sheets[0][0]}\": {', '.join(seen)}." if seen else \
            f' Sheet "{sheets[0][0]}" has no readable text cells (a pasted picture cannot be read).'
        return {"lines": [], "duplicates": [], "sheet": sheet,
                "errors": [{"row": None, "message": 'Could not find a header row with at least "Item" and "Quantity" columns.' + hint}]}

    def cell(row, field):
        c = cols.get(field)
        return row[c] if c is not None and c < len(row) else None

    errors, lines = [], []
    for i in range(header_idx + 1, len(rows)):
        row, row_no = rows[i], i + 1
        item, model, color = clean(cell(row, "item")), clean(cell(row, "model")), clean(cell(row, "color"))
        qty_raw = cell(row, "quantity")
        if not item and not model and not color and clean(qty_raw) == "":
            continue  # blank row
        if not item:
            errors.append({"row": row_no, "message": "Item name is blank"})
            continue
        qty, err = parse_quantity(qty_raw)
        if err:
            errors.append({"row": row_no, "message": f"{item}: {err}"})
            continue
        lines.append({"row": row_no, "item": item, "model": model, "color": color, "quantity": qty})

    if not lines and not errors:
        errors.append({"row": None, "message": "No order lines found below the header"})

    groups = OrderedDict()
    for l in lines:
        groups.setdefault(_key(l), []).append(l)
    duplicates = [
        {"item": g[0]["item"], "model": g[0]["model"], "color": g[0]["color"],
         "rows": [l["row"] for l in g], "total": sum(l["quantity"] for l in g)}
        for g in groups.values() if len(g) > 1
    ]

    final = lines
    if mode == "merge" and duplicates:
        final = sorted(
            ({**g[0], "quantity": sum(l["quantity"] for l in g), "mergedRows": [l["row"] for l in g]}
             for g in groups.values()),
            key=lambda l: l["row"],
        )
    return {"lines": final, "errors": errors, "duplicates": duplicates, "sheet": sheet}

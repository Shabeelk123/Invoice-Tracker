"""The blank Excel order sheet the orderer can download and fill in."""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HEAD_FILL = PatternFill("solid", fgColor="1757AC")
HEAD_FONT = Font(bold=True, color="FFFFFF")


def build_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "Order"
    ws.append(["Item", "Model", "Color", "Quantity"])
    for cell in ws[1]:
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        cell.alignment = Alignment(vertical="center")
    for col, width in zip("ABCD", (44, 26, 20, 12)):
        ws.column_dimensions[col].width = width
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"
    # Quantity must be a whole number of at least 1 (rows 2 to 1000)
    dv = DataValidation(type="whole", operator="greaterThanOrEqual", formula1="1", allow_blank=True,
                        errorTitle="Quantity", error="Enter a whole number of 1 or more.")
    ws.add_data_validation(dv)
    dv.add("D2:D1000")

    help_ws = wb.create_sheet("How to fill")
    help_ws.column_dimensions["A"].width = 14
    help_ws.column_dimensions["B"].width = 70
    rows = [
        ("How to fill the Order sheet", ""),
        ("", ""),
        ("Item", "Required. The product name, for example: HYBRID R // CLEAR W/MagSafe"),
        ("Model", "Optional. Leave empty if there is none, for example: iPhone 18 Pro Max"),
        ("Color", "Optional. Leave empty if there is none, for example: Transparent"),
        ("Quantity", "Required. A whole number of 1 or more, for example: 40"),
        ("", ""),
        ("Rules", "One row per item + model + color. Keep the header row (row 1) as it is."),
        ("", "Fill in the Order sheet only. Do not add totals or blank titles above the header."),
        ("", "If the same item, model and color appears twice, you can choose to merge the rows on upload."),
        ("", "Save as .xlsx (or .csv) and upload it with Upload order."),
        ("", ""),
        ("Example", ""),
        ("Item", "Model / Color / Quantity"),
        ("Wireless Mouse", "MS-40 / Black / 60"),
        ("USB-C Docking Station", "DK-7 / Silver / 18"),
        ("Desk Lamp", "(no model) / (no color) / 30"),
    ]
    for r in rows:
        help_ws.append(list(r))
    help_ws["A1"].font = Font(bold=True, size=13)
    for ref in ("A3", "A4", "A5", "A6", "A8", "A13", "A14", "B14"):
        help_ws[ref].font = Font(bold=True)
    for row in help_ws.iter_rows():
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

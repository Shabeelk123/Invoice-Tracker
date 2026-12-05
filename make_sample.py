"""Create sample_order.xlsx to try the app:  .venv\\Scripts\\python make_sample.py"""
from openpyxl import Workbook

wb = Workbook()
ws = wb.active
ws.title = "Order"
ws.append(["Item", "Model", "Color", "Quantity"])
for row in [
    ("Office Chair", "OC-100", "Black", 20),
    ("Office Chair", "OC-100", "Blue", 10),
    ("Standing Desk", "SD-55", "Oak", 4),
    ("Monitor 24in", "M24", "Black", 12),
    ("Keyboard", "KB-7", "White", 25),
    ("Desk Lamp", "DL-2", "", 8),            # model/color may be blank
    ("Keyboard", "KB-7", "white", 5),        # same as an earlier line: the app will ask merge or keep
]:
    ws.append(row)
wb.save("sample_order.xlsx")
print("Wrote sample_order.xlsx")

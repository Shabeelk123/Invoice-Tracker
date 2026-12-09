import io
import os
import tempfile
import unittest
from datetime import date, timedelta

import uuid

_tmp = tempfile.mkdtemp()
os.environ["DB_FILE"] = os.path.join(_tmp, "test.db")

# Default: SQLite in a temp file, never the real database. Setting DATABASE_URL to "" stops .env from applying.
# To run the same tests on PostgreSQL, set TEST_DATABASE_URL to a *direct* (non-pooler) URL. They then run in a
# throwaway schema named test_<random>, which is dropped at the end, so real tables are never touched.
_pg = os.environ.get("TEST_DATABASE_URL", "").strip()
if _pg:
    os.environ["DATABASE_URL"] = _pg
    os.environ["DB_SCHEMA"] = "test_" + uuid.uuid4().hex[:10]
else:
    os.environ["DATABASE_URL"] = ""

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from reportlab import rl_config  # noqa: E402

rl_config.pageCompression = 0  # keep PDF text readable so the tests can look inside it

from app import db as dbm  # noqa: E402
from app.main import create_app  # noqa: E402
from app.parser import parse_order_file  # noqa: E402
from app.status import line_status, order_status  # noqa: E402


def make_xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


GOOD = make_xlsx([
    ["Item", "Model", "Color", "Quantity"],
    ["Chair", "X1", "Black", 20],
    ["Chair", "X1", "Blue", 10],
    ["Desk", "D5", "Oak", 4],
])


class ParserTests(unittest.TestCase):
    def test_basic(self):
        r = parse_order_file(GOOD, "o.xlsx")
        self.assertEqual(r["errors"], [])
        self.assertEqual([(l["item"], l["quantity"]) for l in r["lines"]], [("Chair", 20), ("Chair", 10), ("Desk", 4)])

    def test_header_not_first_row_and_synonyms(self):
        data = make_xlsx([["ACME Stores"], [], ["Product", "Model No", "Colour", "Qty"], ["  Lamp ", "L1", "Red", "3"]])
        r = parse_order_file(data, "o.xlsx")
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["lines"][0]["item"], "Lamp")
        self.assertEqual(r["lines"][0]["quantity"], 3)
        self.assertEqual(r["lines"][0]["row"], 4)

    def test_sku_ean_series_sheet(self):
        data = make_xlsx([["SKU", "EAN", "Series", "Color", "Model", "ORDER QTY"], ["S1", "123", "Aero", "Black", "A-1", 12]])
        r = parse_order_file(data, "o.xlsx")
        self.assertEqual(r["errors"], [])
        self.assertEqual((r["lines"][0]["item"], r["lines"][0]["model"], r["lines"][0]["quantity"]), ("Aero", "A-1", 12))

    def test_data_on_second_sheet_and_hidden_characters(self):
        wb = Workbook()
        wb.active.append(["Cover page"])
        ws = wb.create_sheet("Order")
        ws.append(["ITEM​", "MODEL", "COLOR", "QTY﻿"])
        ws.append(["Case", "X1", "Black", 5])
        buf = io.BytesIO()
        wb.save(buf)
        r = parse_order_file(buf.getvalue(), "o.xlsx")
        self.assertEqual(r["errors"], [])
        self.assertEqual((r["sheet"], r["lines"][0]["item"], r["lines"][0]["quantity"]), ("Order", "Case", 5))

    def test_missing_header_error_shows_what_was_seen(self):
        r = parse_order_file(make_xlsx([["Name", "Pieces"], ["a", 1]]), "o.xlsx")
        msg = r["errors"][0]["message"]
        self.assertIn("Headers seen", msg)
        self.assertIn("Pieces", msg)

    def test_supplier_sheet_with_merged_series_and_device_in_item_column(self):
        # Mirrors a real supplier sheet: a note merged across the top, "Series" merged down several rows,
        # the "Item" column holding the device, extra columns (SKU/EAN/price) and a two-line "Order\nQTY" header.
        wb = Workbook()
        ws = wb.active
        ws.append([])
        ws.append([None, "Series", "Item", "Color", "SKU", "EAN", "FOB USD", "Order\nQTY"])
        ws.append(["Note: MOQ is a multiple of 5 pcs"])
        ws.merge_cells("A3:H3")
        rows = [
            ("Edge Case (Ultra-Slim)", "Samsung S27", "Black", "K1", "111", 24, "200"),
            (None, "Samsung S27", "Blue", "K2", "112", 24, 50),
            (None, "Samsung S27 Pro", "Black", "K3", "113", 24, 100),
            ("Cairn Case (Pro-Guard)", "Samsung S27 Pro", "Black", "K4", "114", 28, 20),
        ]
        for s, item, color, sku, ean, price, qty in rows:
            ws.append([None, s, item, color, sku, ean, price, qty])
        ws.merge_cells("B4:B6")   # Series merged down the first three data rows
        buf = io.BytesIO()
        wb.save(buf)
        r = parse_order_file(buf.getvalue(), "supplier.xlsx")
        self.assertEqual(r["errors"], [])
        self.assertEqual(
            [(l["item"], l["model"], l["color"], l["quantity"]) for l in r["lines"]],
            [("Edge Case (Ultra-Slim)", "Samsung S27", "Black", 200),
             ("Edge Case (Ultra-Slim)", "Samsung S27", "Blue", 50),
             ("Edge Case (Ultra-Slim)", "Samsung S27 Pro", "Black", 100),
             ("Cairn Case (Pro-Guard)", "Samsung S27 Pro", "Black", 20)])

    def test_series_item_and_model_columns_are_combined(self):
        data = make_xlsx([["Series", "Item", "Model", "Color", "Qty"], ["Edge", "Case", "S27", "Black", 4]])
        r = parse_order_file(data, "o.xlsx")
        self.assertEqual(r["errors"], [])
        self.assertEqual((r["lines"][0]["item"], r["lines"][0]["model"]), ("Edge Case", "S27"))

    def test_bad_quantities_all_reported(self):
        data = make_xlsx([["Item", "Model", "Color", "Quantity"],
                          ["A", "", "", None], ["B", "", "", "abc"], ["C", "", "", 2.5],
                          ["D", "", "", 0], ["E", "", "", -3], ["F", "", "", 5], [None, "m", "c", 1]])
        r = parse_order_file(data, "o.xlsx")
        self.assertEqual(len(r["errors"]), 6)
        self.assertEqual([l["item"] for l in r["lines"]], ["F"])

    def test_float_whole_quantity_ok(self):
        data = make_xlsx([["Item", "Quantity"], ["A", 5.0]])
        self.assertEqual(parse_order_file(data, "o.xlsx")["lines"][0]["quantity"], 5)

    def test_blank_rows_skipped_and_model_color_optional(self):
        data = make_xlsx([["Item", "Quantity"], [None, None], ["Pen", 9], [None, None]])
        r = parse_order_file(data, "o.xlsx")
        self.assertEqual((r["errors"], len(r["lines"])), ([], 1))
        self.assertEqual((r["lines"][0]["model"], r["lines"][0]["color"]), ("", ""))

    def test_duplicates_detected_case_insensitive_and_merge(self):
        data = make_xlsx([["Item", "Model", "Color", "Quantity"],
                          ["Chair", "X1", "Black", 5], ["chair ", "x1", "BLACK", 7], ["Desk", "", "", 1]])
        keep = parse_order_file(data, "o.xlsx", "keep")
        self.assertEqual(len(keep["lines"]), 3)
        self.assertEqual(keep["duplicates"][0]["total"], 12)
        merged = parse_order_file(data, "o.xlsx", "merge")
        self.assertEqual([(l["item"], l["quantity"]) for l in merged["lines"]], [("Chair", 12), ("Desk", 1)])

    def test_missing_columns_and_garbage(self):
        self.assertTrue(parse_order_file(make_xlsx([["Name", "Count"], ["a", 1]]), "o.xlsx")["errors"])
        self.assertTrue(parse_order_file(b"not an excel file", "o.xlsx")["errors"])

    def test_csv(self):
        r = parse_order_file(b"Item,Model,Color,Qty\nBag,B1,Green,6\n", "o.csv")
        self.assertEqual((r["errors"], r["lines"][0]["quantity"]), ([], 6))


class StatusTests(unittest.TestCase):
    def test_line_status(self):
        self.assertEqual([line_status(10, r) for r in (0, 4, 10, 12)], ["pending", "partial", "fulfilled", "excess"])

    def test_order_status(self):
        L = lambda o, r: {"ordered_qty": o, "received": r}
        self.assertEqual(order_status([L(5, 5), L(3, 3)]), "fulfilled")
        self.assertEqual(order_status([L(5, 0), L(3, 0)]), "pending")
        self.assertEqual(order_status([L(5, 5), L(3, 0)]), "partial")
        self.assertEqual(order_status([L(5, 2), L(3, 0)]), "partial")


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dbm.init_db()
        conn = dbm.connect()
        for name, email, role in [("O", "o@t.com", "orderer"), ("S", "s@t.com", "store")]:
            conn.execute("INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                         (name, email, dbm.hash_password("password1"), role))
        conn.commit()
        conn.close()
        cls.app = create_app()

    def client(self, email=None):
        c = TestClient(self.app)  # each client has its own cookie jar
        if email:
            r = c.post("/api/login", json={"email": email, "password": "password1"})
            self.assertEqual(r.status_code, 200)
        return c

    def upload(self, c, data=GOOD, name="o.xlsx", **form):
        return c.post("/api/orders", files={"file": (name, data)}, data=form)

    def test_flow(self):
        anon = self.client()
        self.assertEqual(anon.get("/api/orders").status_code, 401)
        self.assertEqual(anon.post("/api/login", json={"email": "o@t.com", "password": "bad"}).status_code, 401)

        orderer, store = self.client("o@t.com"), self.client("s@t.com")

        # role separation
        self.assertEqual(self.upload(store).status_code, 403)

        # upload
        data = make_xlsx([["Item", "Model", "Color", "Quantity"], ["Flow chair", "F1", "Red", 10], ["Flow desk", "F2", "Oak", 2]])
        prev = orderer.post("/api/orders/preview", files={"file": ("o.xlsx", data)}).json()
        self.assertEqual((prev["errors"], len(prev["lines"])), ([], 2))
        r = self.upload(orderer, data)
        self.assertEqual(r.status_code, 201)
        oid = r.json()["id"]
        # same file again is flagged
        again = self.upload(orderer, data)
        self.assertEqual((again.status_code, again.json().get("duplicateFile")), (409, True))

        detail = orderer.get(f"/api/orders/{oid}").json()
        self.assertEqual(detail["order"]["status"], "pending")
        chair, desk = detail["items"]
        today = date.today().isoformat()

        # orderer cannot receive
        self.assertEqual(orderer.post(f"/api/items/{chair['id']}/receipts", json={"qty": 1, "date": today}).status_code, 403)
        # validation
        bad = lambda body: store.post(f"/api/items/{chair['id']}/receipts", json=body).status_code
        self.assertEqual(bad({"qty": 0, "date": today}), 400)
        self.assertEqual(bad({"qty": 2.5, "date": today}), 400)
        self.assertEqual(bad({"qty": True, "date": today}), 400)
        self.assertEqual(bad({"qty": 1, "date": "2024-13-45"}), 400)
        self.assertEqual(bad({"qty": 1, "date": (date.today() + timedelta(days=1)).isoformat()}), 400)

        # partial then full
        r1 = store.post(f"/api/items/{chair['id']}/receipts", json={"qty": 4, "date": today, "note": "2 boxes dented"})
        self.assertEqual(r1.status_code, 201)
        d = store.get(f"/api/orders/{oid}").json()
        self.assertEqual((d["items"][0]["status"], d["items"][0]["pending"], d["order"]["status"]), ("partial", 6, "partial"))
        self.assertEqual(d["receipts"][0]["note"], "2 boxes dented")

        # excess requires confirmation
        over = store.post(f"/api/items/{chair['id']}/receipts", json={"qty": 7, "date": today})
        self.assertEqual((over.status_code, over.json()["needsConfirm"]), (409, True))
        ok = store.post(f"/api/items/{chair['id']}/receipts", json={"qty": 6, "date": today})
        self.assertEqual(ok.status_code, 201)
        store.post(f"/api/items/{desk['id']}/receipts", json={"qty": 2, "date": today})
        d = store.get(f"/api/orders/{oid}").json()
        self.assertEqual((d["items"][0]["status"], d["items"][1]["status"], d["order"]["status"]),
                         ("fulfilled", "fulfilled", "fulfilled"))

        # edit makes it partial again; delete is soft and recalculates
        rid = d["receipts"][1]["id"]
        self.assertEqual(store.patch(f"/api/receipts/{rid}", json={"qty": 2, "date": today}).status_code, 200)
        self.assertEqual(store.get(f"/api/orders/{oid}").json()["items"][0]["received"], 6)
        self.assertEqual(store.delete(f"/api/receipts/{rid}").status_code, 200)
        self.assertEqual(store.get(f"/api/orders/{oid}").json()["items"][0]["received"], 4)
        conn = dbm.connect()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM receipts WHERE id = ? AND deleted_at IS NOT NULL", (rid,)).fetchone()[0], 1)
        self.assertGreater(conn.execute("SELECT COUNT(*) FROM audit_log WHERE entity='receipt'").fetchone()[0], 3)
        conn.close()

        # notes (both roles)
        self.assertEqual(orderer.patch(f"/api/orders/{oid}/note", json={"note": "Please rush"}).status_code, 200)
        self.assertEqual(store.patch(f"/api/items/{chair['id']}/note", json={"note": "Colour slightly off"}).status_code, 200)

        # dashboard + list + export
        dash = orderer.get("/api/dashboard").json()
        self.assertTrue(any(p["item"] == "Flow chair" and p["pending"] == 6 for p in dash["pendingItems"]))
        lst = [o for o in orderer.get("/api/orders").json() if o["id"] == oid][0]
        self.assertEqual((lst["status"], lst["hasNotes"]), ("partial", True))
        exp = orderer.get(f"/api/orders/{oid}/export?filter=pending")
        self.assertEqual((exp.status_code, exp.headers["content-type"]), (200, "application/pdf"))
        self.assertIn(".pdf", exp.headers["content-disposition"])
        self.assertTrue(exp.content.startswith(b"%PDF"))
        self.assertIn(b"Flow", exp.content)       # the partial chair line is in the pending report
        self.assertNotIn(b"Flow desk", exp.content)  # the fulfilled desk line is not
        full = orderer.get(f"/api/orders/{oid}/export")
        self.assertIn(b"desk", full.content)

    def test_upload_errors_and_duplicates(self):
        orderer = self.client("o@t.com")
        bad = make_xlsx([["Item", "Quantity"], ["X", "many"]])
        r = self.upload(orderer, bad)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(r.json()["errors"]), 1)
        dup = make_xlsx([["Item", "Model", "Color", "Quantity"], ["Dup", "m", "c", 1], ["dup", "M", "C", 2]])
        self.assertEqual(self.upload(orderer, dup).status_code, 400)  # must choose
        r = self.upload(orderer, dup, mode="merge")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["lines"], 1)
        self.assertEqual(self.upload(orderer, b"x", name="o.txt").status_code, 400)
        self.assertEqual(orderer.post("/api/orders").status_code, 400)  # no file at all

    def test_oversized_upload_rejected(self):
        orderer = self.client("o@t.com")
        r = self.upload(orderer, b"0" * (5 * 1024 * 1024 + 10))
        self.assertEqual(r.status_code, 413)

    def test_pdf_handles_markup_characters_and_many_lines(self):
        orderer = self.client("o@t.com")
        rows = [["Item", "Model", "Color", "Quantity"], ["<b>Bold</b> & <i>x <script>", "M&M <1>", "a<b", 3]]
        rows += [[f"Bulk item {i}", f"B{i}", "Grey", i + 1] for i in range(120)]  # forces several PDF pages
        oid = self.upload(orderer, make_xlsx(rows)).json()["id"]
        r = orderer.get(f"/api/orders/{oid}/export")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertGreater(r.content.count(b"/Type /Page\n"), 2)
        # Printed literally, not interpreted as markup: a drawn "<" and the word "script" are in the file
        # (if "<script>" had been parsed as a tag, neither would appear).
        self.assertIn(b"(<) Tj", r.content)
        self.assertIn(b"(script) Tj", r.content)

    def test_dashboard_counts_orders_by_status(self):
        orderer, store = self.client("o@t.com"), self.client("s@t.com")
        today = date.today().isoformat()
        base = orderer.get("/api/dashboard").json()
        a = self.upload(orderer, make_xlsx([["Item", "Quantity"], ["Count A1", 5], ["Count A2", 5]])).json()["id"]
        self.upload(orderer, make_xlsx([["Item", "Quantity"], ["Count B1", 7]]))   # nothing received on this one
        d = orderer.get("/api/dashboard").json()
        self.assertEqual((d["ordersPending"] - base["ordersPending"], d["ordersPartial"] - base["ordersPartial"]), (2, 0))

        # one item fully received, the other untouched: no single item is "partial", but the ORDER is
        first = orderer.get(f"/api/orders/{a}").json()["items"][0]
        store.post(f"/api/items/{first['id']}/receipts", json={"qty": 5, "date": today})
        d = orderer.get("/api/dashboard").json()
        self.assertEqual(d["partial"] - base["partial"], 0)                       # items
        self.assertEqual(d["ordersPartial"] - base["ordersPartial"], 1)           # orders
        self.assertEqual(d["ordersPending"] - base["ordersPending"], 1)
        listed = {o["id"]: o["status"] for o in orderer.get("/api/orders").json()}
        self.assertEqual(listed[a], "partial")                                    # same answer as the orders list

    def test_order_template_download_and_fill(self):
        orderer, store = self.client("o@t.com"), self.client("s@t.com")
        self.assertEqual(self.client().get("/api/orders-template").status_code, 401)
        self.assertEqual(store.get("/api/orders-template").status_code, 403)
        r = orderer.get("/api/orders-template")
        self.assertEqual(r.status_code, 200)
        self.assertIn("order-template.xlsx", r.headers["content-disposition"])

        # untouched template: a clear message, not a crash
        empty = parse_order_file(r.content, "order-template.xlsx")
        self.assertEqual(empty["lines"], [])
        self.assertTrue(any("No order lines" in e["message"] for e in empty["errors"]))

        # filled in by the orderer, it uploads like any other sheet
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Order", "How to fill"])
        ws = wb["Order"]
        self.assertEqual([c.value for c in ws[1]], ["Item", "Model", "Color", "Quantity"])
        ws.append(["Template chair", "TC-1", "Grey", 12])
        ws.append(["Template desk", None, None, 3])
        buf = io.BytesIO()
        wb.save(buf)
        filled = parse_order_file(buf.getvalue(), "filled.xlsx")
        self.assertEqual(filled["errors"], [])
        self.assertEqual([(l["item"], l["model"], l["quantity"]) for l in filled["lines"]],
                         [("Template chair", "TC-1", 12), ("Template desk", "", 3)])
        self.assertEqual(self.upload(orderer, buf.getvalue()).status_code, 201)

    def test_backup_zip_contains_every_table_and_matches_the_database(self):
        import csv as _csv
        import json as _json
        import zipfile
        import backup

        orderer, store = self.client("o@t.com"), self.client("s@t.com")
        oid = self.upload(orderer, make_xlsx([["Item", "Model", "Color", "Quantity"], ["Backup chair, big", "BK1", "Teal", 5]])).json()["id"]
        item = orderer.get(f"/api/orders/{oid}").json()["items"][0]
        store.post(f"/api/items/{item['id']}/receipts", json={"qty": 2, "date": date.today().isoformat(), "note": 'said "ok"'})
        gone = self.upload(orderer, make_xlsx([["Item", "Quantity"], ["Deleted before backup", 1]])).json()["id"]
        orderer.delete(f"/api/orders/{gone}")

        with tempfile.TemporaryDirectory() as tmp:
            path, counts = backup.make_backup(tmp)
            with zipfile.ZipFile(path) as z:
                self.assertEqual(sorted(z.namelist()),
                                 sorted([f"{t}.csv" for t in backup.TABLES] + ["manifest.json"]))
                manifest = _json.loads(z.read("manifest.json"))
                self.assertEqual(manifest["tables"], counts)
                self.assertNotIn("sessions", manifest["tables"])           # temporary login tokens are not backed up

                def table(name):
                    return list(_csv.DictReader(z.read(f"{name}.csv").decode("utf-8-sig").splitlines()))
                orders = table("orders")
                self.assertIn(str(oid), [o["id"] for o in orders])
                self.assertNotIn(str(gone), [o["id"] for o in orders])      # permanently deleted: not in the backup
                it = [i for i in table("order_items") if i["id"] == str(item["id"])][0]
                self.assertEqual((it["item"], it["model"], it["color"], it["ordered_qty"]), ("Backup chair, big", "BK1", "Teal", "5"))
                rc = [r for r in table("receipts") if r["order_item_id"] == str(item["id"])][0]
                self.assertEqual((rc["qty_received"], rc["note"]), ("2", 'said "ok"'))   # commas and quotes survive
            conn = dbm.connect()
            try:
                for t, n in counts.items():
                    self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], n)
            finally:
                conn.close()

    def test_rename_order(self):
        orderer, store = self.client("o@t.com"), self.client("s@t.com")
        oid = self.upload(orderer, make_xlsx([["Item", "Quantity"], ["Rename chair", 3]])).json()["id"]
        self.assertEqual(store.patch(f"/api/orders/{oid}/name", json={"name": "X"}).status_code, 403)
        self.assertEqual(self.client().patch(f"/api/orders/{oid}/name", json={"name": "X"}).status_code, 401)
        self.assertEqual(orderer.patch(f"/api/orders/{oid}/name", json={"name": "   "}).status_code, 400)
        self.assertEqual(orderer.patch(f"/api/orders/{oid}/name", json={"name": "x" * 81}).status_code, 400)

        name = '  Dec  "Phones" <batch>\r\nSplit  '
        r = orderer.patch(f"/api/orders/{oid}/name", json={"name": name})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["order_no"], 'Dec "Phones" <batch> Split')
        self.assertEqual(store.get(f"/api/orders/{oid}").json()["order"]["order_no"], 'Dec "Phones" <batch> Split')
        self.assertIn('Dec "Phones" <batch> Split', [o["order_no"] for o in orderer.get("/api/orders").json()])

        # the download filename stays header-safe whatever the name contains
        d = orderer.get(f"/api/orders/{oid}/export").headers["content-disposition"]
        self.assertRegex(d, r'^attachment; filename="[A-Za-z0-9._-]+-all\.pdf"$')
        self.assertEqual(orderer.get(f"/api/orders/{oid}/export").status_code, 200)

        conn = dbm.connect()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'rename' AND entity_id = ?", (oid,)).fetchone()[0], 1)

    def test_delete_order(self):
        orderer, store = self.client("o@t.com"), self.client("s@t.com")
        data = make_xlsx([["Item", "Model", "Color", "Quantity"], ["Delete me chair", "DM1", "Teal", 5]])
        oid = self.upload(orderer, data).json()["id"]
        item = orderer.get(f"/api/orders/{oid}").json()["items"][0]
        today = date.today().isoformat()
        rid = store.post(f"/api/items/{item['id']}/receipts", json={"qty": 2, "date": today}).json()["id"]
        self.assertTrue(any(p["item"] == "Delete me chair" for p in orderer.get("/api/dashboard").json()["pendingItems"]))

        # only the orderer may delete
        self.assertEqual(store.delete(f"/api/orders/{oid}").status_code, 403)
        self.assertEqual(self.client().delete(f"/api/orders/{oid}").status_code, 401)
        self.assertEqual(orderer.get(f"/api/orders/{oid}").status_code, 200)  # still there

        self.assertEqual(orderer.delete(f"/api/orders/{oid}").status_code, 200)

        # gone from every screen and endpoint
        self.assertEqual(orderer.get(f"/api/orders/{oid}").status_code, 404)
        self.assertNotIn(oid, [o["id"] for o in orderer.get("/api/orders").json()])
        self.assertFalse(any(p["item"] == "Delete me chair" for p in orderer.get("/api/dashboard").json()["pendingItems"]))
        self.assertEqual(orderer.get(f"/api/orders/{oid}/export").status_code, 404)
        self.assertEqual(orderer.delete(f"/api/orders/{oid}").status_code, 404)  # already deleted
        # and nothing can be recorded against it any more
        self.assertEqual(store.post(f"/api/items/{item['id']}/receipts", json={"qty": 1, "date": today}).status_code, 404)
        self.assertEqual(store.patch(f"/api/items/{item['id']}/note", json={"note": "x"}).status_code, 404)
        self.assertEqual(store.patch(f"/api/receipts/{rid}", json={"qty": 1, "date": today}).status_code, 404)
        self.assertEqual(store.delete(f"/api/receipts/{rid}").status_code, 404)

        # permanent delete: the order, its items and its receipts are really gone from the database;
        # only the audit line (counts, no data) remains
        conn = dbm.connect()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM orders WHERE id = ?", (oid,)).fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM order_items WHERE order_id = ?", (oid,)).fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM receipts WHERE id = ?", (rid,)).fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'delete' AND entity = 'order' AND entity_id = ?", (oid,)).fetchone()[0], 1)
        conn.close()

        # deleting one order leaves every other order (and its receipts) untouched
        keep_id = self.upload(orderer, make_xlsx([["Item", "Quantity"], ["Keep me", 4]])).json()["id"]
        keep_item = orderer.get(f"/api/orders/{keep_id}").json()["items"][0]
        store.post(f"/api/items/{keep_item['id']}/receipts", json={"qty": 1, "date": today})
        gone_id = self.upload(orderer, make_xlsx([["Item", "Quantity"], ["Remove me", 2]])).json()["id"]
        self.assertEqual(orderer.delete(f"/api/orders/{gone_id}").status_code, 200)
        kept = orderer.get(f"/api/orders/{keep_id}").json()["items"][0]
        self.assertEqual((kept["item"], kept["received"]), ("Keep me", 1))

        # the same file can be uploaded again (a deleted order no longer counts as a duplicate)
        again = self.upload(orderer, data)
        self.assertEqual(again.status_code, 201)
        self.assertNotEqual(again.json()["id"], oid)

    def test_cross_site_write_blocked(self):
        c = self.client("o@t.com")
        r = c.post("/api/logout", headers={"Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_error_shapes_and_static(self):
        c = self.client("o@t.com")
        self.assertEqual(c.get("/api/nope").status_code, 404)
        self.assertEqual(c.get("/api/nope").json(), {"error": "Not found"})
        self.assertEqual(c.get("/api/orders/abc").status_code, 400)  # bad id -> clean JSON error
        self.assertEqual(c.get("/api/orders/999999").status_code, 404)
        self.assertEqual(c.post("/api/login", content="not json", headers={"Content-Type": "application/json"}).status_code, 400)
        home = c.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Order Receiving Tracker", home.text)
        self.assertEqual(home.headers["x-frame-options"], "DENY")
        self.assertEqual(c.get("/app.js").status_code, 200)

    def test_logout_ends_session(self):
        c = self.client("s@t.com")
        self.assertEqual(c.get("/api/me").status_code, 200)
        c.post("/api/logout")
        self.assertEqual(c.get("/api/me").status_code, 401)


def tearDownModule():
    dbm.drop_test_schema()  # no-op on SQLite


if __name__ == "__main__":
    unittest.main()

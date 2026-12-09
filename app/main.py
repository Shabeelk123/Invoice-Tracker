"""FastAPI application: auth, orders, receipts, dashboard, export."""
import hashlib
import io
import os
import re
import secrets
import sqlite3
import time
from datetime import date
from typing import Annotated, Any
from urllib.parse import urlparse

from fastapi import Body, Depends, FastAPI, File, Form, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import db as dbm
from .parser import parse_order_file
from .pdf import build_order_pdf
from .template import build_template
from .status import line_status, order_status

SESSION_SECONDS = 12 * 60 * 60
MAX_UPLOAD = 5 * 1024 * 1024
LOGIN_ATTEMPTS: dict[str, dict] = {}  # "ip|email" -> {"n": int, "until": float}
PUBLIC_DIR = dbm.BASE_DIR / "public"
# Set COOKIE_SECURE=1 when the app is served over HTTPS (any internet deployment).
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"

ITEMS_SQL = """
    SELECT oi.id, oi.order_id, oi.item, oi.model, oi.color, oi.ordered_qty, oi.note,
           COALESCE(SUM(r.qty_received), 0) AS received,
           MAX(r.received_date) AS last_received
    FROM order_items oi
    JOIN orders o ON o.id = oi.order_id AND o.deleted_at IS NULL
    LEFT JOIN receipts r ON r.order_item_id = oi.id AND r.deleted_at IS NULL
"""


class ApiError(Exception):
    def __init__(self, status, message, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


# ---------- dependencies ----------
def get_conn():
    """One SQLite connection per request, always closed afterwards."""
    conn = dbm.connect()
    try:
        yield conn
    finally:
        conn.close()


Db = Annotated[sqlite3.Connection, Depends(get_conn)]


def lookup_user(request: Request, db: sqlite3.Connection):
    token = request.cookies.get("sid")
    if not token:
        return None
    row = db.execute(
        "SELECT u.id, u.name, u.email, u.role, s.expires_at FROM sessions s "
        "JOIN users u ON u.id = s.user_id WHERE s.token = ?", (token,)
    ).fetchone()
    if not row:
        return None
    if row["expires_at"] < time.time():
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))
        db.commit()
        return None
    return {k: row[k] for k in ("id", "name", "email", "role")}


def login_required(request: Request, db: Db):
    user = lookup_user(request, db)
    if not user:
        raise ApiError(401, "Please log in")
    return user


def role_required(role):
    def dep(user: Annotated[dict, Depends(login_required)]):
        if user["role"] != role:
            raise ApiError(403, f"Only the {role} role can do this")
        return user
    return dep


User = Annotated[dict, Depends(login_required)]
Orderer = Annotated[dict, Depends(role_required("orderer"))]
Store = Annotated[dict, Depends(role_required("store"))]
JsonBody = Annotated[dict[str, Any], Body(default_factory=dict)]


# ---------- helpers ----------
def with_status(row):
    l = dict(row)
    l["pending"] = max(l["ordered_qty"] - l["received"], 0)
    l["status"] = line_status(l["ordered_qty"], l["received"])
    return l


def get_items(db, order_id):
    rows = db.execute(f"{ITEMS_SQL} WHERE oi.order_id = ? GROUP BY oi.id ORDER BY oi.id", (order_id,)).fetchall()
    return [with_status(r) for r in rows]


def require_order(db, order_id):
    row = db.execute(
        "SELECT o.*, u.name AS orderer_name FROM orders o JOIN users u ON u.id = o.orderer_id "
        "WHERE o.id = ? AND o.deleted_at IS NULL",
        (order_id,),
    ).fetchone()
    if not row:
        raise ApiError(404, "Order not found")
    return row


def read_upload(file: UploadFile | None):
    if file is None or not file.filename:
        raise ApiError(400, "No file uploaded")
    if not file.filename.lower().endswith((".xlsx", ".csv")):
        raise ApiError(400, "Only .xlsx or .csv files are accepted (save .xls files as .xlsx first)")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise ApiError(413, "File is larger than 5 MB")
    return data, file.filename


def validate_receipt(data):
    qty = data.get("qty")
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ApiError(400, "Quantity must be a whole number greater than 0")
    raw = str(data.get("date", ""))
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        raise ApiError(400, "Date must be a valid date (YYYY-MM-DD)")
    if d.isoformat() != raw:
        raise ApiError(400, "Date must be a valid date (YYYY-MM-DD)")
    if d > date.today():
        raise ApiError(400, "Received date cannot be in the future")
    return qty, raw, str(data.get("note", ""))[:1000]


def received_for(db, item_id, exclude_receipt=0):
    return db.execute(
        "SELECT COALESCE(SUM(qty_received),0) FROM receipts "
        "WHERE order_item_id = ? AND deleted_at IS NULL AND id != ?", (item_id, exclude_receipt)
    ).fetchone()[0]


def check_excess(ordered, already, qty, confirmed):
    total = already + qty
    if total > ordered and confirmed is not True:
        raise ApiError(409, f"This brings the total to {total}, more than the {ordered} ordered. "
                            "Confirm to record the excess.", needsConfirm=True, ordered=ordered, total=total)


def create_app():
    app = FastAPI(title="Order Receiving Tracker", docs_url=None, redoc_url=None, openapi_url=None)

    # ---------- middleware ----------
    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/"):
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                # Defence in depth on top of SameSite=Strict cookies.
                origin = request.headers.get("origin")
                if origin and urlparse(origin).netloc != request.headers.get("host"):
                    return JSONResponse({"error": "Cross-site request blocked"}, status_code=403)
                length = request.headers.get("content-length")
                if length and length.isdigit() and int(length) > MAX_UPLOAD + 64 * 1024:
                    return JSONResponse({"error": "File is larger than 5 MB"}, status_code=413)
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
        if COOKIE_SECURE:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000"
        if path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ---------- errors (kept in the {"error": "..."} shape the frontend reads) ----------
    @app.exception_handler(ApiError)
    async def on_api_error(_req, e: ApiError):
        return JSONResponse({"error": e.message, **e.extra}, status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_req, _e):
        return JSONResponse({"error": "Invalid request"}, status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(_req, e: StarletteHTTPException):
        msg = {404: "Not found", 405: "Method not allowed"}.get(e.status_code, str(e.detail))
        return JSONResponse({"error": msg}, status_code=e.status_code)

    @app.exception_handler(Exception)
    async def on_unexpected(_req, e: Exception):
        import logging
        logging.getLogger("uvicorn.error").exception("Unhandled error", exc_info=e)
        return JSONResponse({"error": "Something went wrong on the server"}, status_code=500)

    @app.get("/healthz", include_in_schema=False)
    def healthz(db: Db):
        db.execute("SELECT 1").fetchone()  # also proves the database is reachable
        return {"ok": True}

    # ---------- auth ----------
    @app.post("/api/login")
    def login(request: Request, response: Response, db: Db, data: JsonBody):
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        key = f"{request.client.host if request.client else '?'}|{email}"
        att = LOGIN_ATTEMPTS.get(key)
        if att and att["until"] > time.time():
            raise ApiError(429, "Too many attempts. Try again in a few minutes.")
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or not dbm.verify_password(password, user["password_hash"]):
            n = (att["n"] if att else 0) + 1
            LOGIN_ATTEMPTS[key] = {"n": n, "until": time.time() + 300 if n >= 5 else 0}
            raise ApiError(401, "Wrong email or password")
        LOGIN_ATTEMPTS.pop(key, None)
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        db.execute("INSERT INTO sessions (token, user_id, expires_at) VALUES (?,?,?)",
                   (token, user["id"], time.time() + SESSION_SECONDS))
        dbm.audit(db, user["id"], "login", "user", user["id"])
        db.commit()
        response.set_cookie("sid", token, httponly=True, samesite="strict", secure=COOKIE_SECURE,
                            max_age=SESSION_SECONDS)
        return {k: user[k] for k in ("id", "name", "email", "role")}

    @app.post("/api/logout")
    def logout(request: Request, response: Response, db: Db):
        token = request.cookies.get("sid")
        if token:
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))
            db.commit()
        response.delete_cookie("sid")
        return {"ok": True}

    @app.get("/api/me")
    def me(request: Request, db: Db):
        user = lookup_user(request, db)
        if not user:
            raise ApiError(401, "Not logged in")
        return user

    # ---------- orders ----------
    @app.post("/api/orders/preview")
    def preview(user: Orderer, db: Db,
                file: Annotated[UploadFile | None, File()] = None,
                mode: Annotated[str | None, Form()] = None):
        data, name = read_upload(file)
        result = parse_order_file(data, name, "merge" if mode == "merge" else "keep")
        digest = hashlib.sha256(data).hexdigest()
        prior = db.execute("SELECT id, order_no, uploaded_at FROM orders WHERE file_hash = ? AND deleted_at IS NULL",
                           (digest,)).fetchone()
        return {**result, "fileName": name, "alreadyUploaded": dict(prior) if prior else None}

    @app.post("/api/orders", status_code=201)
    def create_order(user: Orderer, db: Db,
                     file: Annotated[UploadFile | None, File()] = None,
                     mode: Annotated[str | None, Form()] = None,
                     note: Annotated[str, Form()] = "",
                     confirmDuplicateFile: Annotated[str | None, Form()] = None):
        data, name = read_upload(file)
        parse_mode = "merge" if mode == "merge" else "keep"
        result = parse_order_file(data, name, parse_mode)
        if result["errors"]:
            raise ApiError(400, "The sheet has errors. Fix them and upload again.", errors=result["errors"])
        if result["duplicates"] and mode not in ("merge", "keep"):
            raise ApiError(400, "Choose whether to merge or keep duplicate lines", duplicates=result["duplicates"])
        digest = hashlib.sha256(data).hexdigest()
        prior = db.execute("SELECT order_no FROM orders WHERE file_hash = ? AND deleted_at IS NULL", (digest,)).fetchone()
        if prior and confirmDuplicateFile != "true":
            raise ApiError(409, f"This exact file was already uploaded as {prior['order_no']}", duplicateFile=True)
        try:
            cur = db.execute(
                "INSERT INTO orders (orderer_id, file_name, file_hash, note) VALUES (?,?,?,?)",
                (user["id"], name[:200], digest, note[:1000]),
            )
            order_id = cur.lastrowid
            db.execute("UPDATE orders SET order_no = ? WHERE id = ?", (f"ORD-{order_id:04d}", order_id))
            db.executemany(
                "INSERT INTO order_items (order_id, item, model, color, ordered_qty) VALUES (?,?,?,?,?)",
                [(order_id, l["item"], l["model"], l["color"], l["quantity"]) for l in result["lines"]],
            )
            dbm.audit(db, user["id"], "create", "order", order_id,
                      {"lines": len(result["lines"]), "mode": parse_mode})
            db.commit()
        except Exception:
            db.rollback()
            raise
        return {"id": order_id, "lines": len(result["lines"])}

    @app.get("/api/orders")
    def list_orders(user: User, db: Db):
        orders = db.execute(
            "SELECT o.id, o.order_no, o.uploaded_at, o.file_name, o.note, u.name AS orderer_name "
            "FROM orders o JOIN users u ON u.id = o.orderer_id WHERE o.deleted_at IS NULL ORDER BY o.id DESC"
        ).fetchall()
        by_order: dict[int, list] = {}
        for r in db.execute(f"{ITEMS_SQL} GROUP BY oi.id").fetchall():
            by_order.setdefault(r["order_id"], []).append(with_status(r))
        out = []
        for o in orders:
            items = by_order.get(o["id"], [])
            ordered = sum(l["ordered_qty"] for l in items)
            received = sum(min(l["received"], l["ordered_qty"]) for l in items)
            out.append({
                **dict(o), "status": order_status(items), "lines": len(items),
                "ordered": ordered, "received": received,
                "percent": round(received / ordered * 100) if ordered else 0,
                "hasNotes": bool(o["note"]) or any(l["note"] for l in items),
            })
        return out

    @app.get("/api/orders-template")
    def order_template(user: Orderer):
        return Response(
            content=build_template(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="order-template.xlsx"'},
        )

    @app.get("/api/orders/{order_id}")
    def order_detail(order_id: int, user: User, db: Db):
        order = require_order(db, order_id)
        items = get_items(db, order_id)
        receipts = db.execute(
            "SELECT r.id, r.order_item_id, r.qty_received, r.received_date, r.note, r.created_at, "
            "u.name AS received_by_name FROM receipts r JOIN users u ON u.id = r.received_by "
            "WHERE r.deleted_at IS NULL AND r.order_item_id IN (SELECT id FROM order_items WHERE order_id = ?) "
            "ORDER BY r.received_date, r.id", (order_id,)
        ).fetchall()
        return {"order": {**dict(order), "status": order_status(items)},
                "items": items, "receipts": [dict(r) for r in receipts]}

    @app.delete("/api/orders/{order_id}")
    def delete_order(order_id: int, user: Orderer, db: Db):
        """Permanent delete: the order, its items and every receipt are removed from the database.
        Only a one-line record (counts, no data) stays in the audit log."""
        order = require_order(db, order_id)
        items = get_items(db, order_id)
        db.execute("DELETE FROM receipts WHERE order_item_id IN (SELECT id FROM order_items WHERE order_id = ?)", (order_id,))
        db.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
        db.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        dbm.audit(db, user["id"], "delete", "order", order_id, {
            "order_no": order["order_no"], "file": order["file_name"], "lines": len(items),
            "units_ordered": sum(l["ordered_qty"] for l in items), "units_received": sum(l["received"] for l in items)})
        db.commit()
        return {"ok": True}

    @app.patch("/api/orders/{order_id}/note")
    def order_note(order_id: int, user: User, db: Db, data: JsonBody):
        order = require_order(db, order_id)
        note = str(data.get("note", ""))[:1000]
        db.execute("UPDATE orders SET note = ? WHERE id = ?", (note, order_id))
        dbm.audit(db, user["id"], "note", "order", order_id, {"from": order["note"], "to": note})
        db.commit()
        return {"ok": True}

    @app.patch("/api/orders/{order_id}/name")
    def rename_order(order_id: int, user: Orderer, db: Db, data: JsonBody):
        order = require_order(db, order_id)
        name = re.sub(r"\s+", " ", str(data.get("name", ""))).strip()
        if not name:
            raise ApiError(400, "Order name cannot be empty")
        if len(name) > 80:
            raise ApiError(400, "Order name can be at most 80 characters")
        db.execute("UPDATE orders SET order_no = ? WHERE id = ?", (name, order_id))
        dbm.audit(db, user["id"], "rename", "order", order_id, {"from": order["order_no"], "to": name})
        db.commit()
        return {"ok": True, "order_no": name}

    def live_item(db, item_id):
        """A line, but only if its order has not been deleted."""
        return db.execute(
            "SELECT oi.* FROM order_items oi JOIN orders o ON o.id = oi.order_id "
            "WHERE oi.id = ? AND o.deleted_at IS NULL", (item_id,)
        ).fetchone()

    @app.patch("/api/items/{item_id}/note")
    def item_note(item_id: int, user: User, db: Db, data: JsonBody):
        item = live_item(db, item_id)
        if not item:
            raise ApiError(404, "Line not found")
        note = str(data.get("note", ""))[:1000]
        db.execute("UPDATE order_items SET note = ? WHERE id = ?", (note, item_id))
        dbm.audit(db, user["id"], "note", "order_item", item_id, {"from": item["note"], "to": note})
        db.commit()
        return {"ok": True}

    # ---------- receipts (store person) ----------
    @app.post("/api/items/{item_id}/receipts", status_code=201)
    def add_receipt(item_id: int, user: Store, db: Db, data: JsonBody):
        item = live_item(db, item_id)
        if not item:
            raise ApiError(404, "Line not found")
        qty, day, note = validate_receipt(data)
        check_excess(item["ordered_qty"], received_for(db, item_id), qty, data.get("confirmExcess"))
        cur = db.execute(
            "INSERT INTO receipts (order_item_id, qty_received, received_date, note, received_by) VALUES (?,?,?,?,?)",
            (item_id, qty, day, note, user["id"]),
        )
        dbm.audit(db, user["id"], "create", "receipt", cur.lastrowid, {"item": item_id, "qty": qty, "date": day})
        db.commit()
        return {"id": cur.lastrowid}

    def require_receipt(db, receipt_id):
        row = db.execute(
            "SELECT r.*, oi.ordered_qty FROM receipts r JOIN order_items oi ON oi.id = r.order_item_id "
            "JOIN orders o ON o.id = oi.order_id "
            "WHERE r.id = ? AND r.deleted_at IS NULL AND o.deleted_at IS NULL", (receipt_id,)
        ).fetchone()
        if not row:
            raise ApiError(404, "Receipt not found")
        return row

    @app.patch("/api/receipts/{receipt_id}")
    def edit_receipt(receipt_id: int, user: Store, db: Db, data: JsonBody):
        r = require_receipt(db, receipt_id)
        qty, day, note = validate_receipt(data)
        check_excess(r["ordered_qty"], received_for(db, r["order_item_id"], receipt_id), qty, data.get("confirmExcess"))
        db.execute("UPDATE receipts SET qty_received = ?, received_date = ?, note = ? WHERE id = ?",
                   (qty, day, note, receipt_id))
        dbm.audit(db, user["id"], "update", "receipt", receipt_id, {
            "from": {"qty": r["qty_received"], "date": r["received_date"], "note": r["note"]},
            "to": {"qty": qty, "date": day, "note": note}})
        db.commit()
        return {"ok": True}

    @app.delete("/api/receipts/{receipt_id}")
    def delete_receipt(receipt_id: int, user: Store, db: Db):
        r = require_receipt(db, receipt_id)
        db.execute("UPDATE receipts SET deleted_at = datetime('now') WHERE id = ?", (receipt_id,))
        dbm.audit(db, user["id"], "delete", "receipt", receipt_id,
                  {"qty": r["qty_received"], "date": r["received_date"]})
        db.commit()
        return {"ok": True}

    # ---------- dashboard ----------
    @app.get("/api/dashboard")
    def dashboard(user: User, db: Db):
        lines = [with_status(r) for r in db.execute(f"{ITEMS_SQL} GROUP BY oi.id").fetchall()]
        order_nos = {r["id"]: r["order_no"] for r in
                     db.execute("SELECT id, order_no FROM orders WHERE deleted_at IS NULL").fetchall()}
        count = lambda s: sum(1 for l in lines if l["status"] == s)
        ordered = sum(l["ordered_qty"] for l in lines)
        received = sum(min(l["received"], l["ordered_qty"]) for l in lines)
        statuses = [order_status([l for l in lines if l["order_id"] == oid]) for oid in order_nos]
        pending_items = sorted(
            ({"id": l["id"], "order_id": l["order_id"], "order_no": order_nos.get(l["order_id"]),
              "item": l["item"], "model": l["model"], "color": l["color"], "ordered_qty": l["ordered_qty"],
              "received": l["received"], "pending": l["pending"], "status": l["status"], "note": l["note"]}
             for l in lines if l["status"] in ("pending", "partial")),
            key=lambda x: -x["order_id"],
        )
        return {
            "orders": len(order_nos), "ordersFulfilled": statuses.count("fulfilled"),
            "ordersPartial": statuses.count("partial"), "ordersPending": statuses.count("pending"),
            "lines": len(lines), "fulfilled": count("fulfilled"), "partial": count("partial"),
            "pending": count("pending"), "excess": count("excess"),
            "unitsOrdered": ordered, "unitsReceived": received,
            "percent": round(received / ordered * 100) if ordered else 0,
            "pendingItems": pending_items,
        }

    # ---------- export ----------
    @app.get("/api/orders/{order_id}/export")
    def export_order(order_id: int, user: User, db: Db, filter: str | None = None):
        order = require_order(db, order_id)
        only_pending = filter == "pending"
        items = [l for l in get_items(db, order_id) if not only_pending or l["status"] in ("pending", "partial")]
        pdf = build_order_pdf(dict(order), items, only_pending)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(order["order_no"])).strip("_") or "order"  # names are user-editable
        fname = f"{safe}-{'pending' if only_pending else 'all'}.pdf"
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    # Any other /api path is a JSON 404 (must be registered before the static mount).
    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"], include_in_schema=False)
    def api_not_found(rest: str):
        raise ApiError(404, "Not found")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(PUBLIC_DIR / "index.html")

    app.mount("/", StaticFiles(directory=PUBLIC_DIR), name="static")
    return app

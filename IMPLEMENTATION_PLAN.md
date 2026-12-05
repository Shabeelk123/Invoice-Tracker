# Order Receiving Tracker: Implementation Plan

## 1. Purpose
An orderer uploads an Excel order sheet. A store person verifies what physically arrived (full or partial, quantity, date) and adds notes. Both see pending, partial and fulfilled items.

## 2. Scope
- One store only.
- Excel columns used: **item, model, color, quantity**. Nothing else is required.
- No categories, invoices, PDFs, supplier or price data.
- Notes: per receipt entry, per line, and per order.

## 3. Roles
| Role | Can do |
|---|---|
| Orderer | Upload orders, view status and notes, export PDF reports, delete orders |
| Store person | Record receipts (qty, date, note), edit or delete own receipts (logged), add notes |

## 4. Tech stack
Python backend on Python 3.15 (verified that FastAPI, pydantic and uvicorn install and run on it).
- Backend: Python + FastAPI, served by uvicorn
- Database: SQLite via the standard-library `sqlite3` module (one connection per request, via a FastAPI dependency)
- Excel/CSV read: `openpyxl` (.xlsx) and the `csv` module; PDF export: `reportlab`; uploads via `python-multipart`
- Auth: scrypt-hashed passwords (werkzeug.security), server-side sessions in an HttpOnly SameSite=Strict cookie, role checks as FastAPI dependencies on every route
- Frontend: responsive vanilla HTML/CSS/JS single-page app served by FastAPI (no build step, works on phones)
- Tests: standard-library `unittest`

Layout: `app/` (db.py, parser.py, status.py, main.py), `public/` (frontend), `tests/`, `run.py`, `add_user.py`, `make_sample.py`.

## 5. Data model
- **users**: id, name, email, password_hash, role
- **orders**: id, order_no, orderer_id, uploaded_at, file_name, file_hash, note
- **order_items**: id, order_id, item, model, color, ordered_qty, note
- **receipts**: id, order_item_id, qty_received, received_date, note, received_by, created_at, deleted_at
- **audit_log**: id, user_id, action, entity, entity_id, detail, at

Received quantity and status are calculated from non-deleted receipts, never stored.

## 6. Status rules
| Status | Rule |
|---|---|
| Pending | received = 0 |
| Partial | 0 < received < ordered |
| Fulfilled | received = ordered |
| Excess | received > ordered (needs explicit confirmation, flagged) |

An order is Fulfilled only when every line is fulfilled.

## 7. Excel upload and validation
- Header detection is flexible and case-insensitive. Synonyms: Qty, Quantity, Nos; Color, Colour; Item, Description, Product.
- Header row is found even if it is not row 1.
- Blank rows are skipped.
- Errors listed before saving: missing columns, blank or non-numeric quantity, zero or negative quantity, non-integer quantity.
- Duplicate item + model + color in one sheet: user chooses merge or keep separate. Never merged silently.
- Same file uploaded twice: warning (file hash).
- Text is trimmed and whitespace-normalised.
- Flow: upload, preview parsed lines and errors, confirm, save.

## 8. API
- `POST /api/login`, `POST /api/logout`, `GET /api/me`
- `POST /api/orders/preview` (parse only), `POST /api/orders` (save)
- `GET /api/orders`, `GET /api/orders/:id`
- `PATCH /api/orders/:id/note`, `PATCH /api/items/:id/note`
- `POST /api/items/:id/receipts`, `PATCH /api/receipts/:id`, `DELETE /api/receipts/:id`
- `GET /api/dashboard`
- `GET /api/orders/:id/export?filter=pending|all`

## 9. Screens
1. Login
2. Upload order (orderer): file pick, preview with errors and duplicates, confirm
3. Orders list: progress bar and status per order
4. Order detail: item, model, color, ordered, received, pending, last received date, status, notes, expandable delivery history, filters and search
5. Receiving mode (store person): phone-friendly, qty box, date defaulting to today, "Receive all", note per line
6. Dashboard: totals, fulfilled, partial, pending, % complete, pending items list grouped by order

## 10. Safeguards
- Receiving more than ordered needs confirmation.
- Receipt edits and deletes are soft and logged, never overwritten.
- Role checks are enforced on the server, not just hidden in the UI.
- Upload size and file type limits.
- All SQL is parameterised; all output is HTML-escaped.

## 11. Build phases
1. Project setup, database, login and roles, seed users
2. Excel upload: parsing, validation, preview, save
3. Receiving: partial and full entries, notes, history, status calculation
4. Order detail and dashboard with filters
5. PDF export (reportlab), order delete (soft delete, audited)
6. Testing with a sample sheet and edge cases (multi-delivery, corrections, duplicates, bad data), mobile polish

## 12. Testing
Automated tests (`unittest`) for the parser (headers, errors, duplicates), status calculation and the full API flow (upload, partial and full receipts, excess confirmation, edit and delete, role restrictions, duplicate files, export). Run: `.venv\Scripts\python -m unittest discover -s tests`.

## 13. Status
Phases 1 to 5 are built and the automated tests pass. Phase 6 still needs a manual click-through in a browser (especially the phone layout) and a test with the real order sheet.


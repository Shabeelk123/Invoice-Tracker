# Order Receiving Tracker

The orderer uploads an Excel order sheet (Item, Model, Color, Quantity). The store person records what arrived (quantity, date, note). Both see pending, partial and fulfilled lines.

Built with Python, FastAPI and SQLite. The frontend is plain HTML/CSS/JS served by the same server.

To put it on the internet, see [DEPLOY.md](DEPLOY.md).

## Install (once)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

## Run

```powershell
.venv\Scripts\python run.py
```

Open http://localhost:3000. Stop the server with Ctrl+C. On the **first run** the console prints a password for each of the two starter users (`orderer@example.com`, `store@example.com`). They are shown once.

## Add or reset a user

```powershell
.venv\Scripts\python add_user.py "Name" someone@example.com store NewPassword123
```

Role is `orderer` or `store`. Running it for an existing email resets that user's password.

## Try it

```powershell
.venv\Scripts\python make_sample.py     # writes sample_order.xlsx
```

Log in as the orderer, upload `sample_order.xlsx`, then log in as the store person and receive some lines.

## Test

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

## Notes
- Data lives in `data/tracker.db`. Back that file up.
- The server listens on 127.0.0.1 only. To use it from other devices, put it behind a production web server with HTTPS first.
- Export: each order can be downloaded as a PDF (pending lines only, or all lines).
- Deleting an order (orderer only) is permanent: the order, its items and all receipts are removed from the database. Only a one-line audit entry (order number, counts) remains. Its file can be uploaded again.
- Excel files: `.xlsx` and `.csv` are supported. Save old `.xls` files as `.xlsx` first.


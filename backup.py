"""Back up the whole database to one zip of CSV files (one per table) plus a manifest.

    .venv\\Scripts\\python backup.py               -> backups\\order-tracker-backup-YYYYMMDD-HHMMSS.zip
    .venv\\Scripts\\python backup.py D:\\safe\\dir   -> same, into that folder

Works on both databases (Neon in production when DATABASE_URL is set, SQLite locally). The zip holds ALL your data,
including user password hashes, so keep it private (the backups folder is git-ignored). Sessions are not included.
"""
import csv
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from app import db as dbm

# Columns exported per table, in a fixed order (parents first, which is also the order a restore needs).
TABLES = {
    "users": ["id", "name", "email", "password_hash", "role"],
    "orders": ["id", "order_no", "orderer_id", "uploaded_at", "file_name", "file_hash", "note", "deleted_at"],
    "order_items": ["id", "order_id", "item", "model", "color", "ordered_qty", "note"],
    "receipts": ["id", "order_item_id", "qty_received", "received_date", "note", "received_by", "created_at", "deleted_at"],
    "audit_log": ["id", "user_id", "action", "entity", "entity_id", "detail", "at"],
}


def _csv_bytes(columns, rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(columns)
    for r in rows:
        w.writerow(["" if r[c] is None else r[c] for c in columns])
    return buf.getvalue().encode("utf-8-sig")  # BOM so Excel shows non-English text correctly


def make_backup(out_dir="backups"):
    """Write the backup zip and verify it by reading it back. Returns (path, {table: row_count})."""
    conn = dbm.connect()
    try:
        data = {}
        for table, cols in TABLES.items():
            rows = conn.execute(f"SELECT {', '.join(cols)} FROM {table} ORDER BY id").fetchall()
            data[table] = (cols, [dict(r) for r in rows])
    finally:
        conn.close()

    counts = {t: len(rows) for t, (_, rows) in data.items()}
    now = datetime.now(timezone.utc)
    manifest = {
        "created_at_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
        "database": "postgres" if dbm.using_postgres() else "sqlite",
        "tables": counts,
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"order-tracker-backup-{now.strftime('%Y%m%d-%H%M%S')}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for table, (cols, rows) in data.items():
            z.writestr(f"{table}.csv", _csv_bytes(cols, rows))
        z.writestr("manifest.json", json.dumps(manifest, indent=2))

    # verify: read the zip back and compare every table's row count with what was exported
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise RuntimeError("Backup file is corrupt")
        for table, n in counts.items():
            got = len(list(csv.reader(io.StringIO(z.read(f"{table}.csv").decode("utf-8-sig"))))) - 1
            if got != n:
                raise RuntimeError(f"Verification failed for {table}: exported {n} rows, file has {got}")
    return path, counts


if __name__ == "__main__":
    path, counts = make_backup(sys.argv[1] if len(sys.argv) > 1 else "backups")
    print(f"Backup written and verified: {path.resolve()}")
    for table, n in counts.items():
        print(f"  {table:<12} {n:>7} rows")

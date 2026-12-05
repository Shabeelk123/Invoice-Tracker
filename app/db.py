"""Database layer.

Two backends behind one small interface (execute / executemany / commit / rollback / close):
  * PostgreSQL (e.g. Neon) when DATABASE_URL is set  -> used in production
  * SQLite file otherwise                            -> local development and the default tests

Queries are written once with `?` placeholders; the Postgres wrapper translates them.
"""
import atexit
import json
import os
import re
import secrets
import sqlite3
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv():
    """Read KEY=VALUE lines from .env into the environment. Real environment variables win."""
    path = BASE_DIR / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))
DB_FILE = os.environ.get("DB_FILE", str(DATA_DIR / "tracker.db"))


def database_url():
    """Empty or unset means SQLite. Read at call time so tests can switch backends."""
    return os.environ.get("DATABASE_URL", "").strip()


def using_postgres():
    return bool(database_url())


# ---------------------------------------------------------------- schema
SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('orderer','store'))
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY,
  order_no TEXT,
  orderer_id INTEGER NOT NULL REFERENCES users(id),
  uploaded_at TEXT NOT NULL DEFAULT (datetime('now')),
  file_name TEXT,
  file_hash TEXT,
  note TEXT NOT NULL DEFAULT '',
  deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  item TEXT NOT NULL,
  model TEXT NOT NULL DEFAULT '',
  color TEXT NOT NULL DEFAULT '',
  ordered_qty INTEGER NOT NULL CHECK (ordered_qty > 0),
  note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
CREATE TABLE IF NOT EXISTS receipts (
  id INTEGER PRIMARY KEY,
  order_item_id INTEGER NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
  qty_received INTEGER NOT NULL CHECK (qty_received > 0),
  received_date TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  received_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_receipts_item ON receipts(order_item_id);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY,
  user_id INTEGER,
  action TEXT NOT NULL,
  entity TEXT NOT NULL,
  entity_id INTEGER,
  detail TEXT,
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_PG_NOW = "to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"  # same text format as SQLite's datetime('now')

POSTGRES_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('orderer','store'))
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  expires_at DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
  id BIGSERIAL PRIMARY KEY,
  order_no TEXT,
  orderer_id BIGINT NOT NULL REFERENCES users(id),
  uploaded_at TEXT NOT NULL DEFAULT ({_PG_NOW}),
  file_name TEXT,
  file_hash TEXT,
  note TEXT NOT NULL DEFAULT '',
  deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS order_items (
  id BIGSERIAL PRIMARY KEY,
  order_id BIGINT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  item TEXT NOT NULL,
  model TEXT NOT NULL DEFAULT '',
  color TEXT NOT NULL DEFAULT '',
  ordered_qty INTEGER NOT NULL CHECK (ordered_qty > 0),
  note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
CREATE TABLE IF NOT EXISTS receipts (
  id BIGSERIAL PRIMARY KEY,
  order_item_id BIGINT NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
  qty_received INTEGER NOT NULL CHECK (qty_received > 0),
  received_date TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  received_by BIGINT NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT ({_PG_NOW}),
  deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_receipts_item ON receipts(order_item_id);
CREATE TABLE IF NOT EXISTS audit_log (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT,
  action TEXT NOT NULL,
  entity TEXT NOT NULL,
  entity_id BIGINT,
  detail TEXT,
  at TEXT NOT NULL DEFAULT ({_PG_NOW})
);
"""

# ---------------------------------------------------------------- PostgreSQL wrapper
_INSERT_WITH_ID = re.compile(r"^\s*INSERT\s+INTO\s+(users|orders|order_items|receipts|audit_log)\b", re.I)


class Row(dict):
    """Row you can read by column name (or by position, like sqlite3.Row)."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def _row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(zip(names, values))


def _translate(sql):
    sql = sql.replace("?", "%s")
    return re.sub(r"datetime\('now'\)", _PG_NOW.replace("%", "%%"), sql, flags=re.I)


class PgCursor:
    def __init__(self, cur, lastrowid=None):
        self._cur, self.lastrowid = cur, lastrowid

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class PgConn:
    """Gives a psycopg connection the same surface the app uses on sqlite3."""
    def __init__(self, conn, pool):
        self._conn, self._pool = conn, pool

    def execute(self, sql, params=()):
        sql = _translate(sql)
        returning = bool(_INSERT_WITH_ID.match(sql)) and "returning" not in sql.lower()
        if returning:
            sql += " RETURNING id"
        cur = self._conn.cursor(row_factory=_row_factory)
        cur.execute(sql, tuple(params))
        return PgCursor(cur, cur.fetchone()["id"] if returning else None)

    def executemany(self, sql, seq):
        cur = self._conn.cursor()
        cur.executemany(_translate(sql), [tuple(p) for p in seq])
        return PgCursor(cur)

    def executescript(self, script):
        for stmt in [s.strip() for s in script.split(";") if s.strip()]:
            self._conn.execute(stmt)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        # Read-only requests leave a transaction open; end it cleanly before the connection goes back to the pool.
        try:
            self._conn.rollback()
        finally:
            self._pool.putconn(self._conn)


_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg_pool import ConnectionPool
        kwargs = {"prepare_threshold": None}  # Neon's pooled endpoint (pgbouncer) has no prepared statements
        schema = os.environ.get("DB_SCHEMA")  # test isolation only; needs a direct (non-pooled) endpoint
        if schema:
            kwargs["options"] = f"-c search_path={schema}"
        _pool = ConnectionPool(
            database_url(), min_size=1, max_size=int(os.environ.get("DB_POOL_MAX", "5")), kwargs=kwargs,
            check=ConnectionPool.check_connection,  # drop connections the server closed while idle
            timeout=45, open=False,
        )
        _pool.open(wait=True, timeout=60)
        atexit.register(close_pool)
    return _pool


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


# ---------------------------------------------------------------- public interface
def connect(path=None):
    if using_postgres():
        pool = _get_pool()
        return PgConn(pool.getconn(), pool)
    # check_same_thread=False: FastAPI may run a request's dependency and endpoint on different
    # worker threads. Each connection is still used by one request at a time, never shared.
    conn = sqlite3.connect(path or DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path=None):
    if using_postgres():
        conn = connect()
        try:
            schema = os.environ.get("DB_SCHEMA")
            if schema:
                conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            conn.executescript(POSTGRES_SCHEMA)
            # Migration for databases created before soft-delete existed (no-op when the column is already there).
            conn.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS deleted_at TEXT")
            conn.commit()
        finally:
            conn.close()
        return
    Path(path or DB_FILE).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SQLITE_SCHEMA)
    if "deleted_at" not in [r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()]:
        conn.execute("ALTER TABLE orders ADD COLUMN deleted_at TEXT")  # migration for older local databases
    conn.commit()
    conn.close()


def drop_test_schema():
    """Tests only: remove the throwaway schema created via DB_SCHEMA."""
    schema = os.environ.get("DB_SCHEMA")
    if not (using_postgres() and schema and schema.startswith("test_")):
        return
    conn = connect()
    conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    conn.commit()
    conn.close()
    close_pool()


def hash_password(password):
    return generate_password_hash(password)  # scrypt with a random salt


def verify_password(password, stored):
    return check_password_hash(stored, password)


def audit(db, user_id, action, entity, entity_id=None, detail=None):
    db.execute(
        "INSERT INTO audit_log (user_id, action, entity, entity_id, detail) VALUES (?,?,?,?,?)",
        (user_id, action, entity, entity_id, json.dumps(detail) if detail is not None else None),
    )


def seed_users():
    """First run only (empty users table).

    If INITIAL_ORDERER_EMAIL / INITIAL_ORDERER_PASSWORD (and the STORE pair) are set, those accounts
    are created with the passwords you chose. Otherwise random passwords are generated and printed once.
    """
    conn = connect()
    try:
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] != 0:
            return
        created = []
        for name, role, prefix, default_email in [
            ("Orderer", "orderer", "INITIAL_ORDERER", "orderer@example.com"),
            ("Store Keeper", "store", "INITIAL_STORE", "store@example.com"),
        ]:
            email = os.environ.get(f"{prefix}_EMAIL", "").strip().lower()
            pw = os.environ.get(f"{prefix}_PASSWORD", "")
            chosen = bool(email and pw)
            if chosen and len(pw) < 8:
                raise SystemExit(f"{prefix}_PASSWORD must be at least 8 characters")
            if not chosen:
                email, pw = default_email, secrets.token_urlsafe(8)
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?,?)",
                (name, email, hash_password(pw), role),
            )
            created.append((role, email, None if chosen else pw))
        conn.commit()
        print("\nFirst run: created initial users.", flush=True)
        for role, email, pw in created:
            print(f"  {role:<8} {email}  " + (f"password: {pw}" if pw else "(password from environment)"), flush=True)
        print(flush=True)
    finally:
        conn.close()

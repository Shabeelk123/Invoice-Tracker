"""Create or update a user:  .venv\\Scripts\\python add_user.py "Name" email orderer|store password"""
import sys

from app import db

if len(sys.argv) != 5 or sys.argv[3] not in ("orderer", "store") or len(sys.argv[4]) < 8:
    sys.exit('Usage: python add_user.py "Name" email orderer|store password (min 8 characters)')

name, email, role, password = sys.argv[1:]
email = email.lower()
db.init_db()
conn = db.connect()
existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
if existing:
    conn.execute("UPDATE users SET name = ?, role = ?, password_hash = ? WHERE id = ?",
                 (name, role, db.hash_password(password), existing["id"]))
    print("Updated existing user", email)
else:
    conn.execute("INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?,?)",
                 (name, email, db.hash_password(password), role))
    print("Created user", email)
conn.commit()
conn.close()

"""Start the server:  .venv\\Scripts\\python run.py

Settings (environment variables):
  HOST                 default 127.0.0.1 (this machine only). Use 0.0.0.0 inside a container / on a host.
  PORT                 default 3000 (cloud hosts usually set this for you).
  DATA_DIR             where tracker.db lives (default ./data). Point it at a persistent disk in the cloud.
  COOKIE_SECURE=1      set when served over HTTPS.
  FORWARDED_ALLOW_IPS  proxies whose X-Forwarded-* headers are trusted (default 127.0.0.1; "*" on a cloud
                       platform where only the platform's proxy can reach the app).
"""
import os

import uvicorn

from app import db
from app.main import create_app

db.init_db()
db.seed_users()
app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "3000")),
        proxy_headers=True,
        forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1"),
    )

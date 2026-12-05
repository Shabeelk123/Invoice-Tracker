FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8080 \
    DATA_DIR=/data \
    COOKIE_SECURE=1 \
    FORWARDED_ALLOW_IPS=*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY public ./public
COPY run.py add_user.py ./

# Run as a non-root user; /data is where the database lives and must be a persistent disk/volume.
RUN useradd --system --uid 10001 appuser && mkdir -p /data && chown appuser /data
USER appuser
VOLUME /data
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8080')+'/healthz')"

# One process only: the database is a single SQLite file and login rate-limiting is held in memory.
CMD ["python", "run.py"]

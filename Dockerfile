FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLASK_APP=run.py

WORKDIR /app

# Buat user non-root dengan UID/GID tetap
RUN groupadd --system --gid 10001 rentcar \
    && useradd --system --uid 10001 --gid rentcar --create-home --home-dir /home/rentcar rentcar

# Pasang dependensi terlebih dahulu agar memanfaatkan layer cache Docker
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Salin kode aplikasi (dimiliki root, hanya dibaca oleh user aplikasi)
COPY app ./app
COPY docs ./docs
COPY run.py .

# Siapkan direktori persisten yang boleh ditulis oleh user non-root rentcar
RUN mkdir -p /app/instance /app/logs /app/app/static/uploads \
    && chown -R rentcar:rentcar /app/instance /app/logs /app/app/static/uploads

USER rentcar

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=3)" || exit 1

CMD ["sh", "-c", "python -m flask --app run.py init-db && exec gunicorn --bind 0.0.0.0:5000 --workers 2 --threads 4 --timeout 60 --access-logfile - --error-logfile - run:app"]

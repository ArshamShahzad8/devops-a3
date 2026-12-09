# Docker image that contains the Selenium tests + headless Chromium
FROM python:3.12-slim

# Chromium browser and the matching ChromeDriver from Debian packages
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tests

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY test_app.py .

# Reports are written here (mounted from the Jenkins workspace)
RUN mkdir -p /reports && chmod 777 /reports

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--worker-class", "gthread", "--threads", "4", "--timeout", "60", "app:app"]

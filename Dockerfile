FROM python:3.11-slim

# Install system dependencies for PostgreSQL driver
RUN apt-get update && apt-get install -y libpq-dev gcc && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY rss_scraper.py .

CMD ["python", "rss_scraper.py"]
# Image for the Django "web" service. There is no CMD here: the start command is in docker-compose.yml.
FROM python:3.12-slim

# No .pyc files, and print() / logs appear in `docker compose logs` immediately instead of being buffered
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# GeoDjango needs GDAL/GEOS/PROJ system libraries
RUN apt-get update \
    && apt-get install --yes --no-install-recommends binutils gdal-bin libgdal-dev libgeos-dev libproj-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first so the pip layer is cached and only re-runs when requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Then the code (.dockerignore keeps .env, .git and docs/ out of the image)
COPY . .

# Run as a non-root user
RUN useradd --create-home appuser && mkdir -p /app/staticfiles && chown -R appuser /app
USER appuser

# ---- Build stage ----
FROM python:3.11-slim AS builder

# Avoid .pyc files and use unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install build dependencies for gpiod Python module
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        python3-dev \
        libgpiod-dev && \
    python -m pip install --upgrade pip wheel && \
    rm -rf /var/lib/apt/lists/*

# Copy requirement definitions and install Python deps
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---- Runtime stage ----
# ---- Runtime stage ----
FROM python:3.11-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends libgpiod3 && \
    rm -rf /var/lib/apt/lists/*

# Copy only runtime env from builder
COPY --from=builder /usr/local/lib/python3.11 /usr/local/lib/python3.11
COPY --from=builder /usr/local/bin/uvicorn /usr/local/bin/
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages

# 👇 Match host gpio GID
RUN groupadd -g 986 gpio || true && \
    useradd -m -u 1001 -g gpio gpioapi

USER gpioapi
WORKDIR /app

COPY server.py .
COPY config.example.json /app/config.json

EXPOSE 8080

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8080"]

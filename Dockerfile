FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install Chromium + Firefox + Node.js (for Newman CLI) + utilities
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    chromium-driver \
    firefox-esr \
    curl \
    ca-certificates \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

# Install Newman globally with HTML extra reporter
RUN npm install -g newman newman-reporter-htmlextra

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# Default: run parallel API + UI smoke suite headless
CMD ["pytest", "-n", "auto", "-m", "smoke", "--browser=chrome", "--headless=true"]

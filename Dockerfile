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

# Pre-fetch geckodriver matching installed firefox-esr so parallel pytest-xdist workers never race
RUN python3 -c "import json, pathlib, shutil, subprocess, selenium; \
    sm = next(pathlib.Path(selenium.__file__).parent.rglob('selenium-manager')); \
    out = subprocess.check_output([str(sm), '--browser', 'firefox', '--output', 'json'], text=True); \
    drv = json.loads(out)['result']['driver_path']; \
    shutil.copy2(drv, '/usr/local/bin/geckodriver')" \
    && chmod +x /usr/local/bin/geckodriver \
    && geckodriver --version

COPY . .

# Default: run parallel API + UI smoke suite headless
CMD ["pytest", "-n", "auto", "-m", "smoke", "--browser=chrome", "--headless=true"]

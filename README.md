# Hybrid UI + API + BDD E-Commerce Automation Framework

![CI Pipeline](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/ci.yml/badge.svg)

A clean, cross-browser test automation framework for [Automation Exercise](https://automationexercise.com/) using **Python, Pytest, Selenium (Page Object Model), pytest-bdd, Postman/Newman, Docker, Allure, and GitHub Actions**.

Instead of clicking through a slow signup form in the browser before every test, a Pytest fixture (`test_user`) creates a fresh user over the REST API, Selenium runs the real shopping journey, and the API deletes the account during teardown.

---

## Live Reports & Docs

Published automatically from `main` to GitHub Pages:

- **Reports Hub:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/
- **Allure Report (API + UI + BDD + 7-Run Trends):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/
- **Docs Inside Allure Sidebar:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#documentation
- **Standalone Docs:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/docs/

---

## Architecture

```mermaid
flowchart LR
    API["Pytest API Tests\n(contract, CRUD, CSV DDT, SLA)"] --> APP["Automation Exercise\nWeb UI + REST API"]
    UI["Pytest UI & E2E\n(Selenium POM · Chrome & Firefox)"] --> APP
    BDD["pytest-bdd Scenarios\n(Gherkin + shared POM)"] --> APP
    NM["Postman + Newman\n(CSV DDT + HTML report)"] --> APP
    API --> REP["Allure 2.46.2 + pytest-html\n+ 7-run Trends + Docs"]
    UI --> REP
    BDD --> REP
    NM --> REP
    REP --> GHP["GitHub Pages + Optional Email"]
```

---

## What's Covered

- **Pytest API (`tests/api/`):** Catalog schemas (`GET /productsList`, `GET /brandsList`), search parametrization, CSV data-driven search (`data/csv/search_products.csv`), negative & boundary checks (`400`/`404`), unsupported HTTP methods (`405`), full account CRUD lifecycle (`Create → Read → Login → Update → Delete`), and SLA latency checks (`SLA_MAX_MS=5000`).
- **Pytest UI & Hybrid E2E (`tests/ui/`, 7 tests):** API-created login/logout, invalid login errors, product search (`Top`, `Dress`), add/remove cart CRUD, and full checkout E2E (cross-checking API-created address in the UI).
- **BDD (`tests/bdd/`, 7 scenarios):** Plain-English Gherkin specs (`auth`, `cart`, `checkout`) reusing the same Page Objects and fixtures (tagged `@bdd` separately from `@ui` so nothing runs twice).
- **Framework Health (`tests/test_framework_stability.py`):** Offline checks verifying markers, zero `time.sleep()`, CSV schema, unique user generation, JSON schemas, POM structure, and CI workflow setup.
- **Postman + Newman (`postman/`, 23 requests):** Full 14-request collection plus 9 CSV data-driven search requests with automatic 5xx retry in `run_newman.sh`.

> **Two target site quirks to know:**
> 1. Most endpoints return HTTP `200` even for `201`/`400`/`404`/`405` and put the real status inside JSON `responseCode` — tests check both.
> 2. Cart and checkout have no public REST APIs, so those flows are tested through Selenium UI and BDD.

---

## Project Structure

```text
hybrid-ecommerce-automation/
├── .github/
│   ├── actions/target-preflight/   # Shared 2-attempt reachability check
│   └── workflows/ci.yml            # Single CI workflow: tests, Allure, Pages & email
├── config/settings.py              # Read-only env settings (URLs, browser, timeouts, LOG_LEVEL)
├── conftest.py                     # CLI flags, browser setup, test_user fixture & Allure hooks
├── data/csv/search_products.csv    # CSV rows for daily & extended API search tests
├── docs/                           # Documentation portal + zero-freeze Allure sidebar injector
├── postman/                        # Collection, environment, CSV data & run_newman.sh
├── scripts/
│   ├── allure_history.py           # Preserves last 7 runs of Allure Trends graphs
│   └── send_email.py               # Small SMTP summary emailer (skips if secrets unset)
├── src/
│   ├── api/                        # APIClient, CatalogAPI, UserAPI & Draft-07 schemas
│   ├── pages/                      # BasePage + Home, Login, Products, Cart & Checkout pages
│   └── utils/                      # data_factory.py & allure_helpers.py
├── tests/
│   ├── api/                        # Contract, CRUD, CSV DDT, negative/boundary & SLA tests
│   ├── ui/                         # Selenium POM auth, search/cart & checkout E2E tests
│   ├── bdd/                        # Gherkin .feature files & thin step definitions
│   └── test_framework_stability.py # Offline framework sanity checks
├── Dockerfile
├── docker-compose.yml
├── pytest.ini
├── requirements.txt
└── .env.example
```

---

## Quick Start

### Local Python setup
```bash
git clone https://github.com/supriyo-rudra/hybrid-ecommerce-automation.git
cd hybrid-ecommerce-automation

python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

### Common test commands
```bash
pytest -n auto -m "api and not extended"                 # Fast API suite
pytest -n 2 -m ui --browser=chrome --headless=true       # UI suite on Chrome
pytest -m ui --browser=firefox --headless=false          # Visible Firefox debugging
pytest -n 2 -m bdd --browser=chrome --headless=true      # Gherkin BDD scenarios
pytest -m stability                                      # Offline framework health check
SCREENSHOT_ON_PASS=false pytest -n 2 -m ui               # Skip passing screenshots

bash postman/run_newman.sh                               # Postman + Newman + HTML report
allure serve reports/allure-results                      # Open Allure locally
```

### Docker (no local browsers needed)
```bash
docker compose run --rm api-tests
docker compose run --rm ui-tests
BROWSER=firefox docker compose run --rm ui-tests
docker compose run --rm bdd-tests
docker compose run --rm newman
```

---

## CI/CD & Optional Email Alerts

`.github/workflows/ci.yml` runs on **pushes to `main`**, **pull requests**, **manual dispatch** (`full` / `smoke` / `extended`), and **once daily at `02:17 UTC` (`07:47 AM IST`)** (with a deduped backup slot at `02:43 UTC` / `08:13 AM IST` in case GitHub drops the first slot):

1. **`api-pytest`** — API tests (excluding `extended` on PRs) + offline stability checks.
2. **`newman-api`** — Postman collection + CSV search (skipped on PRs for speed).
3. **`ui-pytest` (`chrome`, `firefox`)** — Cross-browser UI & E2E tests.
4. **`bdd-pytest` (`chrome`)** — Plain-English `pytest-bdd` scenarios.
5. **`build-report`** (`main` non-PR) — Merges Allure `2.46.2`, keeps last 7 trend runs, embeds the `Documentation` sidebar tab, builds `index.html`.
6. **`deploy-pages`** (`main` non-PR) — Isolated OIDC deploy to GitHub Pages (safe for reruns).
7. **`notify-email`** (`main` non-PR, optional) — Sends a clean HTML summary if `SMTP_USERNAME`, `SMTP_PASSWORD`, and `MAIL_TO` secrets are set (optional vars: `SMTP_HOST`, `SMTP_PORT`, `MAIL_FROM`, `MAIL_SUBJECT_PREFIX`, `PAGES_BASE_URL`). Skips cleanly otherwise.

---

## Key Design Decisions

- **No `time.sleep()` anywhere:** Enforced automatically by `tests/test_framework_stability.py`.
- **Ad & vignette recovery:** `BasePage.dismiss_ad_overlays()` clears Google Auto Ads, and `LoginPage.open_login()` + `click_and_wait_for_url()` recover cleanly from `#google_vignette`.
- **Clean Allure reports:** `src/utils/allure_helpers.py` hides passwords/card numbers, compacts huge JSON payloads, pinpoints the exact failing script & line, and deduplicates screenshots with SHA-256.
- **Parallel-safe test data:** `Faker` + `uuid4` guarantees unique emails across `pytest -n auto` workers.

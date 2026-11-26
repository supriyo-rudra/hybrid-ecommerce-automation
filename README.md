# Hybrid UI + API E-Commerce Automation Framework

![CI Pipeline](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/ci.yml/badge.svg)

This repo is an end-to-end test automation framework built for [Automation Exercise](https://automationexercise.com/) using **Python, Pytest, Selenium WebDriver, Postman/Newman, Docker, and GitHub Actions**.

I built it to avoid slow, flaky UI-only test setups. Instead of signing up and deleting accounts through the browser before every test, a Pytest fixture (`test_user`) creates a unique user via the REST API, the Selenium test runs the main user journey, and the API deletes the account during teardown.

---

## Architecture

```mermaid
flowchart LR
    API["Pytest API Suite\n(requests + jsonschema)"] --> APP["Automation Exercise\nWeb UI + REST API"]
    UI["Pytest UI & E2E Suite\n(Selenium POM)"] --> APP
    NM["Postman + Newman CLI\n(CSV Data + Schema)"] --> APP
    API --> REP["Allure + pytest-html\n+ Failure Screenshots"]
    UI --> REP
    NM --> REP
    REP --> GHP["GitHub Pages"]
```

---

## Latest Local Test Run

| Suite | Command | Result | Duration |
| :--- | :--- | :--- | :--- |
| API (parallel, 14 workers) | `pytest -n auto -m api` | 14 / 14 passed | 14.90s |
| Chrome UI & E2E (2 workers) | `pytest -n 2 -m ui --browser=chrome --headless=true` | 7 / 7 passed | 83.09s |

Tested on Windows 11 with Python 3.15, headless Chrome, zero `time.sleep()` calls, and zero retries. Firefox UI and Newman CLI are configured to run in Docker and GitHub Actions.

---

## What Tests Are Covered

### 1. Pytest API Suite (`tests/api/`) — 14 tests
- `GET /productsList` and `GET /brandsList` checked against Draft-07 JSON schemas
- `POST /searchProduct` parametrized with `top`, `tshirt`, and `jean`
- Negative checks: missing search parameter (`400`), invalid login (`404`), missing login fields (`400`)
- Unsupported HTTP methods: `POST /productsList`, `PUT /brandsList`, `DELETE /verifyLogin` (`405`)
- Full user account lifecycle in one test: `Create -> Get -> Verify Login -> Update -> Delete` (cleanup always runs inside `finally`)

### 2. Pytest UI & Hybrid E2E Suite (`tests/ui/`) — 7 tests
- Valid login using an API-created user + clean logout
- Parametrized invalid login error checks
- Parametrized product search (`Top`, `Dress`)
- Add product to cart, verify cart contents, remove item, and confirm cart is empty
- Full checkout E2E: API creates user -> UI logs in -> searches & adds product -> checks delivery address -> submits fake card -> verifies `ORDER PLACED` -> API deletes user

### 3. Postman + Newman (`postman/`)
- `01 - Catalog & Search`: Products/Brands schema checks, response time `< 5000ms`, and CSV data-driven search (`postman/data/search_terms.csv`)
- `02 - Account Lifecycle`: Chained environment variables across `Create -> Get -> Verify Login -> Update -> Delete`
- `03 - Negative, Boundary & Method Checks`: `400`, `404`, and `405` validations

> **Two quirks about Automation Exercise worth knowing:**
> 1. Most endpoints return HTTP `200` even for `201`, `400`, `404`, and `405`, putting the real code inside the JSON `responseCode` field. Both Pytest and Postman check both values.
> 2. Cart and checkout do not have public REST APIs on this site, so those flows are tested through Selenium UI tests instead of Postman/API tests.

---

## Key Design Choices

- **No `time.sleep()` anywhere:** All browser waits live in `src/pages/base_page.py` using explicit `WebDriverWait`.
- **Ad-overlay handling:** Automation Exercise shows Google ad iframes that occasionally trigger `ElementClickInterceptedException`. `BasePage.dismiss_ad_overlays()` clears them, with a JS click fallback if a click is still intercepted.
- **Parallel-safe test data:** `src/utils/data_factory.py` generates unique emails with `Faker` + `uuid4`, so running `pytest -n auto` never collides on duplicate accounts.
- **Automatic failure screenshots:** `pytest_runtest_makereport` in `conftest.py` captures a PNG whenever a UI test fails and attaches it to both Allure and `pytest-html`.
- **Retry on transient 5xx:** `APIClient` in `src/api/client.py` wraps `requests.Session` with `HTTPAdapter` retries for `500/502/503/504` responses and explicit request timeouts.

---

## Project Structure

```text
hybrid-ecommerce-automation/
├── .github/workflows/ci.yml    # Runs API, Newman, Chrome & Firefox UI on PRs and nightly
├── config/settings.py          # Loads URLs, browser, timeouts & report paths from env
├── conftest.py                 # CLI flags, WebDriver setup, test_user fixture & screenshots
├── src/
│   ├── api/
│   │   ├── client.py           # requests.Session wrapper with retries and JSON parsing
│   │   ├── catalog_api.py      # Products, brands & search endpoints
│   │   ├── user_api.py         # Account CRUD & login verification endpoints
│   │   └── schemas.py          # JSON schemas and check_schema() helper
│   ├── pages/
│   │   ├── base_page.py        # Explicit waits, ad cleanup, safe click/type helpers
│   │   ├── home_page.py        # Top nav links and logged-in check
│   │   ├── login_page.py       # Login form and error message lookup
│   │   ├── products_page.py    # Search bar and add-to-cart popup
│   │   ├── cart_page.py        # Cart rows, item removal, checkout button
│   │   └── checkout_page.py    # Delivery address check, payment form, confirmation
│   └── utils/data_factory.py   # make_user() and fake_card() helpers
├── tests/
│   ├── api/                    # Catalog contract tests & user lifecycle tests
│   └── ui/                     # Auth, search/cart & checkout E2E tests
├── postman/
│   ├── collections/            # Postman v2.1 collection
│   ├── environments/           # Base URL & chained runtime variables
│   ├── data/search_terms.csv   # CSV rows for Newman data-driven search
│   └── run_newman.sh           # Runs full collection + CSV search and exports reports
├── Dockerfile
├── docker-compose.yml
├── pytest.ini
├── requirements.txt
└── .env.example
```

---

## How to Run Locally

### 1. Python setup
```bash
git clone https://github.com/supriyo-rudra/hybrid-ecommerce-automation.git
cd hybrid-ecommerce-automation

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

### 2. Pytest commands
```bash
# Run API tests in parallel
pytest -n auto -m api

# Run UI smoke tests on headless Chrome
pytest -m "ui and smoke" --browser=chrome --headless=true

# Run UI tests on visible Firefox (useful for debugging)
pytest -m ui --browser=firefox --headless=false

# Run only the hybrid E2E checkout test
pytest -m e2e --browser=chrome --headless=true

# Run everything marked regression
pytest -m regression --browser=chrome --headless=true
```

Markers defined in `pytest.ini`: `smoke`, `regression`, `api`, `ui`, `e2e`.

HTML reports are saved under `reports/` (for example `reports/pytest_report.html`), and Allure raw results go into `reports/allure-results/`.

### 3. Postman + Newman CLI
```bash
npm install -g newman newman-reporter-htmlextra
bash postman/run_newman.sh
```
On Windows, run this inside **Git Bash** or **WSL**, or use Docker below.

### 4. Docker (no local browser setup needed)
```bash
docker compose run --rm api-tests
docker compose run --rm ui-tests
docker compose run --rm newman
```
Reports are mounted back to `./reports/`.

---

## Postman/Newman vs. Pytest

| Use Case | Postman + Newman | Python + Pytest |
| :--- | :--- | :--- |
| Quick manual testing & sharing collections | Easier (visual UI + single JSON file) | Takes more setup |
| Chaining API setup into UI tests | Limited | Built in with fixtures |
| Parallel runs with isolated data | Separate CLI invocations | Built in (`pytest-xdist`) |
| Schema validation | Built in (`pm.response.to.have.jsonSchema`) | `jsonschema` helper in Python |

---

## CI/CD & Reports

The workflow in `.github/workflows/ci.yml` runs on pushes to `main`, pull requests, manual dispatch, and a nightly schedule (`02:30 UTC` / `08:00 IST`).

To publish reports online:
1. Open the repo on GitHub and go to **Settings -> Pages**.
2. Set **Source** to **GitHub Actions**.
3. After the next run on `main`, GitHub Pages serves:
   - Merged Allure report at `/allure`
   - `pytest-html` reports for API, Chrome UI, and Firefox UI
   - Newman `htmlextra` report

# Hybrid UI + API + BDD E-Commerce Automation Framework

![CI Pipeline](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/ci.yml/badge.svg)

This repo is an end-to-end test automation framework built for [Automation Exercise](https://automationexercise.com/) using **Python, Pytest, Selenium WebDriver, pytest-bdd (Gherkin), Postman/Newman, Docker, and GitHub Actions**.

I built it to avoid slow, flaky UI-only test setups. Instead of signing up and deleting accounts through the browser before every test, a Pytest fixture (`test_user`) creates a unique user via the REST API, the Selenium / BDD test runs the main user journey, and the API deletes the account during teardown.

---

## Live Reports & Embedded Documentation

GitHub Pages publishes all reports automatically from `main` (including embedded **Run Summary**, **Previous Runs** and **Documentation** tabs inside the Allure sidebar):

- **Reports Hub:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/
- **Allure Report (Merged API + UI + BDD + Sidebar Panels):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/
- **Run Summary inside Allure (date/time, runtime, counts, pass %, previous pass %, build details & software versions):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#run-summary
- **Previous Runs inside Allure (last 7 days of archived reports + run IDs):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#previous-runs
- **Documentation inside Allure:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#documentation
- **Standalone Documentation:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/docs/

---

## Architecture

```mermaid
flowchart LR
    API["Pytest API Suite\n(requests + jsonschema · 14)"] --> APP["Automation Exercise\nWeb UI + REST API"]
    UI["Pytest UI & E2E Suite\n(Selenium POM · 7)"] --> APP
    BDD["pytest-bdd Scenarios\n(Gherkin + POM · 7)"] --> APP
    NM["Postman + Newman CLI\n(CSV DDT + Schema · 23 reqs)"] --> APP
    API --> REP["Allure 2.46.2 + pytest-html\n+ Base64 Failure Screenshots"]
    UI --> REP
    BDD --> REP
    NM --> REP
    REP --> GHP["GitHub Pages + Sidebar Docs"]
```

---

## Latest Verified Test Runs

| Suite | Command | Result | Duration |
| :--- | :--- | :--- | :--- |
| API (parallel) | `pytest -n auto -m api` | 14 / 14 passed | 2.68s–3.38s |
| Chrome UI & E2E | `pytest -n 2 -m ui --browser=chrome --headless=true` | 7 / 7 passed | 20.71s (Docker) |
| Firefox UI & E2E | `BROWSER=firefox docker compose run --rm ui-tests` | 7 / 7 passed | 44.39s (Docker) |
| BDD Scenarios (`pytest-bdd`) | `pytest -n 2 -m bdd --browser=chrome --headless=true` | 7 / 7 passed | 28.35s |
| Postman + Newman CLI | `bash postman/run_newman.sh` | 23 / 23 reqs passed | ~4–5.5s |

All browser tests run with zero `time.sleep()` calls using explicit `WebDriverWait` conditions and ad-overlay recovery.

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

### 3. BDD Scenarios (`tests/bdd/`, `pytest-bdd` / Gherkin) — 7 scenarios
Plain-English feature files reusing the exact same Page Objects, `test_user` fixture, `driver` fixture, and base64 screenshot hook (tagged `@bdd` separately from `@ui` so nothing runs twice):
- `auth.feature` — API-provisioned login/logout + invalid credentials `Scenario Outline` (2 examples)
- `cart.feature` — Product search `Scenario Outline` (`Top`, `Dress`) + add & remove product from cart
- `checkout.feature` — Full hybrid API-setup -> UI purchase -> API-cleanup E2E checkout scenario

### 4. Postman + Newman (`postman/`) — 23 requests (14 + 9 CSV DDT)
- `01 - Catalog & Search`: Products/Brands schema checks, response time `< 5000ms`, and CSV data-driven search (`postman/data/search_terms.csv`)
- `02 - Account Lifecycle`: Chained environment variables across `Create -> Get -> Verify Login -> Update -> Delete`
- `03 - Negative, Boundary & Method Checks`: `400`, `404`, and `405` validations

> **Two quirks about Automation Exercise worth knowing:**
> 1. Most endpoints return HTTP `200` even for `201`, `400`, `404`, and `405`, putting the real code inside the JSON `responseCode` field. Both Pytest and Postman check both values.
> 2. Cart and checkout do not have public REST APIs on this site, so those flows are tested through Selenium UI/BDD tests instead of Postman/API tests.

---

## Types of Testing Performed

Smoke · Regression (nightly at **08:00 AM IST / 02:30 UTC**) · Functional UI · Hybrid End-to-End · REST API Integration · JSON Schema Contract Validation · CRUD Lifecycle · Negative & Boundary · HTTP Method (`405`) · Data-Driven Testing (Pytest + CSV) · **Behavior-Driven Development (BDD / Gherkin)** · Cross-Browser (Chrome & Firefox) · Parallel Execution (`pytest-xdist`) · SLA Latency Check (Newman `< 5000ms`).

---

## Key Design Choices

- **No `time.sleep()` anywhere:** All browser waits live in `src/pages/base_page.py` using explicit `WebDriverWait`.
- **Ad-overlay & vignette recovery:** Automation Exercise serves Google Auto Ads that can block or swallow clicks. `BasePage.dismiss_ad_overlays()` clears them before clicks, and `click_and_wait_for_url()` recovers once from swallowed clicks or `#google_vignette`.
- **Parallel-safe test data:** `src/utils/data_factory.py` generates unique emails with `Faker` + `uuid4`, so running `pytest -n auto` never collides on duplicate accounts.
- **Self-contained failure screenshots:** `pytest_runtest_makereport` in `conftest.py` captures PNGs on failure, attaches them to Allure, and embeds them as inline **base64** inside `pytest-html` (no broken external links).
- **Retry on transient 5xx:** `APIClient` in `src/api/client.py` wraps `requests.Session` with `HTTPAdapter` retries for `500/502/503/504` responses, explicit timeouts, and HTTP 403 / non-JSON diagnostics.
- **Reusable BDD layer:** `pytest-bdd` step definitions delegate directly to existing Page Objects and share per-scenario state via a function-scoped `bdd_context` fixture in `tests/bdd/step_defs/conftest.py`.

---

## Project Structure

```text
hybrid-ecommerce-automation/
├── .github/workflows/ci.yml    # 7-job CI pipeline: API, Newman, Chrome, Firefox, BDD, Allure+Pages, Email
├── scripts/
│   ├── allure_history.py       # Trims Allure history (trend + per-test + run-metadata) to the rolling last 7 days
│   ├── allure_archive.py       # Archives full Allure reports for the last 7 days + enriched runs.json manifest
│   ├── build_run_summary.py    # Builds public/allure/run-summary.json (date/time, runtime, pass %, versions, failures)
│   ├── collect_versions.py     # Collects/merges runtime, browser & library versions from every CI job
│   └── send_report_email.py    # Sends the enriched post-run summary email + plain-text summary attachment
├── docs/
│   ├── documentation-injector.js # Injects "Run Summary" + "Previous Runs" + "Documentation" tabs into Allure sidebar
│   ├── run-summary.html        # Sidebar panel: date/time, runtime, counts, pass %, prev pass %, build details & versions
│   ├── previous-runs.html      # Sidebar panel listing last-7-days archived runs with Run #, Actions run ID, pass % & links
│   └── index.html              # Full verbose technical docs (light/dark themes)
├── config/settings.py          # Loads URLs, browser, timeouts & report paths from env
├── conftest.py                 # CLI flags, WebDriver setup, test_user fixture & base64 screenshots
├── src/
│   ├── api/
│   │   ├── client.py           # requests.Session wrapper with retries and diagnostics
│   │   ├── catalog_api.py      # Products, brands & search endpoints
│   │   ├── user_api.py         # Account CRUD & login verification endpoints
│   │   └── schemas.py          # Draft-07 JSON schemas and check_schema() helper
│   ├── pages/
│   │   ├── base_page.py        # Explicit waits, ad cleanup, click_and_wait_for_url()
│   │   ├── home_page.py        # Top nav links and logged-in check
│   │   ├── login_page.py       # Login form and error message lookup
│   │   ├── products_page.py    # Search bar and add-to-cart popup
│   │   ├── cart_page.py        # Cart rows, item removal, checkout button
│   │   └── checkout_page.py    # Delivery address check, payment form, confirmation
│   └── utils/data_factory.py   # make_user() and fake_card() helpers
├── tests/
│   ├── api/                    # Catalog contract tests & user lifecycle tests (14)
│   ├── ui/                     # Classic POM auth, search/cart & checkout E2E tests (7)
│   └── bdd/
│       ├── features/           # Gherkin feature files: auth, cart, checkout
│       └── step_defs/          # Shared conftest + thin pytest-bdd step definitions (7)
├── postman/
│   ├── collections/            # Postman v2.1 collection (3 folders, 14 requests)
│   ├── environments/           # Base URL & chained runtime variables
│   ├── data/search_terms.csv   # CSV rows for Newman data-driven search
│   └── run_newman.sh           # Runs full collection + CSV DDT; guarantees htmlextra output
├── Dockerfile                  # python:3.12-slim + Chromium + Firefox ESR + geckodriver + Newman
├── docker-compose.yml          # Shared image anchor across api-tests, ui-tests, bdd-tests, newman
├── .dockerignore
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
# Run API tests in parallel (14 tests)
pytest -n auto -m api

# Run UI smoke tests on headless Chrome
pytest -m "ui and smoke" --browser=chrome --headless=true

# Run all UI tests on Chrome or visible Firefox
pytest -n 2 -m ui --browser=chrome --headless=true
pytest -m ui --browser=firefox --headless=false

# Run BDD (Gherkin / pytest-bdd) scenarios (7 scenarios)
pytest -n 2 -m bdd --browser=chrome --headless=true

# Run only hybrid E2E tests (UI + BDD)
pytest -m e2e --browser=chrome --headless=true

# Run everything marked regression
pytest -m regression --browser=chrome --headless=true
```

Markers defined in `pytest.ini`: `smoke`, `regression`, `api`, `ui`, `e2e`, `bdd`.

HTML reports are saved under `reports/` (for example `reports/pytest_report.html`), and Allure raw results go into `reports/allure-results/`.

### 3. Postman + Newman CLI
```bash
bash postman/run_newman.sh
```
Uses globally installed `newman` + `newman-reporter-htmlextra` if available, or falls back to `npx --yes -p newman -p newman-reporter-htmlextra` automatically so `reports/newman/newman_report.html` is always generated.

### 4. Docker (no local browser setup needed)
```bash
docker compose run --rm api-tests
docker compose run --rm ui-tests
BROWSER=firefox docker compose run --rm ui-tests
docker compose run --rm bdd-tests
docker compose run --rm newman
```
Reports are mounted back to `./reports/`.

---

## CI/CD & Reports

The workflow in `.github/workflows/ci.yml` runs on pushes to `main`, pull requests, manual dispatch, and a nightly schedule (`02:30 UTC` / `08:00 AM IST`, with a fallback slot at `02:45 UTC` / `08:15 AM IST`).

Jobs executed:
1. **`schedule-gate`** — runs on every event; for scheduled events it checks GitHub's API and lets only the earliest same-day scheduled run execute, so the 08:15 IST fallback is skipped if the primary 08:00 IST run started (and vice versa if the primary slot was dropped/delayed).
2. **`api-pytest`** — 14 parallel REST API tests
3. **`newman-api`** — Postman collection + CSV data-driven search (23 requests)
4. **`ui-pytest` (matrix: `chrome`, `firefox`)** — 7 cross-browser UI & E2E tests
5. **`bdd-pytest` (`chrome`)** — 7 `pytest-bdd` Gherkin scenarios
6. **`build-report`** (`main` non-PR) — restores the Allure history + archived-report caches (last 7 days), merges all Allure results via Allure CLI `2.46.2` on Java 17, trims history by timestamp, merges software versions from every test job, injects the **Run Summary** + **Previous Runs** + **Documentation** sidebar tabs, builds the enriched `run-summary.json`, archives the full report under `allure/archive/<run_number>/` and prunes records older than 7 days, builds `index.html`, and uploads `combined-qa-report`
7. **`deploy-pages`** (`main` non-PR) — deploys the combined reports to GitHub Pages
8. **`notify-email`** (`main` non-PR, `always()`) — emails the enriched run summary (date/time, runtime, pass/fail/error/skipped, pass %, previous pass %, build details, software versions, suite breakdown, failures, slowest tests, tags, last-7-days trend) with a plain-text `qa-summary-run-<N>.txt` attachment and links to the hosted reports/artifacts (skipped with a warning when SMTP secrets are not configured; email is not sent for pull-request runs)

### Allure History & Archived Reports (Last 7 Days)

Retention is **time based, not run-count based**. Every report build seeds `allure-results/history/` from the previous report's history and after generation deletes every record older than the rolling **last 7 days** (`now - 7 × 24h`, UTC):

- `history-trend.json`, `duration-trend.json`, `categories-trend.json`, `retry-trend.json` — newest-first run summaries, filtered in **both** `allure/history/` (carry-over data for the next run) and `allure/widgets/` (what the rendered trend charts load)
- `history.json` — per-test status history filtered by each item's `time.start` timestamp
- `run-metadata.json` — alongside the Allure history files, records every run's timestamp, Actions run ID/URL, build details, counts and pass % so trend entries can be aged out reliably (Allure's trend JSON itself has no timestamp field)

The trimmed history (including `run-metadata.json`) is stored in the GitHub Actions cache (`allure-history-<run_id>-<run_attempt>`) and restored on the next run; `allure-results/executor.json` labels each trend point with its **Run #** and GitHub Actions link. Legacy trend entries that pre-date `run-metadata.json` are migrated once with the first date-based run timestamp and age out automatically after 7 days. The cache is refreshed by every push and nightly run (GitHub evicts caches unused for 7 days), and history starts fresh if the cache is ever evicted.

### Run Summary Panel (Inside Allure)

Open the Allure report and click **Run Summary** in the left sidebar (or go directly to `/allure/#run-summary`). The panel is driven by `public/allure/run-summary.json` and shows, for the current run (or the archived run being viewed):

- **Result & test counts:** PASS/FAIL, total / passed / failed / errors (Allure `broken`) / skipped / unknown / retries
- **Date & time + runtime:** run start (UTC), test start/finish, report generated timestamp, Allure test wall-clock runtime and elapsed time at report build
- **Pass metrics:** pass percentage (`passed / total`), **previous run pass percentage**, delta in percentage points (▲/▼), and previous run details
- **Build details:** Run #, Actions run ID/link, attempt, workflow, trigger/event, branch, commit SHA, actor, repository
- **Suites & test details:** per-suite PASS/FAIL + counts + pass %, failing/broken test list with messages, slowest tests, tag/marker breakdown, retry count
- **Software versions:** Python, OS, Java, Allure CLI, Chrome/Firefox, Node.js, Newman + htmlextra, pytest, pytest-xdist, pytest-html, pytest-rerunfailures, allure-pytest, pytest-bdd, Selenium, requests, jsonschema, python-dotenv, Faker — merged from every test job via `scripts/collect_versions.py`
- **Environment:** Base/API URL, browser, headless mode, waits, timeouts, API retries, screenshot setting
- **Trend table:** all runs inside the last 7 days with date/time, runtime, P/F/E/S counts, total, pass %, delta, previous pass %, Actions link and archived report link
- **Retention note:** current cutoff timestamp and policy

Each test job also writes richer version details into Allure's `environment.properties` (`Selenium`, `pytest-bdd`, `allure-pytest`, etc.), and `scripts/collect_versions.py` captures browser/Node/Newman versions in the job that executed them before `build-report` merges them into `public/allure/software.json`.

### Previous Run Reports with IDs (Inside Allure)

Open the Allure report and click **Previous Runs** in the left sidebar (or go directly to `/allure/#previous-runs`). The panel lists all runs from the **rolling last 7 days** with:

- **Run #** (GitHub Actions run number), date/time and test runtime
- **Actions run ID** (clickable link to the workflow run)
- PASS/FAIL result, **pass %**, delta vs previous run, **previous run pass %**, and passed/total counts (plus failed/errors/skipped)
- Build details (trigger, branch, commit SHA, actor) and a compact software-version summary (hover for all versions)
- An **Open report** button that loads that run's complete archived Allure report, plus an Artifacts link

Each run's full report is archived at `allure/archive/<run_number>/` and described by `allure/archive/runs.json` (including date/time, runtime, counts, pass %, previous pass %, build details, software versions, environment, suites, failures, slowest tests, tag breakdown and links). The archive store is persisted in the Actions cache `allure-runs-<run_id>-<run_attempt>`; on every build `scripts/allure_archive.py` deletes stored runs (report folders + metadata JSON) whose run timestamp is older than the rolling 7-day cutoff, rebuilds `public/allure/archive/` from the kept runs, and writes the derived `previous_pass_percentage` / delta for every entry. Archived reports receive the latest `docs/` helpers, so **Run Summary**, **Previous Runs** and **Documentation** keep working while browsing older reports.

**How to check prior Allure trends:** open Allure → **Trends** (the sidebar graph widgets such as *Trend* / *Duration* / *Categories*), the **Run Summary** trend table, or the **Previous Runs** panel — each point is labelled `Run #<number>` and matches the run table. Records older than 7 days are deleted automatically from the Allure history cache, the archive store, `public/allure/archive/` and `runs.json`; the Reports Hub and email only show/trend runs inside that 7-day window.

### Email Report Notifications

`notify-email` sends an HTML + plain-text email after each `main` / nightly / manual run (including failed runs) using only Python's standard library (`scripts/send_report_email.py`). Add these **Repository → Settings → Secrets and variables → Actions** entries:

| Type | Name | Required | Value / example |
| :--- | :--- | :---: | :--- |
| Secret | `SMTP_USERNAME` | ✅ | Gmail address used to send, e.g. `you@gmail.com` |
| Secret | `SMTP_PASSWORD` | ✅ | Gmail **App Password** (16 chars; requires 2-Step Verification) |
| Secret | `MAIL_TO` | ✅ | Recipient(s), comma-separated: `you@gmail.com, qa@team.com` |
| Secret | `MAIL_FROM` | — | From address (defaults to `SMTP_USERNAME`) |
| Variable | `SMTP_HOST` | — | Defaults to `smtp.gmail.com` |
| Variable | `SMTP_PORT` | — | Defaults to `465` (SSL); any other port uses STARTTLS |
| Variable | `MAIL_SUBJECT_PREFIX` | — | Defaults to `[QA]` |
| Variable | `PAGES_BASE_URL` | — | Defaults to the derived `https://<owner>.github.io/<repo>/` |

> Gmail: enable 2-Step Verification → create an **App Password** at https://myaccount.google.com/apppasswords and use that as `SMTP_PASSWORD` (not your account password). The email attaches only a plain-text summary (`qa-summary-run-<N>.txt`) plus links to the Allure report, Run Summary, Previous Runs, Reports Hub and workflow artifacts, because Gmail rejects zip archives containing the HTML/JS Allure report with `552 5.7.0 BlockedMessage`. If secrets are missing the job logs a warning instead of failing.

The email subject includes the outcome, pass percentage, previous-run pass percentage and run number. The HTML body and plain-text attachment include: run date/time (UTC), runtime, total/passed/failed/errors/skipped counts, pass percentage, previous-run pass percentage and delta, full build details (Run #, Actions run ID link, attempt, trigger, branch, commit, actor, timestamps), per-suite results, failing/broken tests with messages, slowest tests, tag/marker breakdown, retries, all collected software versions, test environment/configuration (version keys are excluded from this section so they are not duplicated under Software Versions), and the rolling last-7-days trend table with per-run date/time, runtime, counts, pass %, previous pass % and Actions links. The retention cutoff and auto-deletion note is also shown.

Preview the email locally without sending anything:

```bash
python3 scripts/send_report_email.py --public-dir public --dry-run --preview-out qa_email_preview.html --text-out qa_summary.txt
```

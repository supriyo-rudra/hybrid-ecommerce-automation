# Hybrid UI + API + BDD E-Commerce Automation Framework

[![PR Validation](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/pr-validation.yml/badge.svg)](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/pr-validation.yml)
[![Daily Quality](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/daily-quality.yml/badge.svg)](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/daily-quality.yml)
[![Nightly Regression](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/nightly-regression.yml/badge.svg)](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/nightly-regression.yml)
[![Weekly Extended](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/weekly-extended.yml/badge.svg)](https://github.com/supriyo-rudra/hybrid-ecommerce-automation/actions/workflows/weekly-extended.yml)

This repo is an end-to-end test automation framework built for [Automation Exercise](https://automationexercise.com/) using **Python, Pytest, Selenium WebDriver, pytest-bdd (Gherkin), Postman/Newman, Docker, and GitHub Actions**.

I built it to avoid slow, flaky UI-only test setups. Instead of signing up and deleting accounts through the browser before every test, a Pytest fixture (`test_user`) creates a unique user via the REST API, the Selenium / BDD test runs the main user journey, and the API deletes the account during teardown.

---

## Live Reports & Embedded Documentation

GitHub Pages publishes all reports automatically from `main` (including embedded **Run Summary**, **Previous Runs** and **Documentation** tabs inside the Allure sidebar):

- **Reports Hub:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/
- **Allure Report (Merged API + UI + BDD + Sidebar Panels):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/
- **Run Summary inside Allure (date/time, runtime, counts, pass %, previous pass %, build details, trigger/batch tags, FULL RUN flag, executed scripts & software versions):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#run-summary
- **Previous Runs inside Allure (last 7 days of archived reports + run IDs):** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#previous-runs
- **Documentation inside Allure:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/allure/#documentation
- **Standalone Documentation:** https://supriyo-rudra.github.io/hybrid-ecommerce-automation/docs/

---

## Architecture

```mermaid
flowchart LR
    API["Pytest API Suite\n(contract, CRUD, negative, boundary, CSV DDT, SLA · 37)"] --> APP["Automation Exercise\nWeb UI + REST API"]
    UI["Pytest UI & E2E Suite\n(Selenium POM · 7)"] --> APP
    BDD["pytest-bdd Scenarios\n(Gherkin + POM · 7)"] --> APP
    NM["Postman + Newman CLI\n(CSV DDT + Schema + SLA · 23 reqs)"] --> APP
    STAB["Framework Stability Checks\n(no network · 21)"] --> REP
    API --> REP["Allure 2.46.2 + pytest-html\n+ JUnit XML + Base64 Screenshots"]
    UI --> REP
    BDD --> REP
    NM --> REP
    REP --> GHP["GitHub Pages + Sidebar Docs"]
    WF["4 Pipelines: PR Validation · Daily Quality ·\nNightly Regression · Weekly Extended"] --> API
    WF --> UI
    WF --> BDD
    WF --> NM
    WF --> STAB
```

---

## Latest Verified Test Runs

| Suite | Command | Result | Duration |
| :--- | :--- | :--- | :--- |
| API (parallel, full) | `pytest -n auto -m api --reruns 1` | 37 / 37 passed | 20.08s |
| Daily quality API selection | `pytest -n auto -m "api and (negative or boundary or method or data_driven) and not extended"` | 24 / 24 passed | 9.18s |
| Framework stability + execution reporting | `pytest -m stability` | 21 / 21 passed | 1.10s |
| Chrome UI smoke | `pytest -m "ui and smoke" --browser=chrome --headless=true` | 2 / 2 passed | local Chromium run |
| Chrome UI & E2E (full) | `pytest -n 2 -m ui --browser=chrome --headless=true` | 7 / 7 passed | 20.71s (Docker) |
| Firefox UI & E2E | `BROWSER=firefox docker compose run --rm ui-tests` | 7 / 7 passed | 44.39s (Docker) |
| BDD Scenarios (`pytest-bdd`) | `pytest -n 2 -m bdd --browser=chrome --headless=true` | 7 / 7 passed | 28.35s |
| Postman + Newman CLI | `bash postman/run_newman.sh` | 23 / 23 reqs passed | ~4–5.5s |

All browser tests run with zero `time.sleep()` calls using explicit `WebDriverWait` conditions and ad-overlay recovery. Full API/daily/stability and local Chrome smoke results above were re-verified locally with Python 3.12 and Chromium 156; the remaining full-suite rows are the last verified Docker/CI results.

---

## What Tests Are Covered

### 1. Pytest API Suite (`tests/api/`) — 37 tests
- `GET /productsList` and `GET /brandsList` checked against Draft-07 JSON schemas
- `POST /searchProduct` parametrized with `top`, `tshirt`, and `jean`
- Negative checks: missing search parameter (`400`), invalid login (`404`), missing login fields (`400`), duplicate account email, missing email/name/password fields on account endpoints
- Unsupported HTTP methods: `POST /productsList`, `PUT /brandsList`, `DELETE /verifyLogin`, `GET /verifyLogin` (`405`)
- Boundary checks: empty search returns catalog; whitespace-only, 300-character and special-character queries return an empty list
- CSV data-driven search (`tests/api/test_data_driven_api.py` + `data/csv/search_products.csv`): `daily` tier rows run in Daily Quality; `extended` rows are tagged `extended` and run only in Weekly Extended
- SLA latency baseline (`tests/api/test_performance_sla_api.py`): 3 samples per endpoint against `SLA_MAX_MS` (default `5000` ms), with metrics attached to Allure
- Full user account lifecycle in one test: `Create -> Get -> Verify Login -> Update -> Delete` (cleanup always runs inside `finally`)

### Framework Stability & Reporting Suite (`tests/test_framework_stability.py` + `tests/test_execution_reporting.py`) — 21 tests
- No external network required. `test_framework_stability.py` (15) validates registered markers, absence of `time.sleep()` in framework/test code, CSV schema/rows, parallel-safe Faker data, Draft-07 schema validity, POM class structure, and presence/triggers of the four CI workflows plus reusable reporting workflow and preflight action.
- `test_execution_reporting.py` (6) covers every workflow/trigger scenario (PR `push`/`pull_request`/`workflow_dispatch`, Daily & Nightly `schedule` primary/fallback + `workflow_dispatch`, Weekly `schedule` primary/fallback + `workflow_dispatch`), asserting that the run summary, Docs panels, archive manifest and email (subject, HTML + plain-text) contain trigger tags, batch tags, FULL RUN status, stage marker selections, configured scripts, helper scripts and actual Allure script breakdowns. Runs in Weekly Extended (and locally on demand).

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

### Test Data Management
- **Runtime users:** `src/utils/data_factory.py` uses `Faker` + `uuid4` so every test (and every `pytest-xdist` worker) creates a unique account, and fixtures delete accounts in `finally` blocks — no shared mutable test data and no parallel collisions.
- **CSV data:** `data/csv/search_products.csv` holds search queries with `expected_min_results`, `expected_product_contains` and `tier` (`daily` / `extended`); `tests/api/test_data_driven_api.py` loads it with `csv.DictReader` and attaches the `extended` marker per row. `postman/data/search_terms.csv` drives the Newman CSV iterations.
- **Static expectations & payloads:** JSON Schema constants live in `src/api/schemas.py`; env-driven settings live in `config/settings.py` / `.env.example`.

---

## Types of Testing Performed

Smoke · Functional UI · Hybrid End-to-End · REST API Integration · JSON Schema Contract Validation · CRUD Lifecycle · Negative & Boundary Value Analysis · HTTP Method (`405`) · Data-Driven Testing (Pytest + CSV & Newman CSV) · **Behavior-Driven Development (BDD / Gherkin)** · Cross-Browser (Chrome & Firefox) · Parallel Execution (`pytest-xdist`) · SLA Latency Check (Newman & Pytest `< 5000ms`) · Framework Stability Checks.

Scheduling: **Daily Quality** and **Nightly Regression** at **08:00 AM IST (02:30 UTC)** with a 08:15 IST (02:45 UTC) fallback slot; **Weekly Extended** every Sunday at **03:00 AM IST (Saturday 21:30 UTC)** with a 03:15 IST (Saturday 21:45 UTC) fallback. Each scheduled workflow deduplicates its own fallback via `scripts/schedule_gate.py`.

---

## Key Design Choices

- **No `time.sleep()` anywhere:** All browser waits live in `src/pages/base_page.py` using explicit `WebDriverWait`.
- **Ad-overlay & vignette recovery:** Automation Exercise serves Google Auto Ads that can block or swallow clicks. `BasePage.dismiss_ad_overlays()` clears them before clicks, and `click_and_wait_for_url()` recovers once from swallowed clicks or `#google_vignette`.
- **Parallel-safe test data:** `src/utils/data_factory.py` generates unique emails with `Faker` + `uuid4`, so running `pytest -n auto` never collides on duplicate accounts.
- **Self-contained failure screenshots:** `pytest_runtest_makereport` in `conftest.py` captures PNGs on failure, attaches them to Allure, and embeds them as inline **base64** inside `pytest-html` (no broken external links).
- **Retry on transient 5xx:** `APIClient` in `src/api/client.py` wraps `requests.Session` with `HTTPAdapter` retries for `500/502/503/504` responses, explicit timeouts, and HTTP 403 / non-JSON diagnostics.
- **Reusable BDD layer:** `pytest-bdd` step definitions delegate directly to existing Page Objects and share per-scenario state via a function-scoped `bdd_context` fixture in `tests/bdd/step_defs/conftest.py`.
- **Marker-driven CI selection:** tests carry `api`, `ui`, `bdd`, `smoke`, `regression`, `e2e`, `negative`, `boundary`, `method`, `data_driven`, `crud`, `schema`, `performance`, `stability`, and `extended` markers (`pytest.ini` uses `--strict-markers`), so each pipeline runs only its intended slice instead of repeating every suite.
- **Resilient CI building blocks:** all `main`/scheduled runs share `.github/workflows/_reporting.yml` (Allure/JUnit/HTML merge, 7-day history/archive, Pages deploy, email); `.github/actions/target-preflight` centralises HTTP 403/HTML interstitial skipping; `scripts/schedule_gate.py` deduplicates primary/fallback cron runs per workflow.
- **Execution-aware reporting (`scripts/execution_profile.py`):** one canonical catalog maps every workflow + trigger (including primary/fallback cron slot and manual dispatch) to its batch (`smoke`, `quality`, `regression`, `full`/`extended`), trigger tags, batch tags, FULL RUN flag, stage marker/command details, configured test scripts and shared helper scripts. `build_run_summary.py` writes this into `run-summary.json` (plus actual per-file test results parsed from Allure), and the Run Summary panel, Previous Runs panel, Email HTML and plain-text attachment all render it.
- **Browser diagnostics:** Chrome captures console logs via `goog:loggingPrefs`; failure diagnostics in Allure include browser context, redacted API details, console log excerpts (where supported) and inline base64 screenshots. Browser/driver overrides (`CHROME_BINARY`, `CHROMEDRIVER_PATH`, `FIREFOX_BINARY`, `GECKODRIVER_PATH`) are available for local/container setups.

---

## Project Structure

```text
hybrid-ecommerce-automation/
├── .github/
│   ├── actions/target-preflight/action.yml  # Composite preflight: skip cleanly on HTTP 403 / HTML interstitial
│   └── workflows/
│       ├── pr-validation.yml        # Push/PR to main: API smoke/schema/CRUD, UI smoke, BDD smoke (+ report on main push)
│       ├── daily-quality.yml        # 08:00 IST + fallback: negative, boundary, 405, CSV DDT, Newman SLA, Chrome+Firefox E2E
│       ├── nightly-regression.yml   # 08:00 IST + fallback: API/UI/BDD full regression with pytest-xdist
│       ├── weekly-extended.yml      # Sun 03:00 IST + fallback: full + extended CSV, cross-browser, SLA, CI stability
│       └── _reporting.yml           # Reusable workflow_call: Allure merge, history/archive, Pages deploy, email
├── scripts/
│   ├── schedule_gate.py        # Per-workflow same-day schedule dedupe (primary vs fallback cron)
│   ├── allure_history.py       # Trims Allure history (trend + per-test + run-metadata) to the rolling last 7 days
│   ├── allure_archive.py       # Archives full Allure reports for the last 7 days + enriched runs.json manifest
│   ├── execution_profile.py    # Canonical workflow/trigger/batch/FULL RUN/script catalog for reports & email
│   ├── build_run_summary.py    # Builds public/allure/run-summary.json (date/time, runtime, pass %, execution profile, scripts, versions, failures)
│   ├── collect_versions.py     # Collects/merges runtime, browser & library versions from every CI job
│   └── send_report_email.py    # Sends the enriched post-run summary email + plain-text summary attachment
├── data/csv/search_products.csv # CSV-driven API search data (daily + extended tiers)
├── docs/
│   ├── documentation-injector.js # Injects "Run Summary" + "Previous Runs" + "Documentation" tabs into Allure sidebar
│   ├── run-summary.html        # Sidebar panel: date/time, runtime, pass %, build details, execution profile (trigger/batch/FULL RUN/scripts) & versions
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
│   ├── api/                    # Catalog, lifecycle, negative/boundary/405, CSV DDT & SLA tests (37)
│   ├── test_framework_stability.py # Framework integrity checks, no network required (15)
│   ├── test_execution_reporting.py # Workflow/trigger/batch/FULL RUN/script coverage for summary, docs & email (6)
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
# Full API suite in parallel (37 tests: contract, CRUD, negative, boundary, CSV DDT, SLA)
pytest -n auto -m api --reruns 1

# PR validation slices
pytest -n auto -m "api and (smoke or crud or schema)" --reruns 1
pytest -m "ui and smoke" --browser=chrome --headless=true --reruns 1
pytest -m "bdd and smoke" --browser=chrome --headless=true --reruns 1

# Daily quality slices
pytest -n auto -m "api and (negative or boundary or method or data_driven) and not extended" --reruns 1
pytest -m "ui and (e2e or negative)" --browser=chrome --headless=true --reruns 1
pytest -m "ui and (e2e or negative)" --browser=firefox --headless=true --reruns 1

# Nightly regression slices
pytest -n auto -m "api and regression and not extended" --reruns 1
pytest -n 2 -m "ui and regression" --browser=chrome --headless=true --reruns 1
pytest -n 2 -m "bdd and regression" --browser=chrome --headless=true --reruns 1

# Weekly extended slices
pytest -n auto -m api --reruns 1
pytest -m extended --reruns 1
pytest -n 2 -m ui --browser=chrome --headless=true --reruns 1
pytest -m stability

# Run all UI tests on Chrome or visible Firefox
pytest -n 2 -m ui --browser=chrome --headless=true
pytest -m ui --browser=firefox --headless=false

# Run only hybrid E2E tests (UI + BDD)
pytest -m e2e --browser=chrome --headless=true

# Run everything marked regression
pytest -m regression --browser=chrome --headless=true

# Local browser/driver overrides (example: Termux/Chromium)
# CHROME_BINARY=/usr/bin/chromium CHROMEDRIVER_PATH=/usr/bin/chromedriver \
#   pytest -m "ui and smoke" --browser=chrome --headless=true
```

Markers defined in `pytest.ini`: `smoke`, `regression`, `api`, `ui`, `e2e`, `bdd`, `negative`, `boundary`, `method`, `data_driven`, `crud`, `schema`, `performance`, `stability`, `extended`.

HTML reports are saved under `reports/` (for example `reports/pytest_report.html`), Allure raw results go into `reports/allure-results/`, and CI adds JUnit XML (`--junitxml=reports/junit-*.xml`). `SLA_MAX_MS` (default `5000`) controls the latency ceiling for Pytest SLA checks.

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

The old monolithic `ci.yml` was split into **four focused workflows** plus one reusable reporting workflow in `.github/workflows/`:

| Workflow | Trigger / Schedule (UTC) | Test selection (markers) | Purpose |
| :--- | :--- | :--- | :--- |
| `pr-validation.yml` | `push` to `main`, `pull_request` targeting `main`, `workflow_dispatch` | API `api and (smoke or crud or schema)` (4); UI `ui and smoke` on Chrome (2); BDD `bdd and smoke` on Chrome (2) | Fast PR/push gate: smoke, functional UI, REST API, JSON Schema, CRUD lifecycle, BDD/Gherkin. Reports/Pages/email run only on `main` push or manual dispatch, never on PRs. |
| `daily-quality.yml` | `schedule` `30 2 * * *` + fallback `45 2 * * *` (08:00 / 08:15 IST), `workflow_dispatch` | API `api and (negative or boundary or method or data_driven) and not extended` (24); Newman full collection + CSV DDT + SLA `<5000ms` (23 requests); UI `ui and (e2e or negative)` on **Chrome + Firefox** (4 per browser) | Daily quality: negative, boundary value, HTTP 405, CSV data-driven, cross-browser hybrid E2E, Newman SLA. |
| `nightly-regression.yml` | `schedule` `30 2 * * *` + fallback `45 2 * * *` (08:00 / 08:15 IST), `workflow_dispatch` | API `api and regression and not extended` with `pytest-xdist` (30); UI `ui and regression` on Chrome + Firefox with `-n 2` (7 per browser); BDD `bdd and regression` on Chrome with `-n 2` (7) | Complete nightly regression across UI, API, CRUD and BDD. Newman SLA/DDT runs in Daily Quality and Weekly Extended to avoid duplicating the same collection at 08:00 IST. |
| `weekly-extended.yml` | `schedule` `30 21 * * 6` + fallback `45 21 * * 6` (Sunday 03:00 / 03:15 IST), `workflow_dispatch` | Full API `api` including extended CSV rows and SLA baseline (37); full UI `ui` on Chrome + Firefox (7 per browser); full BDD `bdd` (7); Newman full collection + SLA (23 requests); framework stability `stability` (21) | Weekly extended coverage — **FULL RUN**: full regression, extended data-driven scenarios, compatibility matrix, complete E2E, extended API validation, performance baseline, framework health checks. |

Shared behaviours:
- **Schedule gate (`scripts/schedule_gate.py`)** runs first in every scheduled workflow. For `schedule` events it lists same-day scheduled runs of *its own workflow file* (`daily-quality.yml`, `nightly-regression.yml`, `weekly-extended.yml`) via the GitHub API and only the earliest run ID executes. If the primary 08:00 IST (or Sunday 03:00 IST) slot starts, the fallback is skipped; if GitHub drops the primary slot, the fallback executes. Non-scheduled events always pass. API lookup failure fails open with a warning to avoid missing a regression.
- **Reusable reporting (`_reporting.yml`, `workflow_call`)** is invoked by all non-PR `main` runs (and push/manual runs) after test jobs:
  - `build-report` — restores Allure history + archived-report caches (last 7 days), downloads all job artifacts (Allure results, pytest-html, JUnit XML, Newman HTML/XML, screenshots, version files), generates merged Allure `2.46.2` on Java 17, trims history by timestamp, merges software versions, injects the **Run Summary** + **Previous Runs** + **Documentation** sidebar tabs, builds `run-summary.json`, archives the report under `allure/archive/<run_number>/` and prunes records older than 7 days, builds the Pages hub `index.html`, uploads `combined-qa-report`, and saves the refreshed caches. Caller `report` jobs share concurrency group `qa-report-pages` and inner jobs use `qa-build-report` / `qa-deploy-pages` (`cancel-in-progress: false`), serialising simultaneous daily/nightly reporting so Allure history/archive caches and Pages deployments are not raced.
  - `deploy-pages` — deploys the combined reports to GitHub Pages (serialised via `qa-deploy-pages`).
  - `notify-email` — emails the enriched run summary with a plain-text `qa-summary-run-<N>.txt` attachment and links to hosted reports/artifacts (skipped cleanly with a warning when SMTP secrets are absent).
- **Execution profile & full-run callout:** `scripts/execution_profile.py` is the single catalog mapping every workflow/trigger combination to its batch and tags. `push`/`pull_request`/`workflow_dispatch` trigger tags plus schedule slot tags (`primary-slot`/`fallback-slot`) are attached alongside batch tags (`smoke`, `quality`, `regression`, `full`/`extended`, `newman`, `sla`, `stability`, …). Weekly Extended (scheduled primary/fallback or manual dispatch) is explicitly flagged as **FULL RUN** in `run-summary.json`, the Run Summary panel, the Previous Runs panel, the email subject (`[FULL RUN]`), an amber HTML banner and the plain-text summary (`FULL RUN: YES`). Each report/email lists the stage marker selections, exact commands, configured test scripts, actual per-file Allure results and shared helper scripts; offline coverage lives in `tests/test_execution_reporting.py` (6 tests over 12 trigger scenarios).
- **Target preflight (`.github/actions/target-preflight`)** is a composite action shared by all test jobs. It probes `https://automationexercise.com/api/productsList`; HTTP 403 or HTTP 200 HTML interstitial sets `blocked=true`, emits a warning annotation and step-summary notice, and skips install/test steps rather than reporting a false code failure. Other errors (5xx, schema mismatch, assertion failure) still fail the pipeline.
- **No update to shared trigger config is needed:** scheduled workflows run on the default branch (`main`). GitHub pauses schedules after 60 days of repository inactivity, and cron slots may start a few minutes late.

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
- **Execution profile (trigger/batch/full-run/scripts):** workflow profile, batch name, run type, trigger label (including primary/fallback cron slot), trigger tag chips (`push`, `pull_request`, `schedule`, `primary-slot`/`fallback-slot`, `workflow_dispatch`, `manual`, …), batch tag chips (`smoke`, `negative`, `boundary`, `method`, `data_driven`, `newman`, `sla`, `regression`, `cross-browser`, `extended`, `full`, `stability`, …), an explicit **FULL RUN** banner for Weekly Extended (scheduled or manual), supported triggers, and configured stage count/workflow file
- **Scripts running in the batch:** a per-stage table listing each job/stage, markers, browsers, runner, command and configured scripts (e.g. `tests/api/test_catalog_api.py`, `tests/api/test_data_driven_api.py`, `data/csv/search_products.csv`, `postman/run_newman.sh`, `postman/collections/…`, `tests/bdd/features/*.feature`, `tests/test_framework_stability.py`, `tests/test_execution_reporting.py`), plus **Actual Test Scripts Executed (Allure)** with passed/total, status and pass % parsed from the merged Allure results, and a shared automation/reporting scripts table (`scripts/schedule_gate.py`, `scripts/build_run_summary.py`, `scripts/allure_history.py`, `scripts/allure_archive.py`, `scripts/send_report_email.py`, `scripts/collect_versions.py`, `.github/actions/target-preflight/action.yml`)
- **Suites & test details:** per-suite PASS/FAIL + counts + pass %, failing/broken test list with messages, slowest tests, executed-marker breakdown, retry count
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
- Build details (trigger, branch, commit SHA, actor), batch + `FULL RUN` badge from the execution profile, and a compact software-version summary (hover for all versions)
- An **Open report** button that loads that run's complete archived Allure report, plus an Artifacts link

Each run's full report is archived at `allure/archive/<run_number>/` and described by `allure/archive/runs.json` (including date/time, runtime, counts, pass %, previous pass %, build details, execution profile, script breakdown, software versions, environment, suites, failures, slowest tests, tag breakdown and links). The archive store is persisted in the Actions cache `allure-runs-<run_id>-<run_attempt>`; on every build `scripts/allure_archive.py` deletes stored runs (report folders + metadata JSON) whose run timestamp is older than the rolling 7-day cutoff, rebuilds `public/allure/archive/` from the kept runs, and writes the derived `previous_pass_percentage` / delta for every entry. Archived reports receive the latest `docs/` helpers, so **Run Summary**, **Previous Runs** and **Documentation** keep working while browsing older reports.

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
| Variable | `SLA_MAX_MS` | — | Defaults to `5000`; latency ceiling for the Weekly Extended Pytest SLA baseline (Newman SLA assertion is hard-coded at `<5000ms` in the collection) |

No other secrets are required: GitHub provides `github.token` for the read-only schedule-gate API lookup (no PAT needed), and all workflows use the repository `GITHUB_TOKEN` with least-privilege permissions (`contents: read`, `actions: read`, `pages: write`, `id-token: write`). Pull-request workflows never receive SMTP secrets or deploy permissions for writes beyond the read-only token. Optional browser overrides (`CHROME_BINARY`, `CHROMEDRIVER_PATH`, `FIREFOX_BINARY`, `GECKODRIVER_PATH`) and test env vars live in `.env.example`.

> Gmail: enable 2-Step Verification → create an **App Password** at https://myaccount.google.com/apppasswords and use that as `SMTP_PASSWORD` (not your account password). The email attaches only a plain-text summary (`qa-summary-run-<N>.txt`) plus links to the Allure report, Run Summary, Previous Runs, Reports Hub and workflow artifacts, because Gmail rejects zip archives containing the HTML/JS Allure report with `552 5.7.0 BlockedMessage`. If secrets are missing the job logs a warning instead of failing.

The email subject includes the outcome, pass percentage, previous-run pass percentage, run number, **batch** and (for Weekly Extended) a `[FULL RUN]` flag. The HTML body and plain-text attachment include: run date/time (UTC), runtime, total/passed/failed/errors/skipped counts, pass percentage, previous-run pass percentage and delta, full build details (Run #, Actions run ID link, attempt, trigger, branch, commit, actor, timestamps), **Execution Profile** (workflow profile, batch, run type, trigger label + trigger tag chips, batch tag chips, FULL RUN banner/YES-NO, supported triggers), **Scripts / Stages Run in This Batch** (stage name, job, runner, markers, browsers, configured script paths and exact command), **Actual Test Scripts Executed (Allure)** (per-file pass/total/pass %), **Shared Automation / Reporting Scripts**, per-suite results, failing/broken tests with messages, slowest tests, executed-marker breakdown, retries, all collected software versions, test environment/configuration (version keys are excluded from this section so they are not duplicated under Software Versions), and the rolling last-7-days trend table with per-run date/time, runtime, counts, pass %, previous pass % and Actions links. The retention cutoff and auto-deletion note is also shown.

Preview the email locally without sending anything:

```bash
python3 scripts/send_report_email.py --public-dir public --dry-run --preview-out qa_email_preview.html --text-out qa_summary.txt
```

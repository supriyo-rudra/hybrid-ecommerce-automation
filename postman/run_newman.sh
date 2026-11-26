#!/usr/bin/env bash
set -euo pipefail

mkdir -p reports/newman

# Note: running once with full CRUD + negative folders (override with -d for data-driven catalog search)
npx --yes newman run postman/collections/automation_exercise_api.postman_collection.json \
  -e postman/environments/prod.postman_environment.json \
  --reporters cli,htmlextra,junit \
  --reporter-htmlextra-export reports/newman/newman_report.html \
  --reporter-junit-export reports/newman/newman_results.xml

# Data-driven catalog search iteration run
npx --yes newman run postman/collections/automation_exercise_api.postman_collection.json \
  --folder "01 - Catalog & Search" \
  -e postman/environments/prod.postman_environment.json \
  -d postman/data/search_terms.csv \
  --reporters cli,junit \
  --reporter-junit-export reports/newman/newman_search_ddt.xml

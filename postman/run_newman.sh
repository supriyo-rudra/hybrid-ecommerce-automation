#!/usr/bin/env bash
set -euo pipefail

mkdir -p reports/newman

# Prefer globally installed newman + htmlextra (e.g. Docker / CI);
# otherwise pull both packages together via npx so the HTML report is never skipped.
if command -v newman >/dev/null 2>&1 \
  && node -e "require('newman-reporter-htmlextra')" >/dev/null 2>&1; then
  NEWMAN_CMD=(newman)
elif command -v newman >/dev/null 2>&1 \
  && npm list -g --depth=0 newman-reporter-htmlextra >/dev/null 2>&1; then
  NEWMAN_CMD=(newman)
else
  NEWMAN_CMD=(npx --yes -p newman -p newman-reporter-htmlextra newman)
fi

# Note: running once with full CRUD + negative folders (override with -d for data-driven catalog search)
"${NEWMAN_CMD[@]}" run postman/collections/automation_exercise_api.postman_collection.json \
  -e postman/environments/prod.postman_environment.json \
  --reporters cli,htmlextra,junit \
  --reporter-htmlextra-export reports/newman/newman_report.html \
  --reporter-junit-export reports/newman/newman_results.xml

if [[ ! -s reports/newman/newman_report.html ]]; then
  echo "ERROR: Expected reports/newman/newman_report.html to be generated." >&2
  exit 1
fi

# Data-driven catalog search iteration run
"${NEWMAN_CMD[@]}" run postman/collections/automation_exercise_api.postman_collection.json \
  --folder "01 - Catalog & Search" \
  -e postman/environments/prod.postman_environment.json \
  -d postman/data/search_terms.csv \
  --reporters cli,junit \
  --reporter-junit-export reports/newman/newman_search_ddt.xml

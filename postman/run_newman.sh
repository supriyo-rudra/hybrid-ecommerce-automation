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

# Retry once on genuine transient upstream/network errors (never masks real assertion failures).
run_with_retry() {
  local label="$1"
  shift
  local log_file
  log_file="$(mktemp)"
  local attempt=1
  local max_attempts=2

  while (( attempt <= max_attempts )); do
    set +e
    "$@" 2>&1 | tee "$log_file"
    local status=${PIPESTATUS[0]}
    set -e

    if (( status == 0 )); then
      rm -f "$log_file"
      return 0
    fi

    if (( attempt < max_attempts )) && grep -Eiq '(\[(502|503|504)[[:space:]]|Bad Gateway|Service Unavailable|Gateway Timeout|ETIMEDOUT|ECONNRESET|EAI_AGAIN)' "$log_file"; then
      echo "::warning title=Transient upstream error (${label})::Detected transient HTTP 5xx/network error on attempt ${attempt}/${max_attempts}; retrying in 5s..."
      sleep 5
      attempt=$((attempt + 1))
      continue
    fi

    rm -f "$log_file"
    return "$status"
  done
}

# Note: running once with full CRUD + negative folders (override with -d for data-driven catalog search)
run_with_retry "full-collection" \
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
run_with_retry "search-ddt" \
  "${NEWMAN_CMD[@]}" run postman/collections/automation_exercise_api.postman_collection.json \
  --folder "01 - Catalog & Search" \
  -e postman/environments/prod.postman_environment.json \
  -d postman/data/search_terms.csv \
  --reporters cli,junit \
  --reporter-junit-export reports/newman/newman_search_ddt.xml

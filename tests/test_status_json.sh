#!/usr/bin/env bash
# tests/test_status_json.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

tmp_history="$(mktemp -d)"
trap 'rm -rf "$tmp_history"' EXIT
export AUDIT_HISTORY_DIR="$tmp_history/history"

mkdir -p "$AUDIT_HISTORY_DIR"
cat >"$AUDIT_HISTORY_DIR/runs.jsonl" <<'JSONL'
{"run_id":"RUN_STATUS_1"}
{"run_id":"RUN_STATUS_2"}
JSONL
cat >"$AUDIT_HISTORY_DIR/latest.json" <<'JSON'
{"run_id":"RUN_STATUS_2"}
JSON

status_json="$(bash bin/status_json.sh)"

printf '%s\n' "$status_json" | jq -e '.kind == "audit-suite.status"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.schema_version == "1.1.0"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.cwd | type == "string"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.checks.modules_dir_exists == true' >/dev/null
printf '%s\n' "$status_json" | jq -e '.checks.history_index_exists == true' >/dev/null
printf '%s\n' "$status_json" | jq -e '.checks.latest_exists == true' >/dev/null
printf '%s\n' "$status_json" | jq -e '.counts.modules > 0' >/dev/null
printf '%s\n' "$status_json" | jq -e '.counts.history_runs == 2' >/dev/null
printf '%s\n' "$status_json" | jq -e '.paths.history | endswith("history")' >/dev/null
printf '%s\n' "$status_json" | jq -e '.dependencies.required | type == "array"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.dependencies.optional | type == "array"' >/dev/null
printf '%s\n' "$status_json" | jq -e 'all(.dependencies.required[]; (.name | type == "string") and (.available | type == "boolean"))' >/dev/null
printf '%s\n' "$status_json" | jq -e 'all(.dependencies.optional[]; (.name | type == "string") and (.available | type == "boolean"))' >/dev/null
printf '%s\n' "$status_json" | jq -e '.capabilities.platform.supported | type == "boolean"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.capabilities.environment_detection.iproute2_available | type == "boolean"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.capabilities.api.python3_available | type == "boolean"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.capabilities.api.minimum_version_met | type == "boolean"' >/dev/null
printf '%s\n' "$status_json" | jq -e '.capabilities.privileges.raw_socket_available | type == "boolean"' >/dev/null

bash bin/status_json.sh --without-history | jq -e '
  .counts.history_runs == null and .available and
  .ready == (.capabilities.platform.supported and .checks.modules_dir_exists and
             .counts.modules > 0 and all(.dependencies.required[]; .available))' >/dev/null

for missing in "jq timeout tar gzip" "tar" ""; do
  AUDIT_PREFLIGHT_FORCE_MISSING_COMMANDS="$missing" \
    AUDIT_PREFLIGHT_FORCE_AVAILABLE_COMMANDS="jq timeout tar gzip" bash bin/status_json.sh |
    jq -e --arg missing "$missing" '
      .available and
      ([.dependencies.required[] | select(.available == false) | .name] == ($missing | split(" ")))
      and .ready == (($missing == "") and .capabilities.platform.supported)' >/dev/null
done

if bash bin/status_json.sh --unknown >"$tmp_history/test.out" 2>"$tmp_history/test.err"; then
  echo 'unknown option accepted' >&2
  exit 1
fi

grep -q 'Option inconnue' "$tmp_history/test.err"

printf '[OK] status JSON tests passed\n'

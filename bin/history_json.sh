#!/usr/bin/env bash
# bin/history_json.sh
# @version 0.2.34
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

# shellcheck source=../core/lib_history.sh
source "core/lib_history.sh"
# shellcheck source=../core/lib_args.sh
source "core/lib_args.sh"

usage_history_json() {
  cat <<'EOF'
Usage: bash bin/history_json.sh [command]

Commands:
  list          Export the complete history index in insertion order.
  page [--limit N] [--cursor TOKEN]
                At most 50 summaries, newest first (Python 3.10+).
  latest        Export latest run as JSON.
  paths         Export history file paths as JSON.
  run RUN_ID    Export one run from the history index.
  help          Show this help.

Default: list
EOF
}

require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "jq requis pour produire l'historique JSON." >&2
    return 1
  fi
}

history_json_paths() {
  jq -n \
    --arg kind "audit-suite.history.paths" \
    --arg schema_version "1.0.0" \
    --arg dir "$(history_dir)" \
    --arg index "$(history_index_path)" \
    --arg latest "$(history_latest_path)" \
    '{kind: $kind, schema_version: $schema_version, paths: {history: $dir, index: $index, latest: $latest}}'
}

history_json_list() {
  local index_path
  index_path="$(history_index_path)"

  history_read_index_json | jq \
    --arg kind "audit-suite.history" \
    --arg schema_version "1.0.0" \
    --arg index_path "$index_path" \
    '{
      kind: $kind,
      schema_version: $schema_version,
      degraded: (.invalid_line_count > 0),
      error_count: .invalid_line_count,
      degradation: {
        invalid_line_count: .invalid_line_count,
        ignored_line_count: .ignored_line_count
      },
      count: (.runs | length),
      paths: {index: $index_path},
      runs: .runs
    }'
}

history_json_latest() {
  local latest_path
  latest_path="$(history_latest_path)"

  if [[ ! -s "$latest_path" ]]; then
    jq -n \
      --arg kind "audit-suite.history.latest" \
      --arg schema_version "1.0.0" \
      --arg latest_path "$latest_path" \
      '{kind: $kind, schema_version: $schema_version, degraded: false, error_count: 0, paths: {latest: $latest_path}, latest: null}'
    return 0
  fi

  if ! jq -se \
    --arg latest_path "$latest_path" \
    'select(length == 1 and (.[0] | type) == "object")
    | {kind: "audit-suite.history.latest", schema_version: "1.0.0", degraded: false,
       error_count: 0, paths: {latest: $latest_path}, latest: .[0]}' "$latest_path" 2>/dev/null; then
    jq -n \
      --arg kind "audit-suite.history.latest" \
      --arg schema_version "1.0.0" \
      --arg latest_path "$latest_path" \
      '{
        kind: $kind,
        schema_version: $schema_version,
        degraded: true,
        error_count: 1,
        degradation: {code: "invalid_latest_json"},
        paths: {latest: $latest_path},
        latest: null
      }'
  fi
}

history_json_run() {
  local run_id="$1"
  local index_path
  index_path="$(history_index_path)"

  if [[ -z "$run_id" ]]; then
    jq -n --arg kind "audit-suite.history.run" --arg schema_version "1.0.0" \
      '{kind: $kind, schema_version: $schema_version, error: "missing_run_id"}'
    return 0
  fi

  if ! validate_run_id "$run_id" 2>/dev/null; then
    jq -n --arg kind "audit-suite.history.run" --arg schema_version "1.0.0" --arg run_id "$run_id" \
      '{kind: $kind, schema_version: $schema_version, run_id: $run_id, error: "invalid_run_id"}'
    return 0
  fi

  # Keep only the last matching record and the corruption counters in memory.
  local input="$index_path"
  [[ -f "$input" ]] || input=/dev/null
  jq -Rn \
    --arg kind "audit-suite.history.run" \
    --arg schema_version "1.0.0" \
    --arg run_id "$run_id" \
    --arg index_path "$index_path" \
    'reduce inputs as $line ({run: null, invalid_line_count: 0};
        (try ($line | fromjson) catch null) as $entry
        | if $line == "" then .
          elif ($entry | type) != "object" then .invalid_line_count += 1
          elif $entry.run_id == $run_id then .run = $entry
          else . end)
    | .run as $run
    | {
        kind: $kind,
        schema_version: $schema_version,
        run_id: $run_id,
        found: ($run != null),
        degraded: (.invalid_line_count > 0),
        error_count: .invalid_line_count,
        degradation: {invalid_line_count: .invalid_line_count},
        paths: {index: $index_path},
        run: $run
      }' "$input"
}

cmd="${1:-list}"

case "$cmd" in
  list)
    require_jq
    history_json_list
    ;;
  page)
    shift
    exec "${AUDIT_SUITE_PYTHON:-python3}" api/history_store.py "$@"
    ;;
  latest)
    require_jq
    history_json_latest
    ;;
  paths|path)
    require_jq
    history_json_paths
    ;;
  run|detail)
    require_jq
    shift || true
    history_json_run "${1:-}"
    ;;
  help|-h|--help)
    usage_history_json
    ;;
  *)
    echo "Commande inconnue: $cmd" >&2
    usage_history_json >&2
    exit 2
    ;;
esac

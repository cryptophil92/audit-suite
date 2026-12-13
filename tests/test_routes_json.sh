#!/usr/bin/env bash
# tests/test_routes_json.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

tmp_routes="$(mktemp -d)"
trap 'rm -rf -- "$tmp_routes"' EXIT
routes_json="$(bash bin/routes_json.sh)"

printf '%s\n' "$routes_json" | jq -e '.kind == "audit-suite.routes"' >/dev/null
printf '%s\n' "$routes_json" | jq -e '.schema_version == "2.0.0"' >/dev/null
printf '%s\n' "$routes_json" | jq -e --slurpfile spec api/openapi.json '
  (.routes | map(.path) | sort) == ($spec[0].paths | keys)
  and all(.routes[]; .method == "GET" and (.path | startswith("/api/")))' >/dev/null
printf '%s\n' "$routes_json" | jq -e '.routes[] | select(.path == "/api/routes")' >/dev/null
printf '%s\n' "$routes_json" | jq -e '.routes[] | select(.path == "/api/plan" and (.requires_query[] == "targets"))' >/dev/null
printf '%s\n' "$routes_json" | jq -e '.routes[] | select(.path == "/api/run" and (.requires_query == ["run_id"]))' >/dev/null
printf '%s\n' "$routes_json" | jq -e '.routes[] | select(.path == "/api/report" and (.requires_query == ["run_id", "kind"]))' >/dev/null

if bash bin/routes_json.sh --unknown >"$tmp_routes/test.out" 2>"$tmp_routes/test.err"; then
  echo 'unknown option accepted' >&2
  exit 1
fi

grep -q 'Option inconnue' "$tmp_routes/test.err"

printf '[OK] routes JSON tests passed\n'

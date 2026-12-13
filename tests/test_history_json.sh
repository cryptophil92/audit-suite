#!/usr/bin/env bash
# tests/test_history_json.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

tmp_history="$(mktemp -d)"
trap 'rm -rf "$tmp_history"' EXIT
export AUDIT_HISTORY_DIR="$tmp_history/history"

empty_list="$(bash bin/history_json.sh list)"
printf '%s\n' "$empty_list" | jq -e '.kind == "audit-suite.history"' >/dev/null
printf '%s\n' "$empty_list" | jq -e '.schema_version == "1.0.0"' >/dev/null
printf '%s\n' "$empty_list" | jq -e '.count == 0' >/dev/null
printf '%s\n' "$empty_list" | jq -e '.runs == []' >/dev/null
printf '%s\n' "$empty_list" | jq -e '.degraded == false and .error_count == 0' >/dev/null

empty_latest="$(bash bin/history_json.sh latest)"
printf '%s\n' "$empty_latest" | jq -e '.kind == "audit-suite.history.latest"' >/dev/null
printf '%s\n' "$empty_latest" | jq -e '.latest == null' >/dev/null
printf '%s\n' "$empty_latest" | jq -e '.degraded == false and .error_count == 0' >/dev/null

mkdir -p "$AUDIT_HISTORY_DIR"
cat >"$AUDIT_HISTORY_DIR/runs.jsonl" <<'JSONL'
{"run_id":"RUN_1","created_at":"2026-07-01T10:00:00Z","profile":"fast","targets":["192.168.1.0/24"],"status":"success"}
{"run_id":"RUN_2","created_at":"2026-07-01T11:00:00Z","profile":"full","targets":["192.168.1.0/24"],"status":"failed"}
JSONL

cat >"$AUDIT_HISTORY_DIR/latest.json" <<'JSON'
{"run_id":"RUN_2","created_at":"2026-07-01T11:00:00Z","profile":"full","summary":{"status":"failed"}}
JSON

list_json="$(bash bin/history_json.sh list)"
printf '%s\n' "$list_json" | jq -e '.count == 2' >/dev/null
printf '%s\n' "$list_json" | jq -e '.runs[0].run_id == "RUN_1"' >/dev/null
printf '%s\n' "$list_json" | jq -e '.runs[1].run_id == "RUN_2"' >/dev/null
printf '%s\n' "$list_json" | jq -e '.degraded == false and .error_count == 0' >/dev/null

latest_json="$(bash bin/history_json.sh latest)"
printf '%s\n' "$latest_json" | jq -e '.latest.run_id == "RUN_2"' >/dev/null
printf '%s\n' "$latest_json" | jq -e '.latest.summary.status == "failed"' >/dev/null

cat >>"$AUDIT_HISTORY_DIR/runs.jsonl" <<'JSONL'
not-json
{"run_id":"RUN_TRUNCATED"

JSONL

degraded_list="$(bash bin/history_json.sh list)"
printf '%s\n' "$degraded_list" | jq -e '.degraded == true' >/dev/null
printf '%s\n' "$degraded_list" | jq -e '.error_count == 2' >/dev/null
printf '%s\n' "$degraded_list" | jq -e '.degradation.invalid_line_count == 2' >/dev/null
printf '%s\n' "$degraded_list" | jq -e '.degradation.ignored_line_count == 1' >/dev/null
printf '%s\n' "$degraded_list" | jq -e '.count == 2' >/dev/null
printf '%s\n' "$degraded_list" | jq -e '[.runs[].run_id] == ["RUN_1", "RUN_2"]' >/dev/null

degraded_run="$(bash bin/history_json.sh run RUN_2)"
printf '%s\n' "$degraded_run" | jq -e '.found == true and .run.run_id == "RUN_2"' >/dev/null
printf '%s\n' "$degraded_run" | jq -e '.degraded == true and .error_count == 2' >/dev/null
bash bin/history.sh list | grep -q 'RUN_2'

printf '{"run_id":"RUN_TRUNCATED"' >"$AUDIT_HISTORY_DIR/latest.json"
degraded_latest="$(bash bin/history_json.sh latest)"
printf '%s\n' "$degraded_latest" | jq -e '.degraded == true and .error_count == 1' >/dev/null
printf '%s\n' "$degraded_latest" | jq -e '.degradation.code == "invalid_latest_json"' >/dev/null
printf '%s\n' "$degraded_latest" | jq -e '.latest == null' >/dev/null

paths_json="$(bash bin/history_json.sh paths)"
printf '%s\n' "$paths_json" | jq -e '.kind == "audit-suite.history.paths"' >/dev/null
printf '%s\n' "$paths_json" | jq -e '.paths.index | endswith("runs.jsonl")' >/dev/null
printf '%s\n' "$paths_json" | jq -e '.paths.latest | endswith("latest.json")' >/dev/null

cat >>"$AUDIT_HISTORY_DIR/runs.jsonl" <<'JSONL'
{"run_id":"_DEMO","finding_count":42}
JSONL
page="$(bash bin/history_json.sh page --limit 1)"
jq -e '.count == 1 and .runs[0].run_id == "RUN_2" and .has_more
       and .degradation.invalid_run_id_count == 1 and .error_count == 3' <<< "$page" >/dev/null
bash bin/history_json.sh page --cursor "$(jq -r '.next_cursor' <<< "$page")" |
  jq -e '.count == 1 and .runs[0].run_id == "RUN_1" and .next_cursor == null' >/dev/null
bash bin/history_json.sh list | jq -e '.runs[-1].run_id == "_DEMO"' >/dev/null
bash bin/history_json.sh run _DEMO | jq -e '.error == "invalid_run_id"' >/dev/null
# A large legitimate cache must never be passed through a shell argument.
jq -n '{run_id:"RUN_2", data:("a" * 150000)}' > "$AUDIT_HISTORY_DIR/latest.json"
bash bin/history_json.sh latest | jq -e '(.latest.data | length) == 150000' >/dev/null

if bash bin/history_json.sh unknown >"$tmp_history/test.out" 2>"$tmp_history/test.err"; then
  echo 'unknown command accepted' >&2
  exit 1
fi

grep -q 'Commande inconnue' "$tmp_history/test.err"

printf '[OK] history JSON tests passed\n'

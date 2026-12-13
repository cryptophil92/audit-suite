#!/usr/bin/env bash
# tests/test_api_snapshot_json.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

tmp_history="$(mktemp -d)"
trap 'rm -rf "$tmp_history"' EXIT
export AUDIT_HISTORY_DIR="$tmp_history/history"
mkdir -p "$AUDIT_HISTORY_DIR"

cat >"$AUDIT_HISTORY_DIR/runs.jsonl" <<'JSONL'
{"run_id":"RUN_API_1","created_at":"2026-07-01T10:00:00Z"}
JSONL
cat >"$AUDIT_HISTORY_DIR/latest.json" <<'JSON'
{"run_id":"RUN_API_1","created_at":"2026-07-01T10:00:00Z"}
JSON

snapshot_json="$(bash bin/api_snapshot_json.sh)"

printf '%s\n' "$snapshot_json" | jq -e '.kind == "audit-suite.api_snapshot"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.schema_version == "2.0.0"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.generated_at | type == "string"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.status.kind == "audit-suite.status"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.modules.kind == "audit-suite.modules"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.history.kind == "audit-suite.history"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.latest.kind == "audit-suite.history.latest"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.history.count == 1' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.latest.latest.run_id == "RUN_API_1"' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.modules.count > 0' >/dev/null
printf '%s\n' "$snapshot_json" | jq -e '.error_count == 0 and
  .status.available and .modules.available and .history.available and .latest.available and
  .state == (if .status.ready then "ready" else "blocked" end) and
  .latest.latest == .history.runs[0] and .status.counts.history_runs == 1' >/dev/null

cat >>"$AUDIT_HISTORY_DIR/runs.jsonl" <<'JSONL'
not-json
JSONL
printf '{"run_id":"RUN_API_TRUNCATED"' >"$AUDIT_HISTORY_DIR/latest.json"

degraded_snapshot="$(bash bin/api_snapshot_json.sh)"
printf '%s\n' "$degraded_snapshot" | jq -e '.kind == "audit-suite.api_snapshot"' >/dev/null
printf '%s\n' "$degraded_snapshot" | jq -e '.degraded == true and .error_count == 1' >/dev/null
printf '%s\n' "$degraded_snapshot" | jq -e '.history.count == 1 and .history.runs[0].run_id == "RUN_API_1"' >/dev/null
printf '%s\n' "$degraded_snapshot" | jq -e '.history.degradation.invalid_line_count == 1' >/dev/null
printf '%s\n' "$degraded_snapshot" | jq -e '.latest.latest.run_id == "RUN_API_1" and .latest.available' >/dev/null

# The first response stays small even with a large index and latest cache.
awk 'BEGIN {
  for (i = 1; i <= 10000; i++)
    printf "{\"run_id\":\"RUN_%d\",\"finding_count\":3,\"targets\":[\"%01024d\"]}\n", i, i
}' > "$AUDIT_HISTORY_DIR/runs.jsonl"
jq -n '{run_id:"RUN_10000", data:("x" * 1500000)}' > "$AUDIT_HISTORY_DIR/latest.json"
bash bin/api_snapshot_json.sh > "$tmp_history/large.json"
bytes="$(wc -c < "$tmp_history/large.json")"
(( bytes < 250 * 1024 ))
jq -e '
  .history.count == 50 and .history.has_more and .status.counts.history_runs == null
  and .history.runs[49].run_id == "RUN_9951"
  and .latest.latest == {run_id:"RUN_10000",finding_count:3}' "$tmp_history/large.json" >/dev/null
printf '[OK] 10000 history records, 50 summaries, snapshot size %d bytes\n' "$bytes"

# An unreadable index must not hide valid status and module data.
mv "$AUDIT_HISTORY_DIR/runs.jsonl" "$AUDIT_HISTORY_DIR/old-index"
mkdir "$AUDIT_HISTORY_DIR/runs.jsonl"
bash bin/api_snapshot_json.sh | jq -e '
  .degraded and .error_count == 1 and .status.available and .modules.available
  and .history.available == false and .latest.available == false
  and .latest.latest == null and .status.counts.history_runs == null' >/dev/null

# Isolate each failing source in a miniature repository without touching real files.
fixture="$tmp_history/fixture/bin"
mkdir -p "$fixture"
cp bin/api_snapshot_json.sh "$fixture/"
cat >"$fixture/status_json.sh" <<'EOF'
[[ "$1" == "--for-snapshot" ]] || exit 1
echo '{"kind":"audit-suite.status","ready":true,"counts":{"history_runs":null}}'
EOF
echo "echo '{\"kind\":\"audit-suite.history\",\"runs\":[],\"count\":0,\"available\":true}'" > "$fixture/history_json.sh"
for broken in "exit 1" "echo broken" "echo '{\"kind\":\"audit-suite.modules\",\"available\":false,\"modules\":[]}'"; do
  printf '%s\n' "$broken" > "$fixture/modules_json.sh"
  bash "$fixture/api_snapshot_json.sh" | jq -e '
    .state == "blocked" and .status.available and .history.available
    and .modules.available == false and .error_count == 1' >/dev/null
done
echo "echo '{\"kind\":\"audit-suite.modules\",\"modules\":[],\"selectable_count\":0}'" > "$fixture/modules_json.sh"
bash "$fixture/api_snapshot_json.sh" | jq -e '
  .state == "blocked" and .status.available and .history.available and .modules.available' >/dev/null
echo 'exit 1' > "$fixture/status_json.sh"
bash "$fixture/api_snapshot_json.sh" | jq -e '
  .state == "blocked" and .status.available == false and .history.available
  and .modules.available and .error_count == 1' >/dev/null

if bash bin/api_snapshot_json.sh --unknown >"$tmp_history/test.out" 2>"$tmp_history/test.err"; then
  echo 'unknown option accepted' >&2
  exit 1
fi

grep -q 'Option inconnue' "$tmp_history/test.err"

printf '[OK] API snapshot JSON tests passed\n'

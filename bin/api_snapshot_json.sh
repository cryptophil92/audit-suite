#!/usr/bin/env bash
# bin/api_snapshot_json.sh
# @version 0.2.17
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

usage_api_snapshot_json() {
  cat <<'EOF'
Usage: bash bin/api_snapshot_json.sh

Options:
  -h, --help
EOF
}

require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "jq requis pour produire le snapshot JSON." >&2
    return 1
  fi
}

collect_component() {
  local file="$1"
  shift
  local -a runner=()
  if command -v timeout >/dev/null 2>&1; then
    # Stay in the API process group, so its outer timeout can still stop all children.
    runner=(timeout --foreground --kill-after=1s 11s)
  fi
  if ! "${runner[@]}" bash "$@" > "$file"; then
    : > "$file"
  fi
}

emit_api_snapshot_json() (
  local tmp_dir pid
  local -a command_pids=()

  tmp_dir="$(mktemp -d)"
  trap 'rm -rf -- "$tmp_dir"' EXIT
  collect_component "$tmp_dir/status.json" bin/status_json.sh --for-snapshot &
  command_pids+=("$!")
  collect_component "$tmp_dir/modules.json" bin/modules_json.sh &
  command_pids+=("$!")
  collect_component "$tmp_dir/history.json" bin/history_json.sh page &
  command_pids+=("$!")
  for pid in "${command_pids[@]}"; do
    wait "$pid" || true
  done

  jq -n \
    --arg generated_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    --rawfile status "$tmp_dir/status.json" \
    --rawfile modules "$tmp_dir/modules.json" \
    --rawfile history "$tmp_dir/history.json" \
    'def component($kind; valid; $fallback):
      (try fromjson catch null) as $data
      | if (try ($data | .kind == $kind and
                  ((has("available") | not) or .available == true) and valid) catch false)
        then $data + {available: true}
        else $fallback + {kind: $kind, available: false, degraded: true,
                          error: "component_unavailable", error_count: 1}
        end;
    ($status | component("audit-suite.status"; (.ready | type) == "boolean"; {ready: false})) as $s
    | ($modules | component("audit-suite.modules"; (.modules | type) == "array";
                            {modules: [], count: 0, selectable_count: 0})) as $m
    | ($history | component("audit-suite.history";
                            (.runs | type) == "array" and .count == (.runs | length);
                            {runs: [], count: 0, has_more: false, next_cursor: null})) as $h
    | (if $s.ready != true or ($m.available | not) or ($m.selectable_count // 0) == 0 then "blocked"
       elif ($h.available | not) or $h.degraded or $s.degraded or $m.degraded then "degraded"
       else "ready" end) as $state
    | {
      kind: "audit-suite.api_snapshot",
      schema_version: "2.0.0",
      generated_at: $generated_at,
      state: $state,
      degraded: ($state != "ready"),
      error_count: ([$s, $m, $h] | map(.error_count // 0) | add),
      status: ($s | if .available then
                      .ready = (.ready and $m.available and ($m.selectable_count // 0) > 0)
                      | .counts.modules = (if $m.available then $m.count else null end)
                      | .counts.history_runs = (if $h.available and ($h.has_more | not) then $h.count else null end)
                    else . end),
      modules: $m,
      history: $h,
      latest: {kind: "audit-suite.history.latest", schema_version: "2.0.0",
               available: $h.available, latest: $h.runs[0]}
    }'
)

case "${1:-}" in
  -h|--help)
    usage_api_snapshot_json
    exit 0
    ;;
  "")
    ;;
  *)
    echo "Option inconnue: $1" >&2
    usage_api_snapshot_json >&2
    exit 2
    ;;
esac

require_jq
emit_api_snapshot_json

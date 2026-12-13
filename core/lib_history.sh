#!/usr/bin/env bash
# core/lib_history.sh
# @version 0.2.3
set -Eeuo pipefail

history_dir() {
  printf '%s\n' "${AUDIT_HISTORY_DIR:-history}"
}

history_index_path() {
  printf '%s\n' "$(history_dir)/runs.jsonl"
}

history_latest_path() {
  printf '%s\n' "$(history_dir)/latest.json"
}

history_lock_path() {
  printf '%s\n' "$(history_dir)/.write.lock"
}

history_init() {
  local dir
  dir="$(history_dir)"
  mkdir -p "$dir"
  touch "$(history_index_path)"
}

history_acquire_lock() {
  local lock_path="$1"
  local attempts="${AUDIT_HISTORY_LOCK_ATTEMPTS:-200}"
  local attempt=0 identity marker

  # Never evaluate untrusted arithmetic or reclaim an existing directory.
  # Age, PID absence and missing metadata cannot prove exclusive ownership.
  [[ "$attempts" =~ ^[1-9][0-9]{0,3}$ ]] && (( attempts <= 1200 )) || return 1
  [[ -n "$lock_path" && ! -L "$lock_path" ]] || return 1
  while ! (umask 077; mkdir -- "$lock_path") 2>/dev/null; do
    attempt=$((attempt + 1))
    if (( attempt >= attempts )); then
      return 1
    fi
    sleep 0.05
  done
  # A crash before publication leaves an orphan. Fail closed: no other writer
  # may delete it automatically, even if its metadata is absent or malformed.
  identity="$(stat -c '%d:%i' -- "$lock_path")" || return 1
  marker="owner.${BASHPID}.${RANDOM}.${RANDOM}"
  (umask 077; mkdir -- "$lock_path/$marker") || return 1
  HISTORY_LOCK_PATH="$lock_path"
  HISTORY_LOCK_IDENTITY="$identity"
  HISTORY_LOCK_MARKER="$marker"
  HISTORY_LOCK_PID="$BASHPID"
}

history_release_fallback_lock() {
  local lock_path="$1" identity
  # Subshells inherit variables, but must not release the parent's lock.
  [[ "${HISTORY_LOCK_PID:-}" == "$BASHPID" ]] || return 1
  [[ "${HISTORY_LOCK_PATH:-}" == "$lock_path" ]] || return 1
  [[ -d "$lock_path" && ! -L "$lock_path" ]] || return 1
  identity="$(stat -c '%d:%i' -- "$lock_path")" || return 1
  [[ "$identity" == "${HISTORY_LOCK_IDENTITY:-}" ]] || return 1
  [[ "${HISTORY_LOCK_MARKER:-}" == "owner.$BASHPID."* ]] || return 1
  # No reads, rm -f or recursive removal of attacker-controlled lock contents.
  rmdir -- "$lock_path/$HISTORY_LOCK_MARKER" || return 1
  rmdir -- "$lock_path" || return 1
  unset HISTORY_LOCK_PATH HISTORY_LOCK_IDENTITY HISTORY_LOCK_MARKER HISTORY_LOCK_PID
}

history_read_index_json() {
  local index_path
  index_path="$(history_index_path)"

  if [[ ! -f "$index_path" ]]; then
    jq -n '{runs: [], invalid_line_count: 0, ignored_line_count: 0}'
    return 0
  fi

  jq -Rn '
    reduce inputs as $line (
      {runs: [], invalid_line_count: 0, ignored_line_count: 0};
      if ($line | length) == 0 then
        .ignored_line_count += 1
      else
        (try ($line | fromjson) catch null) as $entry
        | if ($entry | type) == "object" then
            .runs += [$entry]
          else
            .invalid_line_count += 1
          end
      end
    )
  ' "$index_path"
}

history_record_run() {
  (
  local manifest_path="$1"
  local dir index_path latest_path lock_path record_tmp latest_tmp
  local lock_acquired=0

  record_tmp=""
  latest_tmp=""

  # Called indirectly by the EXIT trap below.
  # shellcheck disable=SC2317,SC2329
  cleanup_history_record() {
    [[ -n "$record_tmp" ]] && rm -f "$record_tmp"
    [[ -n "$latest_tmp" ]] && rm -f "$latest_tmp"
    if (( lock_acquired == 1 )); then
      history_release_fallback_lock "$lock_path" 2>/dev/null || true
    fi
  }
  trap cleanup_history_record EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  if ! command -v jq >/dev/null 2>&1; then
    emit ERROR "history" "jq is required to record run history"
    return 1
  fi

  if [[ ! -f "$manifest_path" ]]; then
    emit ERROR "history" "manifest not found: $manifest_path"
    return 1
  fi

  # Bash suppresses errexit inside a function used as an if/|| condition.
  # Propagate I/O failures explicitly and let this subshell's EXIT trap clean up.
  dir="$(history_dir)" || exit "$?"
  mkdir -p -- "$dir" || exit "$?"
  index_path="$(history_index_path)" || exit "$?"
  latest_path="$(history_latest_path)" || exit "$?"
  lock_path="$(history_lock_path)" || exit "$?"
  record_tmp="$(mktemp -- "$dir/.record.XXXXXX")" || exit "$?"
  latest_tmp="$(mktemp -- "$dir/.latest.XXXXXX")" || exit "$?"

  if ! jq -ce --arg manifest_path "$manifest_path" '{
    schema_version: (.schema_version // "0.1.0"),
    findings_schema_version: (.findings_schema_version // null),
    version: (.version // "unknown"),
    commit: (.commit // "unknown"),
    run_id,
    created_at,
    profile,
    targets,
    options,
    selected_modules,
    module_count: (.summary.module_count // (.modules | length)),
    success_count: (.summary.success_count // ([.modules[]? | select(.status == "success")] | length)),
    partial_count: (.summary.partial_count // ([.modules[]? | select(.status == "partial")] | length)),
    failed_count: (.summary.failed_count // ([.modules[]? | select(.status == "failed")] | length)),
    skipped_count: (.summary.skipped_count // ([.modules[]? | select(.status == "skipped")] | length)),
    finding_count: (.summary.findings.total_count // ((.findings // []) | length)),
    scored_finding_count: (
      .summary.findings.scored_count
      // ([.findings[]? | select(.scoring.status == "scored")] | length)
    ),
    unscored_finding_count: (
      .summary.findings.unscored_count
      // ([.findings[]? | select(.scoring.status == "unscored")] | length)
    ),
    findings_by_severity: (
      .summary.findings.by_severity
      // {
        informational: ([.findings[]? | select(.severity == "informational")] | length),
        low: ([.findings[]? | select(.severity == "low")] | length),
        medium: ([.findings[]? | select(.severity == "medium")] | length),
        high: ([.findings[]? | select(.severity == "high")] | length),
        critical: ([.findings[]? | select(.severity == "critical")] | length),
        unknown: ([.findings[]? | select(.severity == "unknown")] | length)
      }
    ),
    total_duration_seconds: (.summary.total_duration_seconds // ([.modules[]?.duration_seconds] | add // 0)),
    status: (.summary.status // "unknown"),
    output_path: (.paths.output // ("output/" + .run_id)),
    manifest_path: $manifest_path
  }' "$manifest_path" > "$record_tmp"; then
    emit ERROR "history" "manifest is not valid JSON: $manifest_path"
    return 1
  fi

  if ! jq -e --arg manifest_path "$manifest_path" '{
    schema_version: (.schema_version // "0.1.0"),
    findings_schema_version: (.findings_schema_version // null),
    version: (.version // "unknown"),
    commit: (.commit // "unknown"),
    run_id,
    created_at,
    profile,
    targets,
    options,
    selected_modules,
    summary,
    modules,
    findings: (.findings // []),
    output_path: (.paths.output // ("output/" + .run_id)),
    manifest_path: $manifest_path
  }' "$manifest_path" > "$latest_tmp"; then
    emit ERROR "history" "cannot prepare latest run: $manifest_path"
    return 1
  fi

  if ! history_acquire_lock "$lock_path"; then
    emit ERROR "history" "history lock unavailable; inspect orphaned locks only after stopping all writers"
    return 1
  fi
  lock_acquired=1

  cat -- "$record_tmp" >> "$index_path" || exit "$?"
  mv -f -- "$latest_tmp" "$latest_path" || exit "$?"
  latest_tmp=""

  history_release_fallback_lock "$lock_path" || exit "$?"
  lock_acquired=0
  emit INFO "history" "Run history updated: $index_path"
  )
}

history_list_runs() {
  history_read_index_json \
    | jq -r '.runs[] | [
        .created_at,
        .run_id,
        .profile,
        (.targets | join(",")),
        (.status // "unknown"),
        (.success_count | tostring),
        ((.partial_count // 0) | tostring),
        (.failed_count | tostring),
        (.skipped_count | tostring)
      ] | @tsv'
}

#!/usr/bin/env bash
# core/lib_compare.sh
# @version 0.2.3
set -Eeuo pipefail

COMPARE_SCHEMA_VERSION="1.2.0"

_compare_require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "jq is required to compare manifests" >&2
    return 1
  fi
}

_compare_validate_manifest() {
  local manifest_path="$1"

  if [[ ! -f "$manifest_path" ]]; then
    echo "Manifest introuvable: $manifest_path" >&2
    return 1
  fi

  # JSON is validated in the same jq snapshot used for comparison.
  return 0
}

compare_runs_json() {
  local before_manifest="$1"
  local after_manifest="$2"
  local created_at

  _compare_require_jq || return 1
  _compare_validate_manifest "$before_manifest" || return 1
  _compare_validate_manifest "$after_manifest" || return 1

  created_at="$(date -Is)"

  jq -L "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" -n \
    --arg schema_version "$COMPARE_SCHEMA_VERSION" \
    --arg created_at "$created_at" \
    --arg before_manifest "$before_manifest" \
    --arg after_manifest "$after_manifest" \
    --slurpfile before "$before_manifest" \
    --slurpfile after "$after_manifest" \
    '
    include "compare_findings";

    def normalize_module($m): {
      id: $m.id,
      name: ($m.name // ""),
      path: ($m.path // ""),
      status: ($m.status // "unknown"),
      rc: ($m.rc // null),
      duration_seconds: ($m.duration_seconds // 0),
      reason: ($m.reason // ""),
      output_path: ($m.output_path // "")
    };

    def modules_by_id($mods):
      reduce (($mods // [])[] | select(.id != null)) as $m ({}; .[$m.id] = normalize_module($m));

    def manifest_summary($m): {
      run_id: $m.run_id,
      created_at: ($m.created_at // ""),
      profile: ($m.profile // ""),
      targets: ($m.targets // []),
      status: ($m.summary.status // "unknown"),
      module_count: ($m.summary.module_count // (($m.modules // []) | length)),
      success_count: ($m.summary.success_count // ([($m.modules // [])[] | select(.status == "success")] | length)),
      partial_count: ($m.summary.partial_count // ([($m.modules // [])[] | select(.status == "partial")] | length)),
      failed_count: ($m.summary.failed_count // ([($m.modules // [])[] | select(.status == "failed")] | length)),
      skipped_count: ($m.summary.skipped_count // ([($m.modules // [])[] | select(.status == "skipped")] | length)),
      finding_count: ($m.summary.findings.total_count // (($m.findings // []) | length)),
      scored_finding_count: (
        $m.summary.findings.scored_count
        // ([($m.findings // [])[] | select(.scoring.status == "scored")] | length)
      ),
      unscored_finding_count: (
        $m.summary.findings.unscored_count
        // ([($m.findings // [])[] | select(.scoring.status == "unscored")] | length)
      ),
      total_duration_seconds: ($m.summary.total_duration_seconds // ([($m.modules // [])[].duration_seconds] | add // 0))
    };

    def status_rank($status):
      if $status == "success" then 3
      elif $status == "partial" then 2
      elif $status == "failed" then 0
      else null
      end;

    def severity_rank($severity):
      if $severity == "informational" then 0
      elif $severity == "low" then 1
      elif $severity == "medium" then 2
      elif $severity == "high" then 3
      elif $severity == "critical" then 4
      else null
      end;

    def validation_rank($status):
      if $status == "resolved" or $status == "false_positive" then 0
      elif $status == "observed" or $status == "unknown" then 1
      elif $status == "potential" then 2
      elif $status == "confirmed" then 3
      else null
      end;

    if ($before | length) != 1 or ($after | length) != 1
      or ($before[0] | compare_manifest_valid | not)
      or ($after[0] | compare_manifest_valid | not)
    then error("Invalid comparison manifest: expected one object with unique typed identifiers")
    else . end |
    ($before[0]) as $b |
    ($after[0]) as $a |
    (modules_by_id($b.modules)) as $before_modules |
    (modules_by_id($a.modules)) as $after_modules |
    (findings_by_key($b.findings)) as $before_findings |
    (findings_by_key($a.findings)) as $after_findings |
    (($before_modules | keys_unsorted) + ($after_modules | keys_unsorted) | unique | sort) as $module_ids |
    [
      $module_ids[] as $id |
      ($before_modules[$id] // null) as $before_module |
      ($after_modules[$id] // null) as $after_module |
      {
        id: $id,
        name: (($after_module.name // $before_module.name) // ""),
        change: (
          if $before_module == null then "added"
          elif $after_module == null then "removed"
          elif $before_module.status != $after_module.status then "status_changed"
          elif $before_module.rc != $after_module.rc then "rc_changed"
          else "unchanged"
          end
        ),
        before: $before_module,
        after: $after_module
      }
    ] as $changes |
    (($before_findings | keys_unsorted) + ($after_findings | keys_unsorted) | unique | sort) as $finding_ids |
    [
      $finding_ids[] as $key |
      ($before_findings[$key] // null) as $before_record |
      ($after_findings[$key] // null) as $after_record |
      normalize_finding($before_record) as $before_finding |
      normalize_finding($after_record) as $after_finding |
      (if $before_record != null and ($after_record == null or $after_record.validation_status == "resolved")
       then finding_retest($b; $a; $before_record; $after_record) else null end) as $retest |
      {
        id: ($after_record.id // $before_record.id),
        comparison_key: $key,
        title: (($after_finding.title // $before_finding.title) // ""),
        change: (
          if $before_record == null then "new"
          elif $after_record == null then "not_retested"
          elif $after_record.validation_status == "resolved"
            and ($before_record.validation_status | IN("resolved", "false_positive") | not) then
              if $retest.complete then "resolved" else "not_retested" end
          elif $before_finding != $after_finding then "changed"
          else "unchanged"
          end
        ),
        coverage: $retest,
        before: $before_finding,
        after: $after_finding
      }
    ] as $finding_changes |
    {
      kind: "audit-suite.compare",
      schema_version: $schema_version,
      created_at: $created_at,
      before: (manifest_summary($b) + {manifest_path: $before_manifest}),
      after: (manifest_summary($a) + {manifest_path: $after_manifest}),
      summary: {
        total_modules_compared: ($changes | length),
        added_count: ([$changes[] | select(.change == "added")] | length),
        removed_count: ([$changes[] | select(.change == "removed")] | length),
        status_changed_count: ([$changes[] | select(.change == "status_changed")] | length),
        rc_changed_count: ([$changes[] | select(.change == "rc_changed")] | length),
        unchanged_count: ([$changes[] | select(.change == "unchanged")] | length),
        regression_count: ([
          $changes[] |
          (status_rank(.before.status)) as $before_rank |
          (status_rank(.after.status)) as $after_rank |
          select($before_rank != null and $after_rank != null and $after_rank < $before_rank)
        ] | length),
        improvement_count: ([
          $changes[] |
          (status_rank(.before.status)) as $before_rank |
          (status_rank(.after.status)) as $after_rank |
          select($before_rank != null and $after_rank != null and $after_rank > $before_rank)
        ] | length),
        total_findings_compared: ($finding_changes | length),
        new_finding_count: ([$finding_changes[] | select(.change == "new")] | length),
        resolved_finding_count: ([$finding_changes[] | select(.change == "resolved")] | length),
        not_retested_finding_count: ([$finding_changes[] | select(.change == "not_retested")] | length),
        changed_finding_count: ([$finding_changes[] | select(.change == "changed")] | length),
        unchanged_finding_count: ([$finding_changes[] | select(.change == "unchanged")] | length),
        finding_regression_count: ([
          $finding_changes[]
          | select(
              .change == "new"
              or (
                .change == "changed"
                and (
                  ((severity_rank(.after.severity) // -1) > (severity_rank(.before.severity) // -1))
                  or ((validation_rank(.after.validation_status) // -1) > (validation_rank(.before.validation_status) // -1))
                )
              )
            )
        ] | length),
        finding_improvement_count: ([$finding_changes[] | select(.change == "resolved")] | length)
      },
      modules: $changes,
      findings: $finding_changes
    }'
}

compare_runs_text() {
  local before_manifest="$1"
  local after_manifest="$2"

  compare_runs_json "$before_manifest" "$after_manifest" | jq -r '
    "Compare: \(.before.run_id) -> \(.after.run_id)",
    "Status: before=\(.before.status) after=\(.after.status)",
    "Modules: added=\(.summary.added_count) removed=\(.summary.removed_count) status_changed=\(.summary.status_changed_count) rc_changed=\(.summary.rc_changed_count) unchanged=\(.summary.unchanged_count)",
    "Regressions: \(.summary.regression_count)",
    "Improvements: \(.summary.improvement_count)",
    "Findings: new=\(.summary.new_finding_count) resolved=\(.summary.resolved_finding_count) not_retested=\(.summary.not_retested_finding_count) changed=\(.summary.changed_finding_count) unchanged=\(.summary.unchanged_finding_count)",
    "Finding regressions: \(.summary.finding_regression_count)",
    "Finding improvements: \(.summary.finding_improvement_count)",
    "",
    "change\tmodule\tbefore\tafter\treason",
    (
      .modules[]
      | select(.change != "unchanged")
      | [
          .change,
          .id,
          (.before.status // "-"),
          (.after.status // "-"),
          (.after.reason // .before.reason // "")
        ]
      | @tsv
    ),
    "",
    "change\tfinding\tbefore\tafter\ttitle\tretest_reason",
    (
      .findings[]
      | select(.change != "unchanged")
      | [
          .change,
          .id,
          (.before.validation_status // "-"),
          (.after.validation_status // "-"),
          .title,
          (.coverage.reason // "")
        ]
      | @tsv
    )
  '
}

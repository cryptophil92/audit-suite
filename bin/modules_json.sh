#!/usr/bin/env bash
# bin/modules_json.sh
# @version 0.4.0
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

# shellcheck source=../core/lib_args.sh
source "core/lib_args.sh"
# shellcheck source=../core/lib_modules.sh
source "core/lib_modules.sh"

usage_modules_json() {
  cat <<'EOF'
Usage: bash bin/modules_json.sh

Options:
  -h, --help
EOF
}

require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "jq requis pour produire le catalogue JSON." >&2
    return 1
  fi
}

emit_modules_json() {
  local catalog module paths executable=""
  catalog="$(module_catalog_json)" || return 1
  paths="$(jq -r '.modules[].path' <<< "$catalog")" || return 1
  while IFS= read -r module; do
    if ! _module_file_available "$module"; then
      printf 'Module inconnu ou indisponible: %s\n' "$module" >&2
      return 1
    fi
    if [[ -x "$module" ]]; then
      executable+="$module"$'\n'
    fi
  done <<< "$paths"

  # One validated snapshot. Keep array fields intact and expose only public keys.
  jq --arg executable "$executable" '
    ($executable | split("\n")) as $runnable
    | (.modules | sort_by(.order, .name) | map(
        .path as $path
        | {id, name, display_name, path, order,
           executable: ($runnable | index($path) != null),
           maturity, selectable, capabilities, intrusiveness, privileges,
           limitations, requirements}
      )) as $items
    | {
      kind: "audit-suite.modules",
      schema_version: "1.2.0",
      count: ($items | length),
      selectable_count: ([$items[] | select(.selectable)] | length),
      maturity_counts: {
        experimental: ([$items[] | select(.maturity == "experimental")] | length),
        partial: ([$items[] | select(.maturity == "partial")] | length),
        placeholder: ([$items[] | select(.maturity == "placeholder")] | length),
        deprecated: ([$items[] | select(.maturity == "deprecated")] | length),
        unknown: ([$items[] | select(.maturity == "unknown")] | length)
      },
      report_pipeline: {
        canonical_command: "bash bin/finalize_reports.sh <manifest.json>",
        timing: "after_manifest",
        legacy_module: "90_report_pack.sh",
        compatibility: "preserved_but_not_selectable_and_creates_no_archive"
      },
      modules: $items
    }' <<< "$catalog"
}

case "${1:-}" in
  -h|--help)
    usage_modules_json
    exit 0
    ;;
  "")
    ;;
  *)
    echo "Option inconnue: $1" >&2
    usage_modules_json >&2
    exit 2
    ;;
esac

require_jq
emit_modules_json

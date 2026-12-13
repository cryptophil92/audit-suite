#!/usr/bin/env bash
# bin/status_json.sh
# @version 0.3.0
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

# shellcheck source=../core/lib_history.sh
source "core/lib_history.sh"
# shellcheck source=../core/lib_modules.sh
source "core/lib_modules.sh"
# shellcheck source=../core/lib_preflight.sh
source "core/lib_preflight.sh"

REQUIRED_DEPS=(jq timeout tar gzip)
OPTIONAL_DEPS=(ip python3 nmap snmpwalk tmux whiptail zenity fzf whatweb arp-scan fping sslscan nuclei zeek suricata)

usage_status_json() {
  cat <<'EOF'
Usage: bash bin/status_json.sh [--without-history]

Options:
  --without-history   Skip the index count and return null.
  --for-snapshot      Reuse the module and history counts from the snapshot.
  -h, --help
EOF
}

require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "jq requis pour produire le status JSON." >&2
    return 1
  fi
}

dependency_array_json() {
  local dep available
  for dep in "$@"; do
    available=false
    if preflight_command_available "$dep"; then
      available=true
    fi
    printf '%s\t%s\n' "$dep" "$available"
  done | jq -Rn '[inputs | split("\t") | {name: .[0], available: (.[1] == "true")}]'
}

count_history_runs() {
  local index_path
  index_path="$(history_index_path)"

  if [[ ! -f "$index_path" || ! -s "$index_path" ]]; then
    printf '0\n'
    return 0
  fi

  jq -Rn 'reduce inputs as $line (0;
    (try ($line | fromjson) catch null) as $entry
    | if ($entry | type) == "object" then . + 1 else . end
  )' "$index_path"
}

count_modules() {
  modules_discover_sorted | wc -l | tr -d ' '
}

emit_status_json() {
  local required_json optional_json modules_count history_count
  local modules_dir_exists=false history_index_exists=false latest_exists=false

  preflight_detect_capabilities
  required_json="$(dependency_array_json "${REQUIRED_DEPS[@]}")"
  optional_json="$(dependency_array_json "${OPTIONAL_DEPS[@]}")"
  modules_count=null
  if [[ "$1" != "--for-snapshot" ]]; then
    modules_count="$(count_modules)" || modules_count=null
  fi
  history_count=null
  if [[ -z "$1" ]]; then
    history_count="$(count_history_runs)"
  fi

  [[ -d modules ]] && modules_dir_exists=true
  [[ -f "$(history_index_path)" ]] && history_index_exists=true
  [[ -f "$(history_latest_path)" ]] && latest_exists=true

  jq -n \
    --arg kind "audit-suite.status" \
    --arg schema_version "1.1.0" \
    --arg cwd "$REPO_DIR" \
    --arg history_dir "$(history_dir)" \
    --arg history_index "$(history_index_path)" \
    --arg history_latest "$(history_latest_path)" \
    --argjson required "$required_json" \
    --argjson optional "$optional_json" \
    --argjson modules_count "$modules_count" \
    --argjson for_snapshot "$([[ "$1" == "--for-snapshot" ]] && printf true || printf false)" \
    --argjson history_count "$history_count" \
    --argjson modules_dir_exists "$modules_dir_exists" \
    --argjson history_index_exists "$history_index_exists" \
    --argjson latest_exists "$latest_exists" \
    --arg platform "$PREFLIGHT_PLATFORM" \
    --argjson platform_supported "$([[ "$PREFLIGHT_PLATFORM_SUPPORTED" == "1" ]] && printf true || printf false)" \
    --argjson ip_available "$([[ "$PREFLIGHT_IP_AVAILABLE" == "1" ]] && printf true || printf false)" \
    --argjson python_available "$([[ "$PREFLIGHT_PYTHON_AVAILABLE" == "1" ]] && printf true || printf false)" \
    --argjson python_supported "$([[ "$PREFLIGHT_PYTHON_VERSION_SUPPORTED" == "1" ]] && printf true || printf false)" \
    --argjson raw_socket_available "$([[ "$PREFLIGHT_RAW_SOCKET_AVAILABLE" == "1" ]] && printf true || printf false)" \
    '{
      kind: $kind,
      schema_version: $schema_version,
      available: true,
      ready: ($platform_supported and $modules_dir_exists and ($modules_count > 0 or $for_snapshot)
              and all($required[]; .available)),
      cwd: $cwd,
      checks: {
        modules_dir_exists: $modules_dir_exists,
        history_index_exists: $history_index_exists,
        latest_exists: $latest_exists
      },
      counts: {
        modules: $modules_count,
        history_runs: $history_count
      },
      paths: {
        history: $history_dir,
        history_index: $history_index,
        history_latest: $history_latest
      },
      dependencies: {
        required: $required,
        optional: $optional
      },
      capabilities: {
        platform: {
          family: $platform,
          supported: $platform_supported,
          reference: "Kali/Linux"
        },
        environment_detection: {
          iproute2_available: $ip_available,
          degraded_without_iproute2: true
        },
        api: {
          python3_available: $python_available,
          minimum_version: "3.10",
          minimum_version_met: $python_supported,
          engine_usable_without_python: true
        },
        privileges: {
          raw_socket_available: $raw_socket_available,
          fallback: "tcp_connect_without_os_detection_and_udp"
        }
      }
    }'
}

case "${1:-}" in
  -h|--help)
    usage_status_json
    exit 0
    ;;
  ""|--without-history|--for-snapshot)
    ;;
  *)
    echo "Option inconnue: $1" >&2
    usage_status_json >&2
    exit 2
    ;;
esac

require_jq
emit_status_json "${1:-}"

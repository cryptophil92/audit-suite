#!/usr/bin/env bash
# bin/routes_json.sh
# @version 0.2.29
set -Eeuo pipefail

usage_routes_json() {
  cat <<'EOF'
Usage: bash bin/routes_json.sh

Options:
  -h, --help
EOF
}

require_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    echo "jq requis pour produire les routes JSON." >&2
    return 1
  fi
}

emit_routes_json() {
  local script_dir
  script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  cd "$script_dir/.."
  jq '{
    kind: "audit-suite.routes",
    schema_version: "2.0.0",
    routes: [.paths | to_entries[] | .key as $path | .value.get | {
      method: "GET", path: $path, type: .["x-response-type"],
      query: [.parameters[]? | select(.in == "query") | .name],
      requires_query: [.parameters[]? | select(.in == "query" and .required) | .name],
      responses: (.responses | keys)
    }]
  }' api/openapi.json
}

case "${1:-}" in
  -h|--help)
    usage_routes_json
    exit 0
    ;;
  "")
    ;;
  *)
    echo "Option inconnue: $1" >&2
    usage_routes_json >&2
    exit 2
    ;;
esac

require_jq
emit_routes_json

#!/usr/bin/env bash
# bin/report_pack.sh
# @version 0.2.5
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

# shellcheck source=../core/lib_report_pack.sh
source "core/lib_report_pack.sh"

usage() {
  cat <<'EOF'
Usage: bin/report_pack.sh [--list] <manifest.json> [archive.tar.gz]

Archive privée. Elle peut contenir les adresses, les preuves et le journal brut.
Conservez-la localement. Pour préparer une copie à contrôler avant transmission,
utilisez bin/report_html.sh --shareable.

  --list    Afficher les pièces et leur taille en octets sans créer l’archive.

Exemples
  bash bin/report_pack.sh --list output/RUN_1/manifest.json
  bash bin/report_pack.sh output/RUN_1/manifest.json
  bash bin/report_pack.sh output/RUN_1/manifest.json output/RUN_1/RUN_1_PRIVATE_report_pack.tar.gz
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if [[ "${1:-}" == --list && $# == 2 ]]; then
  report_pack_list "$2"
  exit 0
fi

if (( $# < 1 || $# > 2 )) || [[ "$1" == -* ]]; then
  usage >&2
  exit 2
fi

manifest_path="$1"
output_path="${2:-}"

report_pack_build "$manifest_path" "$output_path"

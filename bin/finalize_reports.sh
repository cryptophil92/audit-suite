#!/usr/bin/env bash
# bin/finalize_reports.sh
# @version 0.2.6
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

usage() {
  cat <<'EOF'
Usage: bin/finalize_reports.sh <manifest.json>

Génère les sorties finales locales d'un run :
- report.html
- *_PRIVATE_report_pack.tar.gz (privé, à conserver localement)

La commande lit uniquement les fichiers locaux déjà générés.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if (( $# != 1 )); then
  usage >&2
  exit 2
fi

manifest_path="$1"
html_path="$(bash bin/report_html.sh "$manifest_path")"
[[ -f "$html_path" && -s "$html_path" ]] || { echo "Rapport HTML absent ou vide." >&2; exit 1; }
printf 'HTML_REPORT=%s\n' "$html_path"

# Publier le chemin du rapport dès sa création, même si l'archive échoue.
pack_path="$(bash bin/report_pack.sh "$manifest_path")"
[[ -f "$pack_path" && -s "$pack_path" ]] || { echo "Archive absente ou vide." >&2; exit 1; }
printf 'REPORT_PACK=%s\n' "$pack_path"

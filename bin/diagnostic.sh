#!/usr/bin/env bash
# Point d'entrée utilisable même lorsque Python manque au premier démarrage.
set -Eeuo pipefail

usage() {
  printf '%s\n' \
    'Usage: bash bin/diagnostic.sh [--exact]' \
    "Vérifie le socle et les fichiers de l’interface locale, hors ligne et en lecture seule." \
    '  --exact    Vérifier aussi les versions exactes de livraison.' \
    '  -h, --help Afficher cette aide.'
}

if (( $# > 1 )); then usage >&2; exit 2; fi
if (( $# == 1 )); then
  case "$1" in
    --exact) ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
fi

if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' \
    '[BLOQUÉ] Socle · python3 est absent. Les versions ne peuvent pas être vérifiées.' \
    '[BLOQUÉ] Interface locale · Python est nécessaire au service local.' \
    '[NON VÉRIFIÉ] Profil exact de livraison.' \
    'Vérifiez que le Python 3 du projet est accessible dans PATH. Voir docs/DIAGNOSTIC.md.' >&2
  exit 1
fi

directory="${BASH_SOURCE[0]%/*}"
[[ "$directory" != "${BASH_SOURCE[0]}" ]] || directory=.
if [[ ! -r "$directory/diagnostic.py" || ! -r "$directory/check_toolchain.py" ]]; then
  printf '[ERREUR] Outil incomplet. Vérifiez les fichiers de bin/ dans la copie du projet.\n' >&2
  exit 2
fi

exec python3 -B "$directory/diagnostic.py" "$@"

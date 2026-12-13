#!/usr/bin/env bash
# core/lib_args.sh
# @version 0.2.11
set -Eeuo pipefail

AUDIT_ARG_HELP=0
AUDIT_ARG_VERSION=0
AUDIT_ARG_ALLOW_PUBLIC=0
AUDIT_ARG_CONFIRMED=0
AUDIT_ARG_DRY_RUN=0
AUDIT_ARG_LIST_MODULES=0
AUDIT_ARG_PROFILE=""
AUDIT_ARG_TARGETS=""
AUDIT_ARG_CATEGORIES=""
AUDIT_ARG_RUN_ID=""
AUDIT_ARG_OPTS=""

usage() {
  cat <<'EOF'
Usage: ./audit.sh [options]

Options:
  --profile <fast|full|stealth>       Définit le profil sans menu interactif.
  --targets <cidr[,cidr...]>          Définit les cibles sans menu interactif.
  --categories <module[,module...]|all> Définit les modules/catégories sans menu interactif.
  --run-id <id>                       Nom de 1 à 128 caractères ASCII, commençant
                                      par une lettre ou un chiffre, puis lettres,
                                      chiffres, points, tirets, _ ou deux-points.
  --no-udp                            Désactive UDP.
  --no-zeek                           Désactive Zeek.
  --no-suricata                       Désactive Suricata.
  --allow-public                      Autorise les cibles publiques avec autorisation explicite.
  --confirm-authorized                Confirme que le périmètre et les contrôles sont autorisés.
  --dry-run                           Valide et affiche le plan sans exécuter de modules.
  --list-modules                      Liste les modules disponibles puis quitte.
  --version                           Affiche la version et le commit puis quitte.
  -h, --help                          Affiche cette aide.

Sans terminal interactif, une exécution exige --profile, --targets, --categories
et --confirm-authorized. Les cibles publiques restent bloquées par défaut.
L'aperçu exige des cibles et des catégories, et utilise le profil fast par défaut.

Codes de sortie
  0  Consultation, aperçu ou exécution complète
  1  Prérequis manquants, échec ou aucun contrôle réalisé
  2  Paramètres invalides, autorisation absente ou annulation
  3  Couverture partielle
  4  Bilan, export ou historique incomplet
  130 / 143  Interruption par INT / TERM

Exemple sans exécution
  ./audit.sh --dry-run --targets 127.0.0.1 --categories all
EOF
}

_args_require_value() {
  local opt="$1"
  local value="${2:-}"

  if [[ -z "$value" || "$value" == --* ]]; then
    echo "Valeur manquante pour $opt" >&2
    return 1
  fi
}

_args_validate_profile() {
  local profile="$1"

  case "$profile" in
    fast|full|stealth)
      return 0
      ;;
    *)
      echo "Profil invalide: $profile" >&2
      return 1
      ;;
  esac
}

validate_run_id() {
  local run_id="$1"
  local LC_ALL=C

  if [[ -z "$run_id" ]]; then
    echo "Run ID vide." >&2
    return 1
  fi

  if ! [[ "$run_id" =~ ^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$ ]]; then
    echo "Nom d'audit invalide. Commencez par une lettre ou un chiffre ASCII. Maximum 128 caractères parmi A-Z, a-z, 0-9 et ._:-" >&2
    return 1
  fi
}

_args_append_opt() {
  local opt="$1"

  if [[ -z "$AUDIT_ARG_OPTS" ]]; then
    AUDIT_ARG_OPTS="$opt"
  else
    case ",$AUDIT_ARG_OPTS," in
      *",$opt,"*) ;;
      *) AUDIT_ARG_OPTS="$AUDIT_ARG_OPTS,$opt" ;;
    esac
  fi
}

parse_audit_args() {
  AUDIT_ARG_HELP=0
  AUDIT_ARG_VERSION=0
  AUDIT_ARG_ALLOW_PUBLIC=0
  AUDIT_ARG_CONFIRMED=0
  AUDIT_ARG_DRY_RUN=0
  AUDIT_ARG_LIST_MODULES=0
  AUDIT_ARG_PROFILE=""
  AUDIT_ARG_TARGETS=""
  AUDIT_ARG_CATEGORIES=""
  AUDIT_ARG_RUN_ID=""
  AUDIT_ARG_OPTS=""

  while (( $# > 0 )); do
    case "$1" in
      --profile)
        _args_require_value "$1" "${2:-}" || return 2
        _args_validate_profile "$2" || return 2
        AUDIT_ARG_PROFILE="$2"
        shift 2
        ;;
      --profile=*)
        AUDIT_ARG_PROFILE="${1#*=}"
        _args_validate_profile "$AUDIT_ARG_PROFILE" || return 2
        shift
        ;;
      --targets)
        _args_require_value "$1" "${2:-}" || return 2
        AUDIT_ARG_TARGETS="$2"
        shift 2
        ;;
      --targets=*)
        AUDIT_ARG_TARGETS="${1#*=}"
        _args_require_value "--targets" "$AUDIT_ARG_TARGETS" || return 2
        shift
        ;;
      --categories)
        _args_require_value "$1" "${2:-}" || return 2
        AUDIT_ARG_CATEGORIES="$2"
        shift 2
        ;;
      --categories=*)
        AUDIT_ARG_CATEGORIES="${1#*=}"
        _args_require_value "--categories" "$AUDIT_ARG_CATEGORIES" || return 2
        shift
        ;;
      --run-id)
        _args_require_value "$1" "${2:-}" || return 2
        validate_run_id "$2" || return 2
        AUDIT_ARG_RUN_ID="$2"
        shift 2
        ;;
      --run-id=*)
        AUDIT_ARG_RUN_ID="${1#*=}"
        _args_require_value "--run-id" "$AUDIT_ARG_RUN_ID" || return 2
        validate_run_id "$AUDIT_ARG_RUN_ID" || return 2
        shift
        ;;
      --no-udp)
        _args_append_opt "no-udp"
        shift
        ;;
      --no-zeek)
        _args_append_opt "no-zeek"
        shift
        ;;
      --no-suricata)
        _args_append_opt "no-suricata"
        shift
        ;;
      --allow-public)
        AUDIT_ARG_ALLOW_PUBLIC=1
        shift
        ;;
      --confirm-authorized)
        AUDIT_ARG_CONFIRMED=1
        shift
        ;;
      --dry-run)
        AUDIT_ARG_DRY_RUN=1
        shift
        ;;
      --list-modules)
        AUDIT_ARG_LIST_MODULES=1
        shift
        ;;
      --version)
        AUDIT_ARG_VERSION=1
        shift
        ;;
      -h|--help)
        AUDIT_ARG_HELP=1
        shift
        ;;
      *)
        echo "Option inconnue: $1" >&2
        return 2
        ;;
    esac
  done
}

normalize_csv_to_commas() {
  local value="$1"
  printf '%s' "$value" | tr ' \n' ',' | sed 's/,,*/,/g; s/^,//; s/,$//'
}

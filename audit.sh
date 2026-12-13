#!/usr/bin/env bash
# audit.sh - Launcher principal de la suite d'audit
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Charger le parsing CLI en premier pour exposer usage()
# shellcheck source=/dev/null
source "core/lib_args.sh"

if ! parse_audit_args "$@"; then
  usage >&2
  exit 2
fi

if [[ "$AUDIT_ARG_HELP" == "1" ]]; then
  usage
  exit 0
fi

if [[ "$AUDIT_ARG_VERSION" == "1" ]]; then
  # shellcheck source=core/lib_version.sh
  source "core/lib_version.sh"
  printf 'AUDIT-SUITE %s (%s)\n' "$(audit_suite_version)" "$(audit_suite_commit)"
  exit 0
fi

ALLOW_PUBLIC="$AUDIT_ARG_ALLOW_PUBLIC"

# Charger libs
for lib in core/lib_logging.sh core/lib_detect.sh core/lib_menu.sh core/lib_validate.sh core/lib_modules.sh core/lib_run_paths.sh core/lib_runner.sh core/lib_history.sh core/lib_preflight.sh; do
  # shellcheck source=/dev/null
  source "$lib"
done

finalize_run_outputs() {
  local manifest_path="$1" output line html="" pack="" rc=0
  output="$(bash bin/finalize_reports.sh "$manifest_path" 2>>"$LOG_FILE")" || rc=1
  while IFS= read -r line; do
    case "$line" in
      HTML_REPORT=*) html="${line#*=}" ;;
      REPORT_PACK=*) pack="${line#*=}" ;;
    esac
    [[ -z "$line" ]] || emit INFO "report" "$line"
  done <<< "$output"

  if [[ -f "$html" && -s "$html" ]]; then
    printf '[OK] Rapport HTML privé · %s\n' "$html"
  else
    printf '[ÉCHEC] Rapport HTML · %s/report.html\n  Réessayer avec bash bin/report_html.sh %q\n' "$RUN_DIR" "$manifest_path" >&2
    rc=1
  fi
  if [[ -f "$pack" && -s "$pack" ]]; then
    printf '[OK] Archive privée · %s\n' "$pack"
  else
    printf '[ABSENTE] Archive privée · %s/%s_PRIVATE_report_pack.tar.gz\n  Après le rapport, lancer bash bin/report_pack.sh %q\n' "$RUN_DIR" "$RUN_ID" "$manifest_path" >&2
    rc=1
  fi
  return "$rc"
}

generate_module_findings() {
  local results_file collected_at adapter_output
  local -a adapter_args=()

  results_file="$(_module_results_file)"
  collected_at="$(
    jq -s -r '
      map(select(.id == "20_portscan_nmap"))
      | last
      | .finished_at // empty
    ' "$results_file"
  )"
  [[ -n "$collected_at" ]] || collected_at="$(date -Is)"

  adapter_args+=(--collected-at "$collected_at")
  if [[ -n "${AUDIT_FINDINGS_FILE:-}" ]]; then
    adapter_args+=(--base "$AUDIT_FINDINGS_FILE")
  fi
  adapter_args+=("$RUN_DIR" "$TARGETS")

  if adapter_output="$(bash bin/findings_from_modules.sh "${adapter_args[@]}" 2>&1)"; then
    while IFS= read -r line; do
      [[ -n "$line" ]] && emit INFO "findings" "$line"
    done <<< "$adapter_output"
    return 0
  else
    emit ERROR "findings" "Module findings adaptation failed: $adapter_output"
    return 1
  fi
}

resolve_run_id() {
  if [[ -n "${AUDIT_ARG_RUN_ID:-}" ]]; then
    printf '%s\n' "$AUDIT_ARG_RUN_ID"
  else
    printf 'AUDIT_%s\n' "$(date -u +%Y%m%dT%H%M%SZ)"
  fi
}

print_available_modules() {
  discover_modules_sorted | sed 's#^modules/##'
}

print_plan() {
  local selected="$1"
  local planned_run_id="$2"
  local -a scope=() controls=()
  read -r -a scope <<< "$TARGETS"
  read -r -a controls <<< "$selected"

  if [[ "$AUDIT_ARG_DRY_RUN" != 1 ]]; then
    printf '\nAUDIT-SUITE · Périmètre à vérifier avant exécution\n'
    printf 'Audit %s · profil %s\n' "$planned_run_id" "$PROFILE"
    printf 'Cibles (%d) · %s\n' "${#scope[@]}" "${TARGETS// /, }"
    printf 'Contrôles demandés (%d) · %s\n' "${#controls[@]}" "${selected// /, }"
    printf 'Options · %s\n' "${OPTS:-aucune exclusion supplémentaire}"
    return 0
  fi

  cat <<EOF

AUDIT-SUITE dry run · Aperçu sans exécution
Cibles (${#scope[@]}) · ${TARGETS// /, }
Run ID: $planned_run_id
Profile: $PROFILE
Targets: $TARGETS
Categories: $CATEGORIES
Selected modules: $selected
Options:
  allow_public: $ALLOW_PUBLIC
  no_udp: $OPTS_NO_UDP
  no_zeek: $OPTS_NO_ZEEK
  no_suricata: $OPTS_NO_SURICATA
EOF
}

if [[ "$AUDIT_ARG_LIST_MODULES" == "1" ]]; then
  print_available_modules
  exit 0
fi

cancel_run() {
  printf 'Audit annulé. %s Aucun contrôle lancé.\n' "$1" >&2
  exit 2
}

# Appel indirect par les gestionnaires INT et TERM.
# shellcheck disable=SC2317,SC2329
on_interrupt() {
  local rc="$1"
  trap '' INT TERM
  printf '\nAudit interrompu. Aucun autre contrôle ne sera lancé.\n' >&2
  if (( RUNNING_MODULES == 0 )); then
    exit "$rc"
  fi
  interrupt_modules "$rc"
  emit WARN "launcher" "interrupted rc=$rc"
}

RUNNING_MODULES=0
trap 'on_interrupt 130' INT
trap 'on_interrupt 143' TERM

PROFILE="$AUDIT_ARG_PROFILE"
TARGETS="$AUDIT_ARG_TARGETS"
CATEGORIES="$AUDIT_ARG_CATEGORIES"
OPTS="$AUDIT_ARG_OPTS"
MODE=execute

if [[ "$AUDIT_ARG_DRY_RUN" == 1 ]]; then
  MODE=preview
  PROFILE="${PROFILE:-fast}"
  [[ -n "$TARGETS" && -n "$CATEGORIES" ]] || cancel_run "Aperçu incomplet. Précisez --targets et --categories."
elif [[ "$AUDIT_ARG_CONFIRMED" == 1 ]]; then
  [[ -n "$PROFILE" && -n "$TARGETS" && -n "$CATEGORIES" ]] ||
    cancel_run "Précisez --profile, --targets et --categories avec --confirm-authorized."
else
  [[ -t 0 ]] || cancel_run "Sans terminal, fournissez --profile, --targets, --categories et --confirm-authorized. Pour un aperçu, utilisez --dry-run."
  if [[ -z "$PROFILE" ]]; then
    PROFILE="$(ui_pick_profile)" || cancel_run "Profil non confirmé."
    _args_validate_profile "$PROFILE" || cancel_run "Profil non valide."
  fi
  if [[ -z "$TARGETS" ]]; then
    TARGETS="$(ui_enter_targets)" || cancel_run "Périmètre non confirmé."
  fi
fi

TARGETS="$(validate_targets "$TARGETS" "$ALLOW_PUBLIC")" || cancel_run "Périmètre non valide."
if [[ "$ALLOW_PUBLIC" == 1 ]]; then
  printf 'ATTENTION · Périmètres publics permis. Vérifiez votre autorisation écrite.\n' >&2
fi
if [[ -z "$CATEGORIES" ]]; then
  CATEGORIES="$(ui_pick_categories)" || cancel_run "Sélection annulée."
fi
CATEGORIES="$(normalize_csv_to_commas "$CATEGORIES")"
SELECTED="$(selected_modules_to_runner_args "$CATEGORIES")" ||
  cancel_run "Sélection invalide. Consultez --list-modules."

if [[ "$MODE" == execute && "$AUDIT_ARG_CONFIRMED" == 0 && -z "$OPTS" ]]; then
  OPTS="$(ui_confirm_opts)" || cancel_run "Options non confirmées."
fi
OPTS="$(normalize_csv_to_commas "$OPTS")"
OPTS_NO_UDP=0; OPTS_NO_ZEEK=0; OPTS_NO_SURICATA=0
[[ "$OPTS" == *"no-udp"* ]] && OPTS_NO_UDP=1
[[ "$OPTS" == *"no-zeek"* ]] && OPTS_NO_ZEEK=1
[[ "$OPTS" == *"no-suricata"* ]] && OPTS_NO_SURICATA=1

RUN_ID="$(resolve_run_id)"
validate_run_paths_available "$RUN_ID" || exit 1
if [[ "$MODE" == execute && "$AUDIT_ARG_CONFIRMED" == 0 && ! -t 1 ]]; then
  # Ne pas masquer le périmètre si la sortie standard est redirigée.
  preflight_run "$SELECTED" "$MODE" >&2 || exit 1
  print_plan "$SELECTED" "$RUN_ID" >&2
else
  preflight_run "$SELECTED" "$MODE" || exit 1
  print_plan "$SELECTED" "$RUN_ID"
fi
if [[ "$MODE" == preview ]]; then
  exit 0
fi
if [[ "$AUDIT_ARG_CONFIRMED" == 0 ]]; then
  ui_confirm_plan || cancel_run "Autorisation non confirmée."
fi

detect_env
umask 077
RUN_DIR="$(run_output_path "$RUN_ID")"
LOG_DIR="$(run_log_path "$RUN_ID")"
TMP_DIR="$RUN_DIR/tmp"
reserve_run_paths "$RUN_ID" || exit 1
mkdir "$TMP_DIR"
init_logging "$RUN_ID"
emit INFO "launcher" "Start profile=$PROFILE targets=$TARGETS allow_public=$ALLOW_PUBLIC opts=no-udp:$OPTS_NO_UDP,no-zeek:$OPTS_NO_ZEEK,no-suricata:$OPTS_NO_SURICATA"

export RUN_ID TARGETS PROFILE RUN_DIR LOG_DIR LOG_FILE LOG_BUS OPTS_NO_UDP OPTS_NO_ZEEK OPTS_NO_SURICATA DEF_IFACE DEF_CIDR HAVE_X11 HAVE_TMUX ALLOW_PUBLIC AUDIT_RAW_SOCKET_AVAILABLE

RUNNING_MODULES=1
run_modules "$SELECTED"
RUNNING_MODULES=0

MANIFEST_PATH="$RUN_DIR/manifest.json"
printf '\nDossier · %s\nJournal · %s\n' "$RUN_DIR" "$LOG_FILE"
if (( RUN_INTERRUPT_RC == 0 )); then
  if ! generate_module_findings || [[ ! -s "$RUN_DIR/findings.json" ]]; then
    printf '[ÉCHEC] Constats indisponibles. Résultats bruts conservés dans %s\n' "$RUN_DIR" >&2
    exit 4
  fi
  printf '[OK] Constats · %s/findings.json\n' "$RUN_DIR"
else
  printf '[ARRÊT] Constats non consolidés et exports non lancés.\n'
fi
export AUDIT_FINDINGS_FILE="$RUN_DIR/findings.json"
if ! write_manifest_json "$MANIFEST_PATH" "$SELECTED"; then
  printf '[ÉCHEC] Bilan JSON indisponible. Résultats bruts conservés dans %s\n' "$RUN_DIR" >&2
  (( RUN_INTERRUPT_RC == 0 )) || exit "$RUN_INTERRUPT_RC"
  exit 4
fi
printf '[OK] Bilan JSON · %s\n' "$MANIFEST_PATH"

read -r status successes partials failures skipped total findings < <(
  jq -r '.summary | [.status, .success_count, .partial_count, .failed_count, .skipped_count,
    .module_count, .findings.total_count] | @tsv' "$MANIFEST_PATH"
)
case "$status" in
  success) label="Contrôles terminés"; rc=0 ;;
  partial) label="Couverture partielle"; rc=3 ;;
  empty) label="Aucun contrôle réalisé"; rc=1 ;;
  interrupted) label="Audit interrompu"; rc="$RUN_INTERRUPT_RC" ;;
  *) label="Échec"; rc=1 ;;
esac
printf '%s · %s sur %s terminés, %s partiels, %s en échec, %s ignorés.\n' \
  "$label" "$successes" "$total" "$partials" "$failures" "$skipped"
if (( RUN_INTERRUPT_RC == 0 )); then
  printf 'Constats enregistrés · %s\n' "$findings"
  finalize_run_outputs "$MANIFEST_PATH" || rc=4
fi

# Isoler l'écriture pour conserver errexit dans la fonction, même si on
# doit intercepter un échec et rendre le bilan à l'utilisateur.
history_record_run "$MANIFEST_PATH" &
if wait "$!"; then
  printf '[OK] Historique · %s\n' "$(history_index_path)"
else
  printf '[ÉCHEC] Historique non actualisé · %s\n' "$(history_index_path)" >&2
  (( RUN_INTERRUPT_RC != 0 )) || rc=4
fi
emit INFO "launcher" "status=$status rc=$rc output=$RUN_DIR"
exit "$rc"

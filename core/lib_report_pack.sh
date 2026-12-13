#!/usr/bin/env bash
# core/lib_report_pack.sh
# @version 0.2.5
set -Eeuo pipefail

_report_pack_requirements() {
  local missing=0
  local dep

  for dep in jq tar gzip; do
    if ! command -v "$dep" >/dev/null 2>&1; then
      echo "$dep is required to build report packs" >&2
      missing=1
    fi
  done

  (( missing == 0 ))
}

# shellcheck source=lib_findings.sh
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib_findings.sh"

_report_pack_run_id() {
  local manifest_path="$1"

  if [[ ! -f "$manifest_path" || -L "$manifest_path" ]]; then
    echo "Le manifeste doit être un fichier ordinaire." >&2
    return 1
  fi
  findings_validate_manifest_file "$manifest_path" || return 1
  jq -er '.run_id | select(test("^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\\z"))' "$manifest_path" || {
    echo "Identifiant d’audit invalide." >&2
    return 1
  }
}

report_pack_default_output_path() {
  local manifest_path="$1" run_id
  run_id="$(_report_pack_run_id "$manifest_path")" || return 1
  printf '%s\n' "$(dirname -- "$manifest_path")/${run_id}_PRIVATE_report_pack.tar.gz"
}

# Sans dossier de destination, seule la taille des sources est lue.
_report_pack_item() {
  local src="$1" name="$2" stage="$3" bytes
  if [[ ! -f "$src" || -L "$src" ]]; then
    return 0
  fi
  if [[ -n "$stage" ]]; then
    mkdir -p -- "$(dirname -- "$stage/$name")" || return 1
    cp -P -- "$src" "$stage/$name" || return 1
    src="$stage/$name"
    [[ -f "$src" && ! -L "$src" ]] || return 1
  fi
  bytes="$(wc -c < "$src")" || return 1
  printf '%s\t%s\n' "$bytes" "$name"
}

_report_pack_inventory() {
  local manifest_path="$1" run_id="$2" stage="$3"
  local run_dir output_dir logs_dir declared_output declared_logs files file module
  run_dir="$(dirname -- "$manifest_path")"
  _report_pack_item "$manifest_path" manifest.json "$stage" || return 1
  [[ -f "$manifest_path" ]] || return 1

  # Les chemins issus du manifeste ne déterminent jamais les sources à copier.
  # Ils doivent désigner le dossier de cet audit ou son journal associé.
  declared_output="$(jq -r '.paths.output // empty' "$manifest_path")" || return 1
  if [[ -L "$run_dir" || "$(basename -- "$run_dir")" != "$run_id" || ! "$declared_output" -ef "$run_dir" ]]; then
    echo 'Dossier de cet audit non confirmé. Seul le manifeste sera inclus.' >&2
    return 0
  fi
  _report_pack_item "$run_dir/report.html" report.html "$stage" || return 1

  output_dir="$(dirname -- "$run_dir")"
  logs_dir="$(dirname -- "$output_dir")/logs"
  declared_logs="$(jq -r '.paths.logs // empty' "$manifest_path")" || return 1
  if [[ "$(basename -- "$output_dir")" == output && ! -L "$output_dir" &&
        ! -L "$logs_dir" && ! -L "$logs_dir/$run_id" && "$declared_logs" -ef "$logs_dir/$run_id" ]]; then
    _report_pack_item "$logs_dir/$run_id/combined.log" logs/combined.log "$stage" || return 1
  fi

  # Autoriser result.txt des anciens modules et les preuves directes citées
  # par les constats. Aucun parcours récursif, fichier caché ou sous-dossier.
  files="$(jq -r '
    .paths.output as $root
    | [.modules[]?
       | select(.id | strings | test("^[A-Za-z0-9][A-Za-z0-9_-]{0,127}\\z"))
       | select(.output_path == ($root + "/" + .id))
       | select(.status != "skipped")
       | .id] as $modules
    | [($modules[] + "/result.txt"),
       (.findings[]?.evidence[]?.path
        | strings
        | select(test("^[A-Za-z0-9_-]+/[A-Za-z0-9][A-Za-z0-9_.-]*\\.(txt|json|jsonl|xml|csv|gnmap|nmap)\\z"))
        | select(split("/")[0] as $id | $modules | index($id) != null))]
    | unique[]
  ' "$manifest_path")" || return 1
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    module="${file%%/*}"
    [[ ! -L "$run_dir/$module" ]] || continue
    _report_pack_item "$run_dir/$file" "results/$file" "$stage" || return 1
  done <<< "$files"
}

report_pack_list() {
  local manifest_path="$1" run_id
  run_id="$(_report_pack_run_id "$manifest_path")" || return 1
  printf 'Archive privée · données sensibles · %s\n' "$run_id"
  printf 'Les fichiers README.txt et PACK_CONTENTS.txt accompagneront les pièces suivantes.\n'
  printf 'Octets\tPièce\n'
  _report_pack_inventory "$manifest_path" "$run_id" ""
}

report_pack_build() (
  local manifest_path="$1" output_path="${2:-}" run_id
  local tmp_parent tmp_archive="" pack_root pack_dir

  umask 077
  _report_pack_requirements || return 1
  run_id="$(_report_pack_run_id "$manifest_path")" || return 1
  if [[ -z "$output_path" ]]; then
    output_path="$(dirname -- "$manifest_path")/${run_id}_PRIVATE_report_pack.tar.gz"
  fi
  if [[ "$output_path" != *.tar.gz || -d "$output_path" || -L "$output_path" || "$output_path" -ef "$manifest_path" ]]; then
    echo 'Choisissez un fichier .tar.gz distinct du manifeste, sans lien symbolique.' >&2
    return 1
  fi

  printf 'Archive privée · données sensibles. Conserver localement.\n' >&2
  mkdir -p -- "$(dirname -- "$output_path")" || return 1
  tmp_parent="$(mktemp -d)" || return 1
  trap 'rm -rf -- "$tmp_parent"; if [[ -n "$tmp_archive" ]]; then rm -f -- "$tmp_archive"; fi' EXIT
  pack_root="AUDIT_SUITE_REPORT_PACK_$run_id"
  pack_dir="$tmp_parent/$pack_root"
  mkdir -p -- "$pack_dir" || return 1
  _report_pack_inventory "$manifest_path" "$run_id" "$pack_dir" > "$pack_dir/PACK_CONTENTS.txt" || return 1
  [[ -s "$pack_dir/manifest.json" ]] || return 1
  cat > "$pack_dir/README.txt" <<EOF || return 1
AUDIT-SUITE · Archive privée · données sensibles
Audit $run_id

Conserver cette archive localement. Elle peut contenir des identifiants,
des adresses, des preuves et un journal brut. Ne pas la transmettre à un tiers.
PACK_CONTENTS.txt indique la taille en octets et le nom de chaque pièce.
Pour préparer une copie à contrôler, utiliser le manifeste source avec
bin/report_html.sh --shareable puis relire le résultat avant transmission.
EOF

  tmp_archive="$(mktemp -- "$output_path.tmp.XXXXXX")" || return 1
  tar -C "$tmp_parent" -czf "$tmp_archive" "$pack_root" || return 1
  mv -- "$tmp_archive" "$output_path" || return 1
  tmp_archive=""
  printf '%s\n' "$output_path"
)

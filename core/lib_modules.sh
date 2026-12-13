#!/usr/bin/env bash
# core/lib_modules.sh
# @version 0.3.0
set -Eeuo pipefail

module_catalog_json() {
  local catalog="etc/module-catalog.json"
  local data
  if [[ ! -d etc || -L etc || ! -f "$catalog" || -L "$catalog" ]] ||
    ! command -v jq >/dev/null 2>&1; then
    printf 'Catalogue des modules absent ou invalide.\n' >&2
    return 1
  fi
  data="$(cat "$catalog")" || return 1
  if ! jq -es -f schemas/module-catalog-1.0.0.validator.jq <<< "$data" >/dev/null 2>&1; then
    printf 'Catalogue des modules absent ou invalide.\n' >&2
    return 1
  fi
  printf '%s\n' "$data"
}

module_name_from_token() {
  local token="${1#modules/}"
  [[ "$token" =~ ^[0-9]{2}_[A-Za-z0-9_]+\.sh$ ]] || return 1
  printf '%s\n' "$token"
}

module_path_from_name() {
  local name
  name="$(module_name_from_token "$1")" || return 1
  printf 'modules/%s\n' "$name"
}

_module_file_available() {
  [[ -d modules && ! -L modules && -f "$1" && ! -L "$1" ]]
}

module_metadata_json() {
  local name catalog
  name="$(module_name_from_token "$1")" || return 1
  _module_file_available "modules/$name" || return 1
  catalog="$(module_catalog_json)" || return 1
  jq -ce --arg name "$name" '.modules[] | select(.name == $name)' <<< "$catalog"
}

modules_discover_sorted() {
  local catalog module paths
  catalog="$(module_catalog_json)" || return 1
  paths="$(jq -r '.modules | sort_by(.order, .name)[] | .path' <<< "$catalog")" || return 1
  while IFS= read -r module; do
    if ! _module_file_available "$module"; then
      printf 'Module inconnu ou indisponible: %s\n' "$module" >&2
      return 1
    fi
  done <<< "$paths"
  printf '%s\n' "$paths"
}

module_exists() {
  module_metadata_json "$1" >/dev/null
}

module_selection_metadata() {
  local metadata
  metadata="$(module_metadata_json "$1")" || return 1
  jq -r '[(if .selectable then "1" else "0" end), .maturity, (.limitations // "")] | join("|")' <<< "$metadata"
}

module_is_selectable() {
  local name="$1"
  local metadata selectable maturity limitations

  metadata="$(module_selection_metadata "$name")" || return 1
  IFS='|' read -r selectable maturity limitations <<< "$metadata"
  [[ "$selectable" == "1" ]]
}

modules_selectable_paths() {
  local module paths
  paths="$(modules_discover_sorted)" || return 1

  while IFS= read -r module; do
    [[ -n "$module" ]] || continue
    if module_is_selectable "$module"; then
      printf '%s\n' "$module"
    fi
  done <<< "$paths"
}

modules_all_names() {
  local module
  local names=()
  local paths
  paths="$(modules_selectable_paths)" || return 1

  while IFS= read -r module; do
    [[ -z "$module" ]] && continue
    names+=("$(module_name_from_token "$module")")
  done <<< "$paths"

  printf '%s\n' "${names[*]}"
}

selection_is_all_modules() {
  local selected_csv="$1"
  selected_csv="$(normalize_csv_to_commas "$selected_csv")"
  [[ "$selected_csv" == "all" ]]
}

validate_selected_modules() {
  local selected_csv="$1"
  local token name metadata selectable maturity limitations missing=0

  selected_csv="$(normalize_csv_to_commas "$selected_csv")"

  if [[ -z "$selected_csv" ]]; then
    echo "Aucun module sélectionné." >&2
    return 1
  fi

  if selection_is_all_modules "$selected_csv"; then
    if [[ -z "$(modules_all_names)" ]]; then
      echo "Aucun module disponible." >&2
      return 1
    fi
    return 0
  fi

  IFS=',' read -r -a _selected_modules <<< "$selected_csv"
  for token in "${_selected_modules[@]}"; do
    [[ -z "$token" ]] && continue
    if ! name="$(module_name_from_token "$token")"; then
      echo "Module inconnu ou indisponible: $token" >&2
      missing=1
      continue
    fi
    if ! module_exists "$name"; then
      echo "Module inconnu ou indisponible: $name" >&2
      missing=1
    elif ! module_is_selectable "$name"; then
      metadata="$(module_selection_metadata "$name" || true)"
      IFS='|' read -r selectable maturity limitations <<< "$metadata"
      printf 'Module non sélectionnable: %s (maturité: %s). %s\n' \
        "$name" "${maturity:-inconnue}" "${limitations:-Consultez le catalogue des modules.}" >&2
      missing=1
    fi
  done

  (( missing == 0 ))
}

selected_modules_to_runner_args() {
  local selected_csv="$1"
  local token name
  local modules=()

  selected_csv="$(normalize_csv_to_commas "$selected_csv")"

  validate_selected_modules "$selected_csv" || return 1

  if selection_is_all_modules "$selected_csv"; then
    modules_all_names
    return $?
  fi

  IFS=',' read -r -a _selected_modules <<< "$selected_csv"

  for token in "${_selected_modules[@]}"; do
    [[ -z "$token" ]] && continue
    name="$(module_name_from_token "$token")"
    modules+=("$name")
  done

  printf '%s\n' "${modules[*]}"
}

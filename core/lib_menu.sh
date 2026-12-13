#!/usr/bin/env bash
# core/lib_menu.sh
# @version 0.1.1
set -Eeuo pipefail

_has() { command -v "$1" >/dev/null 2>&1; }
_is_x11() { [[ -n "${DISPLAY:-}" ]]; }
use_zenity() { _has zenity && _is_x11; }
use_whiptail() { _has whiptail; }
use_fzf() { _has fzf; }

_ui_read_required() {
  local answer
  IFS= read -r -p "$1 " answer || return 1
  [[ -n "$answer" ]] || return 1
  printf '%s\n' "$answer"
}

ui_pick_profile() {
  if use_zenity; then
    zenity --list --title="Profil d'audit" --column="Profil" fast full stealth
  elif use_whiptail; then
    local choice
    choice=$(whiptail --title "Profil d'audit" --menu "Choisir un profil" 15 60 3 \
      "fast" "Rapide" "full" "Complet" "stealth" "Discret" 3>&1 1>&2 2>&3) || return 1
    echo "$choice"
  elif use_fzf; then
    printf "fast\nfull\nstealth\n" | fzf --prompt="Profil> " --height=10
  else
    _ui_read_required "Profil (fast, full ou stealth, entrée vide pour annuler) :"
  fi
}

ui_enter_targets() {
  if use_zenity; then
    zenity --entry --title="Cibles autorisées" --text="Adresses IPv4 ou plages CIDR séparées par des virgules"
  elif use_whiptail; then
    local t
    t=$(whiptail --inputbox "IPv4 ou CIDR autorisés, séparés par des virgules" 10 70 3>&1 1>&2 2>&3) || return 1
    echo "$t"
  else
    _ui_read_required "IPv4 ou CIDR autorisés, séparés par des virgules :"
  fi
}

ui_pick_categories() {
  local list m
  local -a items=()
  list="$(discover_modules_sorted | sed 's#^modules/##')" || return 1
  [[ -n "$list" ]] || return 1
  if use_whiptail; then
    while IFS= read -r m; do
      items+=("$m" "" OFF)
    done <<< "$list"
    local out
    out=$(whiptail --checklist "Catégories d'audit" 20 80 10 "${items[@]}" 3>&1 1>&2 2>&3) || return 1
    # espaces -> virgules
    echo "$out" | tr -d '"' | tr ' ' ','
  elif use_zenity; then
    while IFS= read -r m; do
      items+=(FALSE "$m")
    done <<< "$list"
    zenity --list --checklist --title="Contrôles autorisés" --separator=, \
      --column="Choix" --column="Module" "${items[@]}"
  else
    printf 'Contrôles disponibles\n%s\n' "$list" >&2
    _ui_read_required "Modules séparés par des virgules (all pour tous) :"
  fi
}

ui_confirm_opts() {
  if use_whiptail; then
    local out
    out=$(whiptail --checklist "Options" 15 70 5 \
      "no-udp" "Désactiver UDP" OFF \
      "no-zeek" "Désactiver Zeek" ON \
      "no-suricata" "Désactiver Suricata" ON 3>&1 1>&2 2>&3) || return 1
    echo "$out" | tr -d '"' | tr ' ' ','
  else
    local answer
    answer="$(_ui_read_required 'Désactiver UDP (oui/non) ?')" || return 1
    case "$answer" in
      oui) printf 'no-udp,no-zeek,no-suricata\n' ;;
      non) printf 'no-zeek,no-suricata\n' ;;
      *) return 1 ;;
    esac
  fi
}

ui_confirm_plan() {
  local answer
  IFS= read -r -p "Confirmez-vous être autorisé à lancer ces contrôles sur ce périmètre ? Tapez OUI pour continuer : " answer || return 1
  [[ "$answer" == OUI ]]
}

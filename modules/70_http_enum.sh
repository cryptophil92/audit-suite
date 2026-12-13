#!/usr/bin/env bash
# modules/70_http_enum.sh
# @version 0.2.0
# shellcheck disable=SC2034,SC2153,SC2154
set -Eeuo pipefail

# shellcheck source=../core/lib_network.sh
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/core/lib_network.sh"
MOD_ID="70_http_enum"
MOD_NAME="HTTP enum"
MOD_PRIO=70
MOD_REQUIRES=( "whatweb" "nmap" )
MOD_TIMEOUT=7200
MOD_TAGS=("http" "web")
MOD_MATURITY="experimental"
MOD_CAPABILITIES=("http_port_detection" "web_fingerprinting")
MOD_INTRUSIVENESS="moderate"
MOD_PRIVILEGES=("standard_user")
MOD_SELECTABLE=1
MOD_LIMITATIONS="Empreinte WhatWeb sur les services 80/443 du périmètre, sans redirection ; couverture réduite des sites redirigés et des hôtes virtuels."

mod_pre(){ return 0; }
mod_run(){
  local out="$RUN_DIR/$MOD_ID"
  local http_targets scan_output checked_urls
  local -a targets=()

  mkdir -p "$out"
  network_targets targets || return 2
  http_targets="$out/http_targets.txt"

  scan_output="$(nmap -n -Pn -p 80,443 --open -oG - "${targets[@]}")" || return $?
  checked_urls="$(printf '%s\n' "$scan_output" | network_http_targets "${targets[*]}")" || return $?
  : > "$http_targets"
  : > "$out/whatweb.txt"
  if [[ -z "$checked_urls" ]]; then
    emit INFO "$MOD_ID" "Aucun service HTTP/HTTPS ouvert dans le périmètre."
    return 0
  fi
  printf '%s\n' "$checked_urls" > "$http_targets"
  # Use the validated in-memory snapshot, not a mutable target file.
  # No redirect is followed, including same-host HTTP and meta refresh redirects.
  printf '%s\n' "$checked_urls" |
    whatweb --color=never --aggression=1 --follow-redirect=never --max-redirects=0 -v -i /dev/stdin |
    tee "$out/whatweb.txt"
}
mod_post(){ return 0; }

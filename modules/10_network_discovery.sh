#!/usr/bin/env bash
# modules/10_network_discovery.sh
# @version 0.2.2
# shellcheck disable=SC2034,SC2153,SC2154
set -Eeuo pipefail

# shellcheck source=../core/lib_network.sh
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/core/lib_network.sh"
MOD_ID="10_network_discovery"
MOD_NAME="Découverte réseau"
MOD_PRIO=10
MOD_REQUIRES=( "nmap" )
MOD_TIMEOUT=1200
MOD_TAGS=("network" "discovery")
MOD_MATURITY="experimental"
MOD_CAPABILITIES=("host_discovery")
MOD_INTRUSIVENESS="low"
MOD_PRIVILEGES=("standard_user")
MOD_SELECTABLE=1
MOD_LIMITATIONS="Découverte Nmap uniquement ; un hôte silencieux ou filtré peut ne pas être observé."

mod_pre(){ return 0; }
mod_run(){
  local out="$RUN_DIR/$MOD_ID"
  local -a targets=()

  mkdir -p "$out"
  network_targets targets || return 2

  emit INFO "$MOD_ID" "Ping sweep / ARP / Top hosts"
  # Ping sweep de base via nmap (fallback si arp-scan indisponible)
  nmap -n -sn -oA "$out/pingsweep" "${targets[@]}"
}
mod_post(){ return 0; }

#!/usr/bin/env bash
# Validate network destinations at the module boundary.
set -Eeuo pipefail
# shellcheck source=lib_validate.sh
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib_validate.sh"

network_targets() {
  local -n destination_array="$1"
  local normalized
  normalized="$(validate_targets "${TARGETS:-}" "${ALLOW_PUBLIC:-0}")" || return 2
  IFS=' ' read -r -a destination_array <<< "$normalized"
}

# Call only with a validated IPv4/CIDR scope. Public permission never widens it.
_network_ipv4_in_scope() {
  local ip="$1" scope="$2" target prefix ip_int start end
  local -a ranges=()
  _is_ipv4 "$ip" || return 1
  ip_int="$(_ipv4_to_int "$ip")"
  IFS=' ' read -r -a ranges <<< "$scope"
  for target in "${ranges[@]}"; do
    prefix=32
    [[ "$target" != */* ]] || prefix="${target#*/}"
    read -r start end < <(_cidr_bounds "${target%/*}" "$prefix")
    if (( ip_int >= start && ip_int <= end )); then
      return 0
    fi
  done
  return 1
}

# Nmap grepable output is data, never a second source of authorization.
# Buffer the entire validated batch: an invalid later row must cancel all probes.
network_http_targets() {
  local scope line ip field entry port state protocol rest url
  local -a fields=() entries=() urls=()
  local -A seen=()
  scope="$(validate_targets "$1" "${ALLOW_PUBLIC:-0}")" || return 2
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -n "$line" && "$line" != \#* ]] || continue
    if [[ ! "$line" =~ ^Host:\ ([^[:space:]]+)\  ]]; then
      printf 'Sortie Nmap HTTP invalide : ligne inattendue.\n' >&2
      return 2
    fi
    ip="${BASH_REMATCH[1]}"
    if ! _network_ipv4_in_scope "$ip" "$scope"; then
      printf 'Destination Nmap HTTP refusée : IPv4 invalide ou hors périmètre.\n' >&2
      return 2
    fi
    IFS=$'\t' read -r -a fields <<< "$line"
    for field in "${fields[@]:1}"; do
      [[ "$field" == 'Ports: '* ]] || continue
      IFS=',' read -r -a entries <<< "${field#Ports: }"
      for entry in "${entries[@]}"; do
        # Only the first three slash-separated fields determine the endpoint.
        entry="${entry#"${entry%%[![:space:]]*}"}"
        IFS=/ read -r port state protocol rest <<< "$entry"
        [[ "$state" == open && "$protocol" == tcp ]] || continue
        case "$port" in
          80) url="http://$ip:80/" ;;
          443) url="https://$ip:443/" ;;
          *) continue ;;
        esac
        if [[ -z "${seen[$url]:-}" ]]; then
          seen["$url"]=1
          urls+=("$url")
        fi
      done
    done
  done
  (( ${#urls[@]} == 0 )) || printf '%s\n' "${urls[@]}"
  return 0
}

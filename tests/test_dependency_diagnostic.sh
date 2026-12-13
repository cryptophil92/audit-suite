#!/usr/bin/env bash
# No package manager, network or system install in this diagnostic.
set -Eeuo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
bash_path="$(command -v bash)"
for name in dirname timeout tar gzip; do
  ln -s "$(command -v "$name")" "$work/$name"
done
diagnose() {
  PATH="$work" "$bash_path" "$root/bin/check_deps.sh" "$@"
}
if diagnose --install <<< n >"$work/refusal" 2>&1; then
  echo 'Missing core dependency accepted after refusal' >&2
  exit 1
fi
grep -Fq '[ARRÊT]' "$work/refusal"
if grep -Fq '[SOCLE]' "$work/refusal"; then exit 1; fi
ln -s "$(command -v jq)" "$work/jq"
if diagnose >"$work/unverified" 2>&1; then
  echo 'Version check skipped without Python' >&2
  exit 1
fi
grep -Fq '[ARRÊT]' "$work/unverified"
printf '#!/bin/sh\nexit 1\n' >"$work/python3"
chmod 700 "$work/python3"
if diagnose >"$work/baseline" 2>&1; then
  echo 'Failed version check ignored' >&2
  exit 1
fi
printf '#!/bin/sh\nexit 0\n' >"$work/python3"
diagnose >"$work/present" 2>&1
grep -Fq '[SOCLE]' "$work/present"
grep -Fq 'nmap absent' "$work/present"
if grep -Eq 'snmpwalk|zeek|suricata' "$work/present"; then
  echo 'Inactive dependency included' >&2
  exit 1
fi
echo '[OK] isolated dependency diagnostic'

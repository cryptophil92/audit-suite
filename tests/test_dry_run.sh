#!/usr/bin/env bash
# tests/test_dry_run.sh
# Tests pour audit.sh --dry-run et --list-modules
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
tmp_root="$(mktemp -d)"
trap 'rm -rf -- "$tmp_root"' EXIT
cp -R "$REPO_DIR"/{audit.sh,core,etc,schemas,modules,VERSION} "$tmp_root/"
cd "$tmp_root"

list_output="$(bash audit.sh --list-modules)"
printf '%s\n' "$list_output" | grep -q '10_network_discovery.sh'
printf '%s\n' "$list_output" | grep -q '20_portscan_nmap.sh'
if printf '%s\n' "$list_output" | grep -Eq '50_snmp_enum|80_zeek|81_suricata|90_report_pack'; then
  echo 'non-selectable module exposed by --list-modules' >&2
  exit 1
fi

plan_output="$(bash audit.sh \
  --dry-run \
  --profile fast \
  --targets 192.168.1.0/24 \
  --categories 10_network_discovery.sh \
  --run-id AUDIT_TEST_LOCAL \
  --no-zeek \
  --no-suricata)"

printf '%s\n' "$plan_output" | grep -q 'AUDIT-SUITE dry run'
printf '%s\n' "$plan_output" | grep -q 'Run ID: AUDIT_TEST_LOCAL'
printf '%s\n' "$plan_output" | grep -q 'Profile: fast'
printf '%s\n' "$plan_output" | grep -q 'Targets: 192.168.1.0/24'
printf '%s\n' "$plan_output" | grep -q 'Categories: 10_network_discovery.sh'
printf '%s\n' "$plan_output" | grep -q 'Selected modules: 10_network_discovery.sh'
printf '%s\n' "$plan_output" | grep -q 'no_zeek: 1'
printf '%s\n' "$plan_output" | grep -q 'no_suricata: 1'

all_plan_output="$(bash audit.sh \
  --dry-run \
  --profile fast \
  --targets 192.168.1.0/24 \
  --categories all \
  --run-id AUDIT_TEST_ALL \
  --no-zeek \
  --no-suricata)"

printf '%s\n' "$all_plan_output" | grep -q 'Run ID: AUDIT_TEST_ALL'
printf '%s\n' "$all_plan_output" | grep -q 'Categories: all'
printf '%s\n' "$all_plan_output" | grep -q 'Selected modules: .*10_network_discovery.sh'
printf '%s\n' "$all_plan_output" | grep -q 'Selected modules: .*20_portscan_nmap.sh'

if bash audit.sh \
  --dry-run \
  --profile fast \
  --targets 192.168.1.0/24 \
  --categories does_not_exist.sh >invalid.out 2>invalid.err; then
  echo 'invalid module accepted by dry-run' >&2
  exit 1
fi

grep -q 'Module inconnu ou indisponible: does_not_exist.sh' invalid.err

multi="$(bash audit.sh --dry-run --targets '127.0.0.1, 127.0.0.2' --categories 10_network_discovery.sh)"
grep -Fq 'Cibles (2) · 127.0.0.1, 127.0.0.2' <<< "$multi"
[[ ! -e output && ! -e logs && ! -e tmp && ! -e history ]]
mkdir -p output/AUDIT_TEST_LOCAL
if bash audit.sh --dry-run --targets 127.0.0.1 --categories 10_network_discovery.sh \
    --run-id AUDIT_TEST_LOCAL >/dev/null 2>&1; then
  echo 'existing run id accepted' >&2
  exit 1
fi

printf '[OK] dry-run tests passed\n'

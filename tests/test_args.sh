#!/usr/bin/env bash
# tests/test_args.sh
# Tests pour core/lib_args.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

# shellcheck source=../core/lib_args.sh
source "core/lib_args.sh"

parse_audit_args \
  --profile fast \
  --targets 192.168.1.0/24 \
  --categories 10_network_discovery.sh,20_portscan_nmap.sh \
  --run-id AUDIT_TEST_LOCAL \
  --no-zeek \
  --no-suricata

[[ "$AUDIT_ARG_PROFILE" == "fast" ]]
[[ "$AUDIT_ARG_TARGETS" == "192.168.1.0/24" ]]
[[ "$AUDIT_ARG_CATEGORIES" == "10_network_discovery.sh,20_portscan_nmap.sh" ]]
[[ "$AUDIT_ARG_RUN_ID" == "AUDIT_TEST_LOCAL" ]]
[[ "$AUDIT_ARG_OPTS" == "no-zeek,no-suricata" ]]
[[ "$AUDIT_ARG_ALLOW_PUBLIC" == "0" ]]
[[ "$AUDIT_ARG_DRY_RUN" == "0" ]]
[[ "$AUDIT_ARG_LIST_MODULES" == "0" ]]
[[ "$AUDIT_ARG_HELP" == "0" ]]
[[ "$AUDIT_ARG_VERSION" == "0" ]]
[[ "$AUDIT_ARG_CONFIRMED" == "0" ]]

parse_audit_args \
  --profile=stealth \
  --targets=10.0.0.0/24 \
  --categories=70_http_enum.sh \
  --run-id=AUDIT_TEST_2 \
  --no-udp \
  --allow-public \
  --confirm-authorized \
  --dry-run \
  --list-modules

[[ "$AUDIT_ARG_PROFILE" == "stealth" ]]
[[ "$AUDIT_ARG_TARGETS" == "10.0.0.0/24" ]]
[[ "$AUDIT_ARG_CATEGORIES" == "70_http_enum.sh" ]]
[[ "$AUDIT_ARG_RUN_ID" == "AUDIT_TEST_2" ]]
[[ "$AUDIT_ARG_OPTS" == "no-udp" ]]
[[ "$AUDIT_ARG_ALLOW_PUBLIC" == "1" ]]
[[ "$AUDIT_ARG_CONFIRMED" == "1" ]]
[[ "$AUDIT_ARG_DRY_RUN" == "1" ]]
[[ "$AUDIT_ARG_LIST_MODULES" == "1" ]]

parse_audit_args --help
[[ "$AUDIT_ARG_HELP" == "1" ]]
[[ "$AUDIT_ARG_CONFIRMED" == "0" ]]

parse_audit_args --version
[[ "$AUDIT_ARG_VERSION" == "1" ]]

[[ "$(normalize_csv_to_commas 'a b,c
 d')" == "a,b,c,d" ]]
validate_run_id 'AUDIT_20260701T120000Z'
validate_run_id 'AUDIT.TEST:LOCAL-1'
long_name="$(printf '%0128d' 1)"
validate_run_id "$long_name"
for invalid_name in _DEMO .demo :demo -demo "${long_name}1" 'é' 'aé'; do
  if parse_audit_args --run-id "$invalid_name" >/dev/null 2>&1; then
    printf 'invalid run id accepted: %s\n' "$invalid_name" >&2
    exit 1
  fi
done

if parse_audit_args --profile invalid >/dev/null 2>&1; then
  echo 'invalid profile accepted' >&2
  exit 1
fi

if parse_audit_args --targets >/dev/null 2>&1; then
  echo 'missing targets value accepted' >&2
  exit 1
fi

if parse_audit_args --run-id '../../bad' >/dev/null 2>&1; then
  echo 'unsafe run-id accepted' >&2
  exit 1
fi

if parse_audit_args --unknown >/dev/null 2>&1; then
  echo 'unknown option accepted' >&2
  exit 1
fi

printf '[OK] args tests passed\n'

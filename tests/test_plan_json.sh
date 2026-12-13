#!/usr/bin/env bash
# tests/test_plan_json.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
tmp_root="$(mktemp -d)"
trap 'rm -rf -- "$tmp_root"' EXIT
cp -R "$REPO_DIR"/{core,etc,schemas,modules} "$tmp_root/"
mkdir "$tmp_root/bin"
cp "$REPO_DIR/bin/plan_json.sh" "$tmp_root/bin/"
cd "$tmp_root"

run_id="PLAN_JSON_TEST"

plan_json="$(bash bin/plan_json.sh \
  --profile fast \
  --targets 192.168.1.0/24 \
  --categories all \
  --run-id "$run_id" \
  --no-zeek \
  --no-suricata)"

printf '%s\n' "$plan_json" | jq -e '.kind == "audit-suite.plan"' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.schema_version == "1.0.0"' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.run_id == "PLAN_JSON_TEST"' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.profile == "fast"' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.targets == ["192.168.1.0/24"]' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.categories == "all"' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.selected_modules | index("10_network_discovery.sh")' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.selected_modules | index("20_portscan_nmap.sh")' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.options.no_zeek == true' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.options.no_suricata == true' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.paths.output == "output/PLAN_JSON_TEST"' >/dev/null
printf '%s\n' "$plan_json" | jq -e '.paths.logs == "logs/PLAN_JSON_TEST"' >/dev/null

for targets in '127.0.0.1,127.0.0.2' '127.0.0.1, 127.0.0.2' '127.0.0.1 127.0.0.2'; do
  bash bin/plan_json.sh --targets "$targets" --categories 10_network_discovery.sh |
    jq -e '.targets == ["127.0.0.1", "127.0.0.2"]' >/dev/null
done
bash bin/plan_json.sh --targets '127.0.0.1,127.0.0.2, 127.0.0.3' --categories 10_network_discovery.sh |
  jq -e '.targets == ["127.0.0.1", "127.0.0.2", "127.0.0.3"]' >/dev/null
if bash bin/plan_json.sh --targets '  ' --categories all >/dev/null 2>&1 ||
    bash bin/plan_json.sh --targets 127.0.0.1 >/dev/null 2>&1; then
  echo 'incomplete plan accepted' >&2
  exit 1
fi
[[ ! -e output && ! -e logs && ! -e tmp && ! -e history ]]

printf '[OK] JSON plan tests passed\n'

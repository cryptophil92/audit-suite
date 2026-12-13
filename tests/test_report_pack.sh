#!/usr/bin/env bash
# tests/test_report_pack.sh
# Tests pour core/lib_report_pack.sh et bin/report_pack.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_DIR"

# shellcheck source=../core/lib_report_pack.sh
source "core/lib_report_pack.sh"

TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

run_id="AUDIT_PACK_TEST"
run_dir="$TMP_ROOT/output/$run_id"
logs_dir="$TMP_ROOT/logs/$run_id"
manifest_path="$run_dir/manifest.json"
report_path="$run_dir/report.html"
pack_path="$run_dir/${run_id}_PRIVATE_report_pack.tar.gz"
extract_dir="$TMP_ROOT/extract"

mkdir -p "$run_dir/module_a" "$run_dir/module_b" "$logs_dir" "$extract_dir"

cat > "$manifest_path" <<JSON
{
  "schema_version": "1.0.0",
  "kind": "audit-suite.manifest",
  "run_id": "$run_id",
  "created_at": "2026-07-01T00:00:00+00:00",
  "profile": "fast",
  "targets": ["192.168.1.0/24"],
  "paths": {
    "output": "$run_dir",
    "logs": "$logs_dir",
    "manifest": "$manifest_path"
  },
  "summary": {
    "module_count": 2,
    "success_count": 2,
    "failed_count": 0,
    "skipped_count": 0,
    "total_duration_seconds": 1,
    "status": "success"
  },
  "modules": [
    {"id": "module_a", "status": "success", "output_path": "$run_dir/module_a"},
    {"id": "module_b", "status": "success", "output_path": "$run_dir/module_b"},
    {"id": "skipped", "status": "skipped", "output_path": "$run_dir/skipped"},
    {"id": "outside", "status": "success", "output_path": "$TMP_ROOT/outside"},
    {"id": "linked", "status": "success", "output_path": "$run_dir/linked"}
  ]
}
JSON

cat > "$report_path" <<'HTML'
<!doctype html>
<html><body>Report</body></html>
HTML

printf 'module output A\n' > "$run_dir/module_a/result.txt"
printf 'module output B\n' > "$run_dir/module_b/result.txt"
printf 'combined log\n' > "$logs_dir/combined.log"
printf 'should be excluded\n' > "$run_dir/old_report_pack.tar.gz"
printf 'shareable copy\n' > "$run_dir/report-shareable.html"
printf 'technical copy\n' > "$run_dir/report-technical.html"
mkdir -p "$run_dir/tmp" "$run_dir/temp"
printf 'tmp file\n' > "$run_dir/tmp/file.txt"
printf 'temp file\n' > "$run_dir/temp/file.txt"

mkdir -p "$run_dir/other" "$run_dir/skipped" "$run_dir/outside" "$TMP_ROOT/outside"
for foreign in other/result.txt skipped/result.txt outside/result.txt module_b/perso.json module_a/.env; do
  printf 'foreign data\n' > "$run_dir/$foreign"
done
printf 'foreign log\n' > "$logs_dir/other.log"
printf 'unrelated\n' > "$TMP_ROOT/outside/result.txt"
if [[ "$OSTYPE" == linux* || "$OSTYPE" == darwin* ]]; then
  ln -s "$TMP_ROOT/outside" "$run_dir/linked"
fi

[[ "$(report_pack_default_output_path "$manifest_path")" == "$pack_path" ]]
bash bin/report_pack.sh --list "$manifest_path" > "$TMP_ROOT/preview.txt"
grep -q 'Archive privée' "$TMP_ROOT/preview.txt"
[[ ! -e "$pack_path" ]]
report_pack_build "$manifest_path" >/dev/null

[[ -f "$pack_path" ]]
tar -tzf "$pack_path" > "$TMP_ROOT/list.txt"

grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/manifest.json" "$TMP_ROOT/list.txt"
grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/report.html" "$TMP_ROOT/list.txt"
grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/README.txt" "$TMP_ROOT/list.txt"
grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/PACK_CONTENTS.txt" "$TMP_ROOT/list.txt"
grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/logs/combined.log" "$TMP_ROOT/list.txt"
grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/results/module_a/result.txt" "$TMP_ROOT/list.txt"
grep -q "AUDIT_SUITE_REPORT_PACK_${run_id}/results/module_b/result.txt" "$TMP_ROOT/list.txt"

if grep -q 'tmp/file.txt' "$TMP_ROOT/list.txt"; then
  echo 'tmp directory leaked into report pack' >&2
  exit 1
fi

if grep -q 'temp/file.txt' "$TMP_ROOT/list.txt"; then
  echo 'temp directory leaked into report pack' >&2
  exit 1
fi

if grep -q 'old_report_pack.tar.gz' "$TMP_ROOT/list.txt"; then
  echo 'old report pack leaked into report pack' >&2
  exit 1
fi

if grep -q 'report-shareable.html' "$TMP_ROOT/list.txt"; then
  echo 'shareable report leaked into private report pack results' >&2
  exit 1
fi

if grep -q 'report-technical.html' "$TMP_ROOT/list.txt"; then
  echo 'technical report leaked into private report pack results' >&2
  exit 1
fi

tar -xzf "$pack_path" -C "$extract_dir"
[[ -f "$extract_dir/AUDIT_SUITE_REPORT_PACK_${run_id}/manifest.json" ]]
[[ -f "$extract_dir/AUDIT_SUITE_REPORT_PACK_${run_id}/PACK_CONTENTS.txt" ]]

package="$extract_dir/AUDIT_SUITE_REPORT_PACK_${run_id}"
grep -q 'Archive privée' "$package/README.txt"
tail -n +4 "$TMP_ROOT/preview.txt" | diff -u "$package/PACK_CONTENTS.txt" -
cat > "$TMP_ROOT/expected.txt" <<'LIST'
PACK_CONTENTS.txt
README.txt
logs/combined.log
manifest.json
report.html
results/module_a/result.txt
results/module_b/result.txt
LIST
(cd "$package" && find . ! -type d -print | sed 's|^\./||' | LC_ALL=C sort) | diff -u "$TMP_ROOT/expected.txt" -
while IFS=$'\t' read -r bytes name; do
  [[ "$bytes" -eq "$(wc -c < "$package/$name")" ]]
done < "$package/PACK_CONTENTS.txt"

# Un manifeste qui sort du périmètre ne doit pas faire inclure des pièces externes.
jq --arg foreign "$TMP_ROOT/outside" '.paths.output = $foreign | .paths.logs = $foreign' \
  "$manifest_path" > "$run_dir/foreign.json"
report_pack_list "$run_dir/foreign.json" > "$TMP_ROOT/limited.txt"
[[ "$(tail -n +4 "$TMP_ROOT/limited.txt" | cut -f2)" == manifest.json ]]

# Seules les preuves référencées dans des répertoires déclarés sont admises.
jq --arg root "$run_dir" --arg id "$run_id" '
  .run_id = $id | .paths.output = $root
  | .modules = [.findings[] | .source.module as $name
                | {id: $name, output_path: ($root + "/" + $name), status: "success"}]
' tests/fixtures/findings/manifest-1.2.0.json > "$run_dir/evidence.json"
mkdir -p "$run_dir/30_vuln_nmap_nse" "$run_dir/40_service_enum"
printf 'proof\n' > "$run_dir/30_vuln_nmap_nse/synthetic-tls-check.json"
printf 'unrelated\n' > "$run_dir/30_vuln_nmap_nse/unreferenced.json"
if [[ "$OSTYPE" == linux* || "$OSTYPE" == darwin* ]]; then
  ln -s "$TMP_ROOT/outside/result.txt" "$run_dir/40_service_enum/synthetic-banner.json"
fi
report_pack_list "$run_dir/evidence.json" > "$TMP_ROOT/evidence-preview.txt"
grep -q 'results/30_vuln_nmap_nse/synthetic-tls-check.json' "$TMP_ROOT/evidence-preview.txt"
if grep -Eq 'synthetic-banner|unreferenced' "$TMP_ROOT/evidence-preview.txt"; then
  echo 'Unexpected evidence file in preview' >&2
  exit 1
fi

# Conserver l’archive précédente même en cas d’erreur de compression.
cp "$pack_path" "$TMP_ROOT/original.tar.gz"
mkdir -p "$TMP_ROOT/bin"
printf '#!/usr/bin/env bash\nexit 1\n' > "$TMP_ROOT/bin/tar"
chmod +x "$TMP_ROOT/bin/tar"
if PATH="$TMP_ROOT/bin:$PATH" report_pack_build "$manifest_path" "$pack_path"; then
  echo 'Unexpected success after compression failure' >&2
  exit 1
fi
cmp "$TMP_ROOT/original.tar.gz" "$pack_path"

bash bin/report_pack.sh "$manifest_path" "$run_dir/cli_pack.tar.gz" >/dev/null
[[ -f "$run_dir/cli_pack.tar.gz" ]]

printf '[OK] report pack tests passed\n'

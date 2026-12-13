#!/usr/bin/env bash
# Check the full proposed history. A later deletion cannot retract a published blob.
set -Eeuo pipefail
umask 077
export GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1
if (( $# < 1 || $# > 2 )); then
  printf 'Usage: %s <base-commit> [head-commit]\n' "${0##*/}" >&2
  exit 64
fi
invalid() {
  printf 'Runtime artifact guard: cannot verify complete commit range.\n' >&2
  exit 65
}
base="$(git rev-parse --verify --quiet --end-of-options "$1^{commit}")" || invalid
head="$(git rev-parse --verify --quiet --end-of-options "${2:-HEAD}^{commit}")" || invalid
[[ "$(git rev-parse --is-shallow-repository)" == false ]] || invalid
git merge-base --is-ancestor "$base" "$head" || invalid

# NUL records preserve spaces and line breaks. Do not pipe git through a process
# substitution: a failed read must never become an empty successful result.
changes="$(mktemp)"
trap 'rm -f -- "$changes"' EXIT
git log --no-ext-diff --no-renames --format= --name-only -z --root \
  --diff-merges=first-parent --diff-filter=AMT "$base..$head" -- >"$changes" || invalid
git diff --no-ext-diff --no-renames --name-only -z --diff-filter=AMT \
  "$base" "$head" -- >>"$changes" || invalid

declare -A affected=()
while IFS= read -r -d '' path; do
  path="${path,,}"
  case "/$path/" in
    */output/*) affected[output]=1 ;;
    */logs/*) affected[logs]=1 ;;
    */tmp/*) affected[tmp]=1 ;;
    */history/*) affected[history]=1 ;;
    */.env/|*/manifest.json/|*/combined.log/|*/findings.json/|*/runs.jsonl/|*/report.html/|*/report-shareable.html/|*/report-technical.html/|*_report_pack.tar.gz/)
      affected[private]=1 ;;
  esac
done <"$changes"
if (( ${#affected[@]} == 0 )); then
  printf 'Runtime artifact guard: no new or modified tracked runtime artifacts.\n'
  exit 0
fi
printf 'Runtime artifact guard: refused runtime data in the proposed history.\nAffected categories:' >&2
for category in output logs tmp history private; do
  if [[ -n "${affected[$category]:-}" ]]; then
    printf ' %s/' "$category" >&2
  fi
done
printf '\nFile names intentionally omitted. Review all proposed commits privately before publishing.\n' >&2
exit 2

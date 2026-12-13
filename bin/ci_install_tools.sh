#!/usr/bin/env bash
# Install reviewed tools in a private prefix; no sudo or system package changes.
set -Eeuo pipefail
umask 077
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
# Read the lock file as data, including on a runner with installation rights.
read_pins() {
  local line key value
  local -A seen=()
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" || "$line" == '#'* ]] && continue
    [[ "$line" =~ ^([A-Z][A-Z0-9_]+)=([0-9a-f.]+)$ ]] || return 1
    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    [[ ! -v "seen[$key]" ]] || return 1
    case "$key" in
      *_VERSION) [[ "$value" =~ ^[0-9]+[.][0-9]+([.][0-9]+)?$ ]] || return 1 ;;
      *_SHA256) [[ "$value" =~ ^[0-9a-f]{64}$ ]] || return 1 ;;
      *) return 1 ;;
    esac
    seen["$key"]=1
    printf -v "$key" '%s' "$value"
  done <"$REPO_DIR/etc/toolchain.env"
  local required
  for required in PYTHON EXPAT NODE JQ SHELLCHECK NMAP RUBY RESOLV ADDRESSABLE PUBLIC_SUFFIX WHATWEB; do
    [[ -v "seen[${required}_VERSION]" ]] || return 1
  done
  for required in PYTHON_SOURCE EXPAT_SOURCE NODE_LINUX_X64 JQ_LINUX_AMD64 SHELLCHECK_LINUX_AMD64 NMAP_SOURCE RUBY_SOURCE ADDRESSABLE_GEM PUBLIC_SUFFIX_GEM WHATWEB_SOURCE; do
    [[ -v "seen[${required}_SHA256]" ]] || return 1
  done
}
read_pins || { echo 'Invalid or incomplete toolchain.env' >&2; exit 2; }
input_cache="${AUDIT_SUITE_INPUT_CACHE:-}"
if [[ -n "$input_cache" && ( "$input_cache" != /* || ! -d "$input_cache" || -L "$input_cache" ) ]]; then
  echo 'Expected an absolute local directory for AUDIT_SUITE_INPUT_CACHE.' >&2
  exit 2
fi

network_tools=0
case "${1:-}" in
  "") ;;
  --network-tools) network_tools=1 ;;
  *) printf 'Usage: %s [--network-tools]\n' "$0" >&2; exit 2 ;;
esac
[[ $# -le 1 ]] || exit 2
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || {
  printf 'This installer requires Linux x86_64.\n' >&2; exit 2;
}
if (( network_tools )); then
  if ! printf '#include <yaml.h>\n' | "${CC:-cc}" -x c -E - >/dev/null; then
    printf 'RubyGems requires the libyaml development headers (libyaml-dev).\n' >&2
    exit 2
  fi
fi
tool_root="${AUDIT_SUITE_TOOLCHAIN_DIR:-${RUNNER_TEMP:?Set RUNNER_TEMP or AUDIT_SUITE_TOOLCHAIN_DIR}/audit-suite-toolchain}"
[[ "$tool_root" == /* && "$tool_root" != / ]] || exit 2
mkdir -p -- "$tool_root"
tool_root="$(cd -- "$tool_root" && pwd -P)"
[[ "$tool_root" != / ]] || exit 2
build_root="$(mktemp -d)"
trap 'rm -rf -- "$build_root"' EXIT
jobs="${AUDIT_SUITE_BUILD_JOBS:-2}"
[[ "$jobs" =~ ^[1-8]$ ]] || exit 2
install -d -m 0700 "$tool_root/bin"
cd "$build_root"

fetch_verified() {
  local url="$1" checksum="$2" filename="$3"
  [[ "$checksum" =~ ^[a-f0-9]{64}$ ]] || return 1
  if [[ -n "$input_cache" ]]; then
    if [[ ! -f "$input_cache/$filename" || -L "$input_cache/$filename" ]]; then
      printf 'Missing or invalid cached input: %s\n' "$filename" >&2
      return 1
    fi
    cp -- "$input_cache/$filename" "$filename"
  else
    curl -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
      --tlsv1.2 --connect-timeout 15 --max-time 300 --retry 2 "$url" --output "$filename"
  fi
  printf '%s  %s\n' "$checksum" "$filename" | sha256sum --check --strict
}
fetch_verified "https://github.com/libexpat/libexpat/releases/download/R_${EXPAT_VERSION//./_}/expat-$EXPAT_VERSION.tar.xz" "$EXPAT_SOURCE_SHA256" expat.tar.xz
fetch_verified "https://www.python.org/ftp/python/$PYTHON_VERSION/Python-$PYTHON_VERSION.tar.xz" "$PYTHON_SOURCE_SHA256" python.tar.xz
fetch_verified "https://nodejs.org/dist/v$NODE_VERSION/node-v$NODE_VERSION-linux-x64.tar.xz" "$NODE_LINUX_X64_SHA256" node.tar.xz
fetch_verified "https://github.com/jqlang/jq/releases/download/jq-$JQ_VERSION/jq-linux-amd64" "$JQ_LINUX_AMD64_SHA256" jq
fetch_verified "https://github.com/koalaman/shellcheck/releases/download/v$SHELLCHECK_VERSION/shellcheck-v$SHELLCHECK_VERSION.linux.x86_64.tar.xz" "$SHELLCHECK_LINUX_AMD64_SHA256" shellcheck.tar.xz

tar -xJf expat.tar.xz
(
  cd "expat-$EXPAT_VERSION"
  ./configure --prefix="$tool_root/expat" --disable-shared --enable-static --with-pic --without-docbook --without-tests
  make -j"$jobs"
  make install
) > "$tool_root/expat-build.log" 2>&1
tar -xJf python.tar.xz
(
  cd "Python-$PYTHON_VERSION"
  CPPFLAGS="-I$tool_root/expat/include" LDFLAGS="-L$tool_root/expat/lib" \
    ./configure --prefix="$tool_root/python" --with-ensurepip=no --with-system-expat
  make -j"$jobs"
  make install
) > "$tool_root/python-build.log" 2>&1
ln -sfn ../python/bin/python3 "$tool_root/bin/python3"
tar -xJf node.tar.xz
install -m 0755 "node-v$NODE_VERSION-linux-x64/bin/node" "$tool_root/bin/node"
install -m 0755 jq "$tool_root/bin/jq"
tar -xJf shellcheck.tar.xz
install -m 0755 "shellcheck-v$SHELLCHECK_VERSION/shellcheck" "$tool_root/bin/shellcheck"
# Discard completed build trees before compiling the optional network tools.
rm -rf -- "$build_root/Python-$PYTHON_VERSION" "$build_root/expat-$EXPAT_VERSION" \
  "$build_root/node-v$NODE_VERSION-linux-x64" "$build_root/shellcheck-v$SHELLCHECK_VERSION"

if (( network_tools )); then
  fetch_verified "https://cache.ruby-lang.org/pub/ruby/${RUBY_VERSION%.*}/ruby-$RUBY_VERSION.tar.xz" "$RUBY_SOURCE_SHA256" ruby.tar.xz
  fetch_verified "https://nmap.org/dist/nmap-$NMAP_VERSION.tar.bz2" "$NMAP_SOURCE_SHA256" nmap.tar.bz2
  tar -xJf ruby.tar.xz
  (
    cd "ruby-$RUBY_VERSION"
    ./configure --prefix="$tool_root/ruby" --disable-install-doc --disable-yjit
    make -j"$jobs"
    make install
  ) > "$tool_root/ruby-build.log" 2>&1
  rm -rf -- "$build_root/ruby-$RUBY_VERSION"
  fetch_verified "https://rubygems.org/gems/public_suffix-$PUBLIC_SUFFIX_VERSION.gem" "$PUBLIC_SUFFIX_GEM_SHA256" public_suffix.gem
  fetch_verified "https://rubygems.org/gems/addressable-$ADDRESSABLE_VERSION.gem" "$ADDRESSABLE_GEM_SHA256" addressable.gem
  fetch_verified "https://github.com/urbanadventurer/WhatWeb/archive/refs/tags/v$WHATWEB_VERSION.tar.gz" "$WHATWEB_SOURCE_SHA256" whatweb.tar.gz
  GEM_HOME="$tool_root/gems" GEM_PATH="$tool_root/gems:$tool_root/ruby/lib/ruby/gems/${RUBY_VERSION%.*}.0" \
    "$tool_root/ruby/bin/ruby" "$tool_root/ruby/bin/gem" install --local --no-document --ignore-dependencies \
    --install-dir "$tool_root/gems" public_suffix.gem addressable.gem
  # Generate relocatable launchers; keep the selected interpreter and gems together.
  cat > "$tool_root/bin/ruby" <<'RUBY_LAUNCHER'
#!/usr/bin/env bash
set -Eeuo pipefail
tool_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
unset RUBYLIB RUBYOPT
export GEM_HOME="$tool_root/gems"
export GEM_PATH="$GEM_HOME:$tool_root/ruby/lib/ruby/gems/3.3.0"
exec "$tool_root/ruby/bin/ruby" "$@"
RUBY_LAUNCHER
  tar -xzf whatweb.tar.gz
  mkdir -p "$tool_root/whatweb"
  cp -a "WhatWeb-$WHATWEB_VERSION/." "$tool_root/whatweb/"
  cat > "$tool_root/bin/whatweb" <<'WHATWEB_LAUNCHER'
#!/usr/bin/env bash
set -Eeuo pipefail
tool_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
exec "$tool_root/bin/ruby" "$tool_root/whatweb/whatweb" "$@"
WHATWEB_LAUNCHER
  chmod 0755 "$tool_root/bin/ruby" "$tool_root/bin/whatweb"
  tar -xjf nmap.tar.bz2
  (
    cd "nmap-$NMAP_VERSION"
    ./configure --prefix="$tool_root/nmap" --without-zenmap --without-ncat --without-nping --without-ndiff
    make -j"$jobs"
    make install
  ) > "$tool_root/nmap-build.log" 2>&1
  ln -sfn ../nmap/bin/nmap "$tool_root/bin/nmap"
fi
verify_args=(--exact)
(( network_tools == 0 )) || verify_args+=(--network-tools)
PATH="$tool_root/bin:$PATH" "$tool_root/bin/python3" "$REPO_DIR/bin/check_toolchain.py" "${verify_args[@]}"
if [[ -n "${GITHUB_PATH:-}" ]]; then
  printf '%s\n' "$tool_root/bin" >> "$GITHUB_PATH"
else
  printf 'Add this directory to PATH: %s/bin\n' "$tool_root"
fi

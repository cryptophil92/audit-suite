#!/usr/bin/env python3
"""Dated dependency baseline, not a claim that a machine has no CVEs."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEW_DATE = "2026-11-06"
MINIMUMS = {
    "python": {(3, 12): (3, 12, 16), (3, 13): (3, 13, 18),
               (3, 14): (3, 14, 10), (3, 15): (3, 15, 2)},
    "node": {(22,): (22, 23, 4), (24,): (24, 22, 1), (26,): (26, 12, 1)},
    "ruby": {(3, 3): (3, 3, 13), (3, 4): (3, 4, 12), (4, 0): (4, 0, 9)},
    "jq": {(1,): (1, 8, 2)},
    "expat": {(2,): (2, 10, 0)},
    "nmap": {(7,): (7, 993)},
    "shellcheck": {(0,): (0, 11, 0)},
    "addressable": {(2,): (2, 9, 1)},
    "public_suffix": {(7,): (7, 0, 5)},
    "resolv": {(0,): (0, 3, 2)},
    "whatweb": {(0,): (0, 6, 4)},
}
PATTERNS = {
    "node": r"^v(\d+\.\d+\.\d+)\s*$",
    "jq": r"^jq-(\d+\.\d+\.\d+)\s*$",
    "nmap": r"^Nmap version (\d+\.\d+)(?:\s|$)",
    "ruby": r"^ruby (\d+\.\d+\.\d+)(?:\s|$)",
    "shellcheck": r"^version: (\d+\.\d+\.\d+)\s*$",
    "whatweb": r"^WhatWeb version (\d+\.\d+\.\d+)(?:\s|$)",
}


def read_pins(path: Path) -> dict[str, str]:
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)=([0-9a-f.]+)", line)
        if match is None or match[1] in pins:
            raise ValueError("invalid or duplicate toolchain entry")
        pins[match[1]] = match[2]
    return pins


def accepted(tool: str, value: str) -> bool:
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", value):
        return False
    version = tuple(int(part) for part in value.split("."))
    return any(version[:len(branch)] == branch and version >= minimum
               for branch, minimum in MINIMUMS[tool].items())


def probe(tool: str) -> tuple[str | None, str | None]:
    if tool == "python":
        return ".".join(map(str, sys.version_info[:3])), None
    if tool == "expat":
        try:
            import pyexpat
            return ".".join(map(str, pyexpat.version_info)), None
        except ImportError:
            return None, "missing"
    gem = tool in ("addressable", "public_suffix", "resolv")
    command = "ruby" if gem else tool
    if shutil.which(command) is None:
        return None, "missing"
    try:
        arguments = [command, "-r", tool, "-e", f"puts Gem.loaded_specs.fetch('{tool}').version"] if gem else [command, "--version"]
        result = subprocess.run(arguments, capture_output=True, text=True,
                                timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None, "unreadable_version"
    pattern = r"^(\d+\.\d+\.\d+)\s*$" if gem else PATTERNS[tool]
    match = re.search(pattern, result.stdout, flags=re.MULTILINE)
    if result.returncode != 0 or match is None:
        return None, "unrecognized_version"
    return match[1], None


def inspect(pins: dict[str, str], exact: bool, network_tools: bool) -> list[dict]:
    tools = ["python", "expat", "jq"]
    tools += ["node", "shellcheck"] if exact else []
    if network_tools:
        tools += ["nmap", "ruby", "resolv", "addressable", "public_suffix", "whatweb"]
    rows = []
    for tool in tools:
        version, error = probe(tool)
        expected = pins[tool.upper() + "_VERSION"]
        if error is None and not accepted(tool, version):
            error = "below_reviewed_baseline_or_unsupported_branch"
        if error is None and exact and version != expected:
            error = "different_from_pin"
        rows.append({"tool": tool, "version": version, "pin": expected,
                     "status": "pass" if error is None else "fail", "reason": error})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact", action="store_true", help="Require the pinned CI versions")
    parser.add_argument("--network-tools", action="store_true", help="Also check Nmap, WhatWeb, Ruby and its required gems")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        rows = inspect(read_pins(ROOT / "etc/toolchain.env"), args.exact, args.network_tools)
    except (OSError, ValueError, KeyError) as error:
        print(f"Invalid toolchain configuration: {error}", file=sys.stderr)
        return 2
    payload = {"reviewed_at": REVIEW_DATE, "tools": rows,
               "notice": "Version baseline only; distro backports and remaining advisories need review."}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print(f"[{row['status'].upper()}] {row['tool']}: {row['version'] or 'missing'}"
                  f" (pin {row['pin']}) {row['reason'] or ''}")
        print(payload["notice"])
    return 0 if all(row["status"] == "pass" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

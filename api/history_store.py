"""Read a bounded page of the append-only history index, newest records first."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path
from typing import Any, BinaryIO, Iterator

MAX_PAGE = 50
BLOCK_SIZE = 64 * 1024
MAX_RECORD_BYTES = 1024 * 1024
MAX_PAGE_BYTES = 8 * MAX_RECORD_BYTES
MAX_PAGE_ROWS = 4096
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
CURSOR_PATTERN = re.compile(r"^[a-f0-9]{40}$")
COUNT_FIELDS = (
    "module_count", "success_count", "partial_count", "failed_count", "skipped_count",
    "finding_count", "scored_finding_count", "unscored_finding_count", "total_duration_seconds",
)


class InvalidCursor(ValueError):
    """The index was replaced or the supplied position is not a record boundary."""


def _finite_number(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    return value


def decode_json_object(raw: bytes) -> dict[str, Any]:
    """Accept only objects that can be sent as strict UTF-8 JSON to clients."""
    data = json.loads(raw.decode("utf-8"), parse_constant=_finite_number, parse_float=_finite_number)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    # Escaped, unpaired UTF-16 surrogates survive json.loads but break UTF-8 responses.
    if b"\\u" in raw:
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    return data


def make_cursor(stream: BinaryIO, end: int) -> str:
    # Bind the position to the opened file and nearby data. Appends leave both intact.
    info = os.fstat(stream.fileno())
    if not 0 < end <= info.st_size:
        raise InvalidCursor
    length = min(128, end)
    stream.seek(end - length)
    tail = stream.read(length)
    if len(tail) != length or not tail.endswith(b"\n"):
        raise InvalidCursor
    identity = f"{info.st_dev}:{info.st_ino}:{end}:".encode()
    fingerprint = hashlib.blake2s(identity + tail, digest_size=12).hexdigest()
    return f"{end:016x}{fingerprint}"


def reverse_lines(stream: BinaryIO, end: int) -> Iterator[tuple[int, bytes | None]]:
    """Yield the exclusive byte end and content. Do not retain oversized lines."""
    position = end
    suffix: bytes | None = b""
    first = True
    while position:
        size = min(position, BLOCK_SIZE)
        position -= size
        stream.seek(position)
        block = stream.read(size)
        if len(block) != size:
            raise OSError("history changed while reading")
        right = size
        while True:
            start = block.rfind(b"\n", 0, right) + 1
            if suffix is not None and right - start + len(suffix) <= MAX_RECORD_BYTES:
                suffix = block[start:right] + suffix
            else:
                suffix = None
            if not start:
                break
            if not (first and suffix == b""):
                yield end, suffix
            first = False
            end = position + start
            suffix = b""
            right = start - 1
        if end - position > MAX_PAGE_BYTES:
            raise OSError("history record exceeds scan budget")
    if end:
        yield end, suffix


def summarize(record: dict[str, Any]) -> dict[str, Any]:
    # Never include paths, targets, findings or arbitrary nested data on the dashboard.
    result = {"run_id": record["run_id"]}
    for key in ("created_at", "profile", "status"):
        value = record.get(key)
        if isinstance(value, str) and len(value) <= 64 and value.isprintable():
            result[key] = value
    for key in COUNT_FIELDS:
        value = record.get(key)
        numeric = type(value) is int or (key == "total_duration_seconds" and type(value) is float)
        if numeric and 0 <= value <= 2**53 - 1:
            result[key] = value
    return result


def read_page(path: Path, limit: int = MAX_PAGE, cursor: str | None = None) -> dict[str, Any]:
    if not 1 <= limit <= MAX_PAGE:
        raise ValueError("invalid_limit")
    if cursor is not None and not CURSOR_PATTERN.fullmatch(cursor):
        raise InvalidCursor
    runs = []
    counts = {"invalid_line_count": 0, "ignored_line_count": 0, "invalid_run_id_count": 0}
    next_cursor = None
    safe_flags = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        source = open(path, "rb", opener=lambda name, flags: os.open(name, flags | safe_flags))
    except FileNotFoundError:
        if cursor is not None:
            raise InvalidCursor from None
    else:
        with source as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise OSError("history is not a regular file")
            end = info.st_size
            if cursor is not None:
                end = int(cursor[:16], 16)
                if cursor != make_cursor(stream, end):
                    raise InvalidCursor
            for number, (offset, line) in enumerate(reverse_lines(stream, end)):
                if number >= MAX_PAGE_ROWS or end - offset >= MAX_PAGE_BYTES:
                    next_cursor = make_cursor(stream, offset)
                    break
                if line in (b"", b"\r"):
                    counts["ignored_line_count"] += 1
                    continue
                try:
                    entry = decode_json_object(line) if line is not None else None
                except (ValueError, RecursionError):
                    entry = None
                if not isinstance(entry, dict):
                    counts["invalid_line_count"] += 1
                    continue
                run_id = entry.get("run_id")
                if not isinstance(run_id, str) or not RUN_ID_PATTERN.fullmatch(run_id):
                    counts["invalid_run_id_count"] += 1
                    continue
                if len(runs) == limit:
                    next_cursor = make_cursor(stream, offset)
                    break
                runs.append(summarize(entry))
    errors = counts["invalid_line_count"] + counts["invalid_run_id_count"]
    return {
        "kind": "audit-suite.history", "schema_version": "2.0.0", "available": True,
        "count": len(runs), "limit": limit, "has_more": next_cursor is not None,
        "next_cursor": next_cursor, "runs": runs, "degradation": counts,
        "degraded": bool(errors), "error_count": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--limit", type=int, default=MAX_PAGE)
    parser.add_argument("--cursor")
    args = parser.parse_args()
    if not 1 <= args.limit <= MAX_PAGE:
        parser.error(f"--limit must be between 1 and {MAX_PAGE}")
    path = Path(os.environ.get("AUDIT_HISTORY_DIR") or "history") / "runs.jsonl"
    try:
        payload = read_page(path, args.limit, args.cursor)
    except InvalidCursor:
        payload = {"kind": "audit-suite.api_error", "error": "invalid_cursor", "param": "cursor"}
    except OSError:
        payload = {"kind": "audit-suite.history", "schema_version": "2.0.0",
                   "available": False, "error": "history_unavailable", "degraded": True,
                   "error_count": 1, "runs": [], "count": 0, "has_more": False, "next_cursor": None}
    print(json.dumps(payload, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Local read-only API server for AUDIT-SUITE."""
from __future__ import annotations

import argparse
import ipaddress
import json
import logging
import math
import os
import re
import signal
import stat
import socket
import subprocess
import sys
import threading
import time
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from history_store import RUN_ID_PATTERN, decode_json_object
from version import APP_COMMIT, APP_VERSION

REPO_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = REPO_DIR / "web"
WEB_ASSETS = {
    "/": (WEB_DIR / "index.html", "text/html; charset=utf-8"),
    "/index.html": (WEB_DIR / "index.html", "text/html; charset=utf-8"),
    "/app.js": (WEB_DIR / "app.js", "text/javascript; charset=utf-8"),
    "/styles.css": (WEB_DIR / "styles.css", "text/css; charset=utf-8"),
}
OPENAPI_SPEC = REPO_DIR / "api" / "openapi.json"
DEFAULT_MAX_OUTPUT_BYTES = 1024 * 1024
DEFAULT_MAX_REPORT_BYTES = 32 * 1024 * 1024
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "base-uri 'none'; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'"
)
REPORT_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; "
    "base-uri 'none'; "
    "connect-src 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'; "
    "img-src data:; "
    "object-src 'none'; "
    "script-src 'none'; "
    "style-src 'unsafe-inline'"
)
REPORT_VARIANTS = {
    "private": {
        "filename": "report.html",
        "label": "Rapport privé",
        "sensitivity": "sensitive",
    },
    "shareable": {
        "filename": "report-shareable.html",
        "label": "Rapport partageable",
        "sensitivity": "review_required",
    },
    "technical": {
        "filename": "report-technical.html",
        "label": "Rapport technique",
        "sensitivity": "sensitive",
    },
}
ROUTE_TIMEOUT_SECONDS = {
    "/api/status": 10.0,
    "/api/modules": 10.0,
    "/api/history": 10.0,
    "/api/history/paths": 10.0,
    "/api/latest": 10.0,
    "/api/run": 10.0,
    "/api/report": 10.0,
    "/api/snapshot": 15.0,
    "/api/plan": 10.0,
}
LOGGER = logging.getLogger("audit_suite.api")

ROUTES: dict[str, list[str]] = {
    "/api/status": ["bash", "bin/status_json.sh"],
    "/api/modules": ["bash", "bin/modules_json.sh"],
    "/api/history": [sys.executable, "api/history_store.py"],
    "/api/history/paths": ["bash", "bin/history_json.sh", "paths"],
    "/api/latest": ["bash", "bin/history_json.sh", "latest"],
    "/api/snapshot": ["bash", "bin/api_snapshot_json.sh"],
}


@lru_cache(maxsize=1)
def api_operations() -> dict[str, dict[str, Any]]:
    """The OpenAPI document describes public operations, never executable commands."""
    paths = json.loads(OPENAPI_SPEC.read_text(encoding="utf-8"))["paths"]
    if not isinstance(paths, dict) or any(
        not path.startswith("/api/") or list(methods) != ["get"]
        for path, methods in paths.items()
    ):
        raise ValueError("invalid API paths")
    return {path: operations["get"] for path, operations in paths.items()}


def api_routes_payload(
    timeout_override: float | None = None,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "kind": "audit-suite.api_routes",
        "schema_version": "2.0.0",
        "limits": {
            "max_output_bytes": max_output_bytes,
            "timeout_override_seconds": timeout_override,
        },
        "routes": [],
    }
    for path, operation in api_operations().items():
        params = [p for p in operation.get("parameters", []) if p["in"] == "query"]
        route = {
            "method": "GET",
            "path": path,
            "type": operation["x-response-type"],
            "query": [p["name"] for p in params],
            "requires_query": [p["name"] for p in params if p.get("required")],
            "responses": sorted(operation["responses"]),
        }
        payload["routes"].append(route)
        if path in ROUTE_TIMEOUT_SECONDS:
            route["timeout_seconds"] = timeout_override or ROUTE_TIMEOUT_SECONDS[path]
    return payload


def terminate_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return

    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        elif os.name == "nt":
            result = subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=1,
            )
            if result.returncode != 0:
                process.kill()
        else:
            process.kill()
    except (OSError, subprocess.SubprocessError):
        try:
            process.kill()
        except OSError:
            pass


def read_bounded_stream(
    stream: Any,
    chunks: list[bytes] | None,
    state: dict[str, int],
    state_lock: threading.Lock,
    limit_exceeded: threading.Event,
    process: subprocess.Popen[bytes],
    max_output_bytes: int,
) -> None:
    try:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break

            with state_lock:
                remaining = max(0, max_output_bytes - state["captured_bytes"])
                if remaining:
                    captured = chunk[:remaining]
                    if chunks is not None:
                        chunks.append(captured)
                    state["captured_bytes"] += len(captured)
                state["observed_bytes"] += len(chunk)
                exceeded = state["observed_bytes"] > max_output_bytes

                should_terminate = exceeded and not limit_exceeded.is_set()
                if should_terminate:
                    limit_exceeded.set()

            if should_terminate:
                terminate_process(process)
                break
    except (OSError, ValueError):
        return
    finally:
        stream.close()


def run_json_command(
    command: list[str],
    *,
    timeout_seconds: float = 10.0,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> tuple[int, dict[str, Any]]:
    env = os.environ.copy()
    env["AUDIT_SUITE_PYTHON"] = sys.executable
    started_at = time.monotonic()
    popen_options: dict[str, Any] = {}
    if os.name == "posix":
        popen_options["start_new_session"] = True
    elif os.name == "nt":
        popen_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    try:
        process = subprocess.Popen(
            command,
            cwd=REPO_DIR,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            **popen_options,
        )
    except OSError as exc:
        LOGGER.error("JSON command failed to start: errno=%s", exc.errno)
        return 127, {
            "kind": "audit-suite.api_error",
            "error": "command_start_failed",
            "returncode": 127,
            "duration_ms": round((time.monotonic() - started_at) * 1000),
        }

    assert process.stdout is not None
    assert process.stderr is not None
    stdout_chunks: list[bytes] = []
    state = {"captured_bytes": 0, "observed_bytes": 0}
    state_lock = threading.Lock()
    limit_exceeded = threading.Event()
    readers = [
        threading.Thread(
            target=read_bounded_stream,
            args=(
                process.stdout,
                stdout_chunks,
                state,
                state_lock,
                limit_exceeded,
                process,
                max_output_bytes,
            ),
            daemon=True,
        ),
        threading.Thread(
            target=read_bounded_stream,
            args=(
                process.stderr,
                None,  # Count stderr against the limit, without retaining its contents.
                state,
                state_lock,
                limit_exceeded,
                process,
                max_output_bytes,
            ),
            daemon=True,
        ),
    ]
    for reader in readers:
        reader.start()

    timed_out = False
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        terminate_process(process)
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass

    for reader in readers:
        reader.join(timeout=1)
    for stream in (process.stdout, process.stderr):
        if not stream.closed:
            stream.close()

    duration_ms = round((time.monotonic() - started_at) * 1000)
    stdout = b"".join(stdout_chunks)

    if timed_out:
        LOGGER.error(
            "JSON command timed out: timeout_seconds=%s",
            timeout_seconds,
        )
        return 124, {
            "kind": "audit-suite.api_error",
            "error": "command_timeout",
            "returncode": 124,
            "timeout_seconds": timeout_seconds,
            "duration_ms": duration_ms,
        }

    if limit_exceeded.is_set():
        LOGGER.error(
            "JSON command output limit exceeded: max_output_bytes=%d",
            max_output_bytes,
        )
        return 125, {
            "kind": "audit-suite.api_error",
            "error": "output_limit_exceeded",
            "returncode": 125,
            "max_output_bytes": max_output_bytes,
            "duration_ms": duration_ms,
        }

    if process.returncode != 0:
        LOGGER.error(
            "JSON command failed: returncode=%d duration_ms=%d",
            process.returncode,
            duration_ms,
        )
        return process.returncode, {
            "kind": "audit-suite.api_error",
            "error": "command_failed",
            "returncode": process.returncode,
            "duration_ms": duration_ms,
        }

    try:
        return 0, decode_json_object(stdout)
    except (ValueError, RecursionError) as exc:
        LOGGER.error("JSON command returned invalid JSON: %s", type(exc).__name__)
        return 1, {
            "kind": "audit-suite.api_error",
            "error": "invalid_command_output",
            "returncode": 1,
            "duration_ms": duration_ms,
        }


def command_error_status(
    payload: dict[str, Any], fallback: HTTPStatus
) -> HTTPStatus:
    if payload.get("error") == "command_timeout":
        return HTTPStatus.GATEWAY_TIMEOUT
    if payload.get("error") == "output_limit_exceeded":
        return HTTPStatus.BAD_GATEWAY
    return fallback


def validate_query(path: str, query: dict[str, list[str]]) -> dict[str, Any] | None:
    """Check the scalar subset of OpenAPI used here before spawning a command."""
    params = api_operations()[path].get("parameters", [])
    expected = {p["name"]: p for p in params}
    for key, values in query.items():
        error = "invalid_query_param"
        if key in expected and len(values) == 1:
            value = values[0]
            schema = expected[key]["schema"]
            valid = bool(value.strip()) and "\x00" not in value
            if key == "run_id":
                valid = valid and valid_run_id(value)
                error = "invalid_run_id"
            elif key == "kind" and path == "/api/report":
                error = "invalid_report_kind"
            elif key == "cursor":
                error = "invalid_cursor"
            if "pattern" in schema:
                valid = valid and bool(re.fullmatch(schema["pattern"], value))
            if "enum" in schema:
                valid = valid and value in schema["enum"]
            if schema["type"] == "integer":
                valid = (
                    valid and bool(re.fullmatch("[1-9][0-9]?", value))
                    and schema["minimum"] <= int(value) <= schema["maximum"]
                )
            if schema["type"] == "boolean":
                valid = valid and value.lower() in {"1", "true", "yes", "on", "0", "false", "no", "off"}
            if valid:
                continue
        return {"kind": "audit-suite.api_error", "error": error, "param": key}
    for name, param in expected.items():
        if param.get("required") and name not in query:
            return {"kind": "audit-suite.api_error", "error": "missing_query_param", "param": name}
    return None


def first_query_value(query: dict[str, list[str]], key: str, default: str = "") -> str:
    values = query.get(key, [])
    if not values:
        return default
    return values[0]


def query_flag_enabled(value: str) -> bool:
    return value.lower() in {"1", "true", "yes", "on"}


def valid_run_id(value: str) -> bool:
    return RUN_ID_PATTERN.fullmatch(value) is not None


def resolved_path_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def load_verified_manifest(
    run_id: str,
    history_entry: dict[str, Any],
) -> tuple[dict[str, Any] | None, Path | None, str | None]:
    if not valid_run_id(run_id):
        return None, None, "invalid_run_id"
    # Keep the lexical path: resolving symlinks here would hide them from
    # the descriptor walk below.
    run_dir = Path(os.path.abspath(REPO_DIR / "output" / run_id))
    manifest_value = history_entry.get("manifest_path")
    if not isinstance(manifest_value, str) or not manifest_value:
        return None, run_dir, "manifest_path_missing"
    manifest_path = Path(manifest_value)
    if not manifest_path.is_absolute():
        manifest_path = REPO_DIR / manifest_path
    if Path(os.path.abspath(manifest_path)) != run_dir / "manifest.json":
        return None, run_dir, "unsafe_manifest_path"
    body, error = read_manifest_descriptor(run_dir)
    if error is not None or body is None:
        return None, run_dir, error or "invalid_manifest"
    try:
        manifest = decode_json_object(body)
    except (ValueError, RecursionError):
        return None, run_dir, "invalid_manifest"
    if manifest.get("run_id") != run_id:
        return None, run_dir, "manifest_run_mismatch"
    # Structured findings first appeared in 1.2. Older manifests can legitimately
    # lack both fields. Never turn a truncated 1.2 document into a zero-finding run.
    if manifest.get("schema_version") == "1.2.0":
        summary = manifest.get("summary")
        counts = summary.get("findings") if isinstance(summary, dict) else None
        total = counts.get("total_count") if isinstance(counts, dict) else None
        findings = manifest.get("findings")
        if (
            type(total) is not int or not isinstance(findings, list)
            or total != len(findings) or any(not isinstance(item, dict) for item in findings)
        ):
            return None, run_dir, "invalid_manifest"
    return manifest, run_dir, None


def regular_file_size(path: Path, maximum: int) -> tuple[int | None, str | None]:
    try:
        file_status = path.lstat()
    except FileNotFoundError:
        return None, "report_missing"
    except OSError:
        return None, "report_unreadable"
    if path.is_symlink() or not stat.S_ISREG(file_status.st_mode):
        return None, "unsafe_report_type"
    if file_status.st_size > maximum:
        return file_status.st_size, "report_too_large"
    return file_status.st_size, None


def _descriptor_identity(file_status: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        file_status.st_dev,
        file_status.st_ino,
        file_status.st_size,
        file_status.st_mtime_ns,
        file_status.st_ctime_ns,
    )


def _read_bounded_descriptor(
    run_dir: Path,
    filename: str,
    maximum: int,
    label: str,
) -> tuple[bytes | None, str | None]:
    # O_PATH inspects the inode without opening a device/FIFO for I/O.
    # Fail closed if Linux descriptor/procfs semantics are unavailable.
    if not hasattr(os, "O_PATH"):
        return None, f"{label}_safe_open_unsupported"
    if not filename or filename in {".", ".."} or Path(filename).name != filename:
        return None, f"unsafe_{label}_path"
    descriptor = pinned = directory = -1
    try:
        directory_flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        directory = os.open("/", directory_flags)
        for component in Path(os.path.abspath(run_dir)).parts[1:]:
            child = os.open(component, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = child
        pinned = os.open(
            filename, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        before = os.fstat(pinned)
        if not stat.S_ISREG(before.st_mode):
            return None, f"unsafe_{label}_type"
        if before.st_size > maximum:
            return None, f"{label}_too_large"

        # Reopen the checked inode, never the untrusted pathname. Following
        # this kernel-owned procfs link is intentional; the pinned FD stays open.
        descriptor = os.open(
            f"/proc/self/fd/{pinned}", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC
        )
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or _descriptor_identity(before) != _descriptor_identity(opened):
            return None, f"{label}_changed_during_open"
        chunks: list[bytes] = []
        remaining = opened.st_size
        while remaining:
            chunk = os.read(descriptor, min(65536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        body = b"".join(chunks)
        after = os.fstat(descriptor)
        if len(body) != opened.st_size or _descriptor_identity(opened) != _descriptor_identity(after):
            return None, f"{label}_changed_during_read"
        return body, None
    except FileNotFoundError:
        return None, f"{label}_missing"
    except (OSError, ValueError):
        return None, f"{label}_unavailable"
    finally:
        for fd in (descriptor, pinned, directory):
            if fd >= 0:
                os.close(fd)


def read_manifest_descriptor(
    run_dir: Path, maximum: int = DEFAULT_MAX_OUTPUT_BYTES
) -> tuple[bytes | None, str | None]:
    return _read_bounded_descriptor(run_dir, "manifest.json", maximum, "manifest")


def read_report_descriptor(
    run_dir: Path, filename: str, maximum: int = DEFAULT_MAX_REPORT_BYTES
) -> tuple[bytes | None, str | None]:
    if filename not in {item["filename"] for item in REPORT_VARIANTS.values()}:
        return None, "invalid_report_kind"

    return _read_bounded_descriptor(run_dir, filename, maximum, "report")


def report_inventory(run_id: str, run_dir: Path | None) -> list[dict[str, Any]]:
    inventory = []
    for kind, definition in REPORT_VARIANTS.items():
        report_path = run_dir / definition["filename"] if run_dir else None
        available = False
        size_bytes = None
        unavailable_reason = "manifest_unavailable"
        if report_path is not None:
            size_bytes, unavailable_reason = regular_file_size(
                report_path, DEFAULT_MAX_REPORT_BYTES
            )
            available = unavailable_reason is None

        item: dict[str, Any] = {
            "kind": kind,
            "label": definition["label"],
            "sensitivity": definition["sensitivity"],
            "review_required": True,
            "available": available,
            "size_bytes": size_bytes,
        }
        if available:
            item["url"] = "/api/report?" + urlencode(
                {"run_id": run_id, "kind": kind}
            )
        else:
            item["unavailable_reason"] = unavailable_reason
        inventory.append(item)
    return inventory


def sensitive_value_preview(manifest: dict[str, Any]) -> dict[str, Any]:
    findings = manifest.get("findings")
    finding_entries = findings if isinstance(findings, list) else []
    target_entries = manifest.get("targets")
    targets = {
        item
        for item in (target_entries if isinstance(target_entries, list) else [])
        if isinstance(item, str) and item
    }
    addresses = set()
    hostnames = set()
    evidence_paths = set()
    for finding in finding_entries:
        if not isinstance(finding, dict):
            continue
        asset = finding.get("asset")
        if isinstance(asset, dict):
            address = asset.get("address")
            hostname = asset.get("hostname")
            if isinstance(address, str) and address:
                addresses.add(address)
            if isinstance(hostname, str) and hostname:
                hostnames.add(hostname)
        evidence = finding.get("evidence")
        if isinstance(evidence, list):
            for entry in evidence:
                if not isinstance(entry, dict):
                    continue
                path = entry.get("path")
                if isinstance(path, str) and path:
                    evidence_paths.add(path)

    def bounded(values: set[str]) -> dict[str, Any]:
        ordered = sorted(values)
        return {
            "count": len(ordered),
            "values": ordered[:50],
            "truncated": len(ordered) > 50,
        }

    return {
        "review_required": True,
        "notice": (
            "Vérifier les cibles, actifs et chemins de preuve avant tout partage. "
            "La version partageable réduit les identifiants directs mais doit être relue."
        ),
        "targets": bounded(targets),
        "asset_addresses": bounded(addresses),
        "hostnames": bounded(hostnames),
        "evidence_paths": bounded(evidence_paths),
    }


def enrich_run_payload(payload: dict[str, Any]) -> dict[str, Any]:
    result = dict(payload)
    if not payload.get("found"):
        result["detail_source"] = "none"
        result["reports"] = report_inventory(str(payload.get("run_id", "")), None)
        result["export_review"] = sensitive_value_preview({})
        return result

    history_entry = payload.get("run")
    if not isinstance(history_entry, dict):
        result["detail_source"] = "history"
        result["detail_error"] = "invalid_history_entry"
        result["reports"] = report_inventory(str(payload.get("run_id", "")), None)
        result["export_review"] = sensitive_value_preview({})
        return result

    run_id = str(payload.get("run_id", ""))
    manifest, run_dir, error = load_verified_manifest(run_id, history_entry)
    result["history_entry"] = history_entry
    if manifest is None:
        result["detail_source"] = "history"
        result["detail_error"] = error
        result["reports"] = report_inventory(run_id, None)
        result["export_review"] = sensitive_value_preview(history_entry)
        return result

    result["detail_source"] = "manifest"
    result["run"] = manifest
    result["reports"] = report_inventory(run_id, run_dir)
    result["export_review"] = sensitive_value_preview(manifest)
    return result


def build_plan_command(query: dict[str, list[str]]) -> tuple[list[str] | None, dict[str, Any] | None]:
    error = validate_query("/api/plan", query)
    if error is not None:
        return None, error
    targets = first_query_value(query, "targets")

    command = [
        "bash",
        "bin/plan_json.sh",
        "--profile",
        first_query_value(query, "profile", "fast"),
        "--targets",
        targets,
        "--categories",
        first_query_value(query, "categories", "all"),
    ]

    run_id = first_query_value(query, "run_id")
    if run_id:
        command.extend(["--run-id", run_id])

    if query_flag_enabled(first_query_value(query, "allow_public")):
        command.append("--allow-public")
    if query_flag_enabled(first_query_value(query, "no_udp")):
        command.append("--no-udp")
    if query_flag_enabled(first_query_value(query, "no_zeek")):
        command.append("--no-zeek")
    if query_flag_enabled(first_query_value(query, "no_suricata")):
        command.append("--no-suricata")

    return command, None


class AuditSuiteHandler(BaseHTTPRequestHandler):
    server_version = f"AuditSuiteReadOnlyAPI/{APP_VERSION}"

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        # The default request line contains targets, IDs and history cursors.
        if not getattr(self.server, "quiet", False):
            status = int(code) if isinstance(code, int) else "-"
            super().log_message("Local API response: HTTP %s", status)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # The standard server also interpolates malformed requests into errors.
        if not getattr(self.server, "quiet", False):
            super().log_message("Local API request error")

    def _write_security_headers(self, csp: str = CONTENT_SECURITY_POLICY) -> None:
        self.send_header("Content-Security-Policy", csp)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")

    def _write_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._write_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _command_limits(self, path: str) -> tuple[float, int]:
        timeout_override = getattr(self.server, "command_timeout", None)
        timeout_seconds = timeout_override or ROUTE_TIMEOUT_SECONDS[path]
        max_output_bytes = getattr(
            self.server, "max_output_bytes", DEFAULT_MAX_OUTPUT_BYTES
        )
        return timeout_seconds, max_output_bytes

    def _write_json_file(self, status: HTTPStatus, json_path: Path) -> None:
        if not json_path.is_file():
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {
                    "kind": "audit-suite.api_error",
                    "error": "json_file_missing",
                },
            )
            return
        body = json_path.read_bytes()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._write_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _write_openapi(self) -> None:
        if not OPENAPI_SPEC.is_file():
            LOGGER.error("OpenAPI document is missing")
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {
                    "kind": "audit-suite.api_error",
                    "error": "json_file_missing",
                },
            )
            return

        try:
            payload = json.loads(OPENAPI_SPEC.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.error(
                "OpenAPI document could not be loaded: %s", type(exc).__name__,
            )
            self._write_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "kind": "audit-suite.api_error",
                    "error": "invalid_openapi_document",
                },
            )
            return

        payload.setdefault("info", {})["version"] = APP_VERSION
        payload["info"]["x-audit-suite-commit"] = APP_COMMIT
        self._write_json(HTTPStatus.OK, payload)

    def _write_static(
        self, status: HTTPStatus, asset_path: Path, content_type: str
    ) -> None:
        if not asset_path.is_file():
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {
                    "kind": "audit-suite.api_error",
                    "error": "web_asset_missing",
                },
            )
            return
        body = asset_path.read_bytes()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._write_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _write_report(self, report_path: Path, filename: str) -> None:
        body, error = read_report_descriptor(report_path.parent, report_path.name)
        if error is not None or body is None:
            self._write_json(
                HTTPStatus.BAD_GATEWAY if error == "report_too_large" else HTTPStatus.NOT_FOUND,
                {"kind": "audit-suite.api_error", "error": error or "report_unavailable"},
            )
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'inline; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self._write_security_headers(REPORT_CONTENT_SECURITY_POLICY)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed_url = urlparse(self.path)
        path = parsed_url.path

        asset = WEB_ASSETS.get(path)
        if asset is not None:
            asset_path, content_type = asset
            self._write_static(HTTPStatus.OK, asset_path, content_type)
            return

        try:
            query = parse_qs(parsed_url.query, keep_blank_values=True, max_num_fields=16)
        except ValueError:
            self._write_json(HTTPStatus.BAD_REQUEST, {
                "kind": "audit-suite.api_error", "error": "invalid_query",
            })
            return
        try:
            operations = api_operations()
        except (OSError, ValueError, KeyError, TypeError):
            LOGGER.error("Cannot load API operation catalogue")
            self._write_json(HTTPStatus.INTERNAL_SERVER_ERROR, {
                "kind": "audit-suite.api_error", "error": "invalid_openapi_document",
            })
            return
        if path not in operations:
            self._write_json(HTTPStatus.NOT_FOUND, {
                "kind": "audit-suite.api_error", "error": "not_found", "path": path,
            })
            return
        if path != "/api/plan":
            error = validate_query(path, query)
            if error is not None:
                self._write_json(HTTPStatus.BAD_REQUEST, error)
                return

        if path == "/api/routes":
            self._write_json(
                HTTPStatus.OK,
                api_routes_payload(
                    getattr(self.server, "command_timeout", None),
                    getattr(
                        self.server, "max_output_bytes", DEFAULT_MAX_OUTPUT_BYTES
                    ),
                ),
            )
            return

        if path == "/api/openapi.json":
            self._write_openapi()
            return

        if path == "/api/health":
            self._write_json(
                HTTPStatus.OK,
                {
                    "kind": "audit-suite.api_health",
                    "status": "ok",
                    "read_only": True,
                    "version": APP_VERSION,
                    "commit": APP_COMMIT,
                },
            )
            return

        if path == "/api/plan":
            command, error_payload = build_plan_command(query)
            if error_payload is not None or command is None:
                self._write_json(HTTPStatus.BAD_REQUEST, error_payload or {})
                return
            timeout_seconds, max_output_bytes = self._command_limits(path)
            returncode, payload = run_json_command(
                command,
                timeout_seconds=timeout_seconds,
                max_output_bytes=max_output_bytes,
            )
            if returncode == 0:
                self._write_json(HTTPStatus.OK, payload)
            else:
                self._write_json(
                    command_error_status(payload, HTTPStatus.BAD_REQUEST), payload
                )
            return

        if path in {"/api/run", "/api/report"}:
            run_id = first_query_value(query, "run_id")
            report_kind = first_query_value(query, "kind")
            # Keep safety checks independent of the descriptive OpenAPI document.
            if not valid_run_id(run_id) or (path == "/api/report" and report_kind not in REPORT_VARIANTS):
                self._write_json(HTTPStatus.BAD_REQUEST, {
                    "kind": "audit-suite.api_error", "error": "invalid_query_param",
                })
                return
            timeout_seconds, max_output_bytes = self._command_limits(path)
            returncode, payload = run_json_command(
                ["bash", "bin/history_json.sh", "run", run_id],
                timeout_seconds=timeout_seconds,
                max_output_bytes=max_output_bytes,
            )
            if returncode != 0:
                self._write_json(
                    command_error_status(payload, HTTPStatus.INTERNAL_SERVER_ERROR),
                    payload,
                )
                return

            detail = enrich_run_payload(payload)
            if path == "/api/run":
                self._write_json(HTTPStatus.OK, detail)
                return

            if not detail.get("found"):
                self._write_json(
                    HTTPStatus.NOT_FOUND,
                    {
                        "kind": "audit-suite.api_error",
                        "error": "run_not_found",
                    },
                )
                return

            selected_report = next(
                item
                for item in detail["reports"]
                if item["kind"] == report_kind
            )
            if not selected_report.get("available"):
                self._write_json(
                    HTTPStatus.NOT_FOUND,
                    {
                        "kind": "audit-suite.api_error",
                        "error": selected_report.get(
                            "unavailable_reason", "report_unavailable"
                        ),
                    },
                )
                return

            history_entry = detail.get("history_entry", {})
            _, run_dir, manifest_error = load_verified_manifest(
                run_id, history_entry
            )
            if run_dir is None or manifest_error is not None:
                self._write_json(
                    HTTPStatus.NOT_FOUND,
                    {
                        "kind": "audit-suite.api_error",
                        "error": manifest_error or "report_unavailable",
                    },
                )
                return
            filename = REPORT_VARIANTS[report_kind]["filename"]
            self._write_report(run_dir / filename, filename)
            return

        command = ROUTES.get(path)
        if command is None:
            self._write_json(
                HTTPStatus.NOT_FOUND,
                {
                    "kind": "audit-suite.api_error",
                    "error": "not_found",
                    "path": path,
                },
            )
            return

        if path == "/api/history":
            command = command.copy()
            for name in ("limit", "cursor"):
                if name in query:
                    command.extend([f"--{name}", query[name][0]])

        timeout_seconds, max_output_bytes = self._command_limits(path)
        returncode, payload = run_json_command(
            command,
            timeout_seconds=timeout_seconds,
            max_output_bytes=max_output_bytes,
        )
        if path == "/api/history" and payload.get("error") == "invalid_cursor":
            self._write_json(HTTPStatus.BAD_REQUEST, payload)
        elif path == "/api/history" and payload.get("available") is False:
            self._write_json(HTTPStatus.SERVICE_UNAVAILABLE, payload)
        elif returncode == 0:
            self._write_json(HTTPStatus.OK, payload)
        else:
            self._write_json(
                command_error_status(payload, HTTPStatus.INTERNAL_SERVER_ERROR),
                payload,
            )

    def do_POST(self) -> None:  # noqa: N802
        self._write_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {
                "kind": "audit-suite.api_error",
                "error": "read_only",
                "method": "POST",
            },
        )


def positive_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("value must be greater than zero")
    return parsed


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be greater than zero")
    return parsed


def loopback_host(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "host must be a literal loopback IPv4 or IPv6 address"
        ) from exc

    if not address.is_loopback:
        raise argparse.ArgumentTypeError(
            "non-loopback API binds are not supported; use 127.0.0.1 or ::1"
        )
    return str(address)


class ThreadingIPv6HTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def create_server(host: str, port: int) -> ThreadingHTTPServer:
    safe_host = loopback_host(host)
    server_class = ThreadingIPv6HTTPServer if ":" in safe_host else ThreadingHTTPServer
    return server_class((safe_host, port), AuditSuiteHandler)


def server_url(host: str, port: int) -> str:
    formatted_host = f"[{host}]" if ":" in host else host
    return f"http://{formatted_host}:{port}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AUDIT-SUITE local read-only API")
    parser.add_argument(
        "--host",
        type=loopback_host,
        default="127.0.0.1",
        help="literal loopback address only (default: 127.0.0.1; IPv6: ::1)",
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--command-timeout",
        type=positive_float,
        default=None,
        help="override every dynamic route timeout in seconds",
    )
    parser.add_argument(
        "--max-output-bytes",
        type=positive_int,
        default=DEFAULT_MAX_OUTPUT_BYTES,
        help="combined stdout/stderr limit per command",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    server = create_server(args.host, args.port)
    server.quiet = args.quiet  # type: ignore[attr-defined]
    server.command_timeout = args.command_timeout  # type: ignore[attr-defined]
    server.max_output_bytes = args.max_output_bytes  # type: ignore[attr-defined]
    print(
        f"AUDIT-SUITE read-only API listening on {server_url(args.host, args.port)}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 130
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

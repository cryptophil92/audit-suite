#!/usr/bin/env python3
"""Compatibility of synthetic legacy records with the read-only v2 API."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import server


def reject_nonfinite(value):
    raise ValueError(f"non-standard JSON number: {value}")


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.history = Path(temp.name)
        env = mock.patch.dict(os.environ, {"AUDIT_HISTORY_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)

    def get(self, path, status=200):
        # Exercise query handling, JSON serialization and a strict client without a socket.
        handler = object.__new__(server.AuditSuiteHandler)
        handler.server = object()
        handler.path = path
        handler.wfile = io.BytesIO()
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler.end_headers = mock.Mock()
        handler.do_GET()
        handler.send_response.assert_called_once_with(status)
        return json.loads(handler.wfile.getvalue().decode("utf-8"), parse_constant=reject_nonfinite)

    def detail(self, row, manifest):
        run_id = row["run_id"]
        payload = {
            "kind": "audit-suite.history.run", "schema_version": "1.0.0",
            "run_id": run_id, "found": True, "run": row,
        }
        with (
            mock.patch.object(server, "REPO_DIR", self.history),
            mock.patch.object(server, "run_json_command", return_value=(0, payload)),
            mock.patch.object(server, "read_manifest_descriptor", return_value=(manifest, None)),
        ):
            return self.get("/api/run?" + urlencode({"run_id": run_id}))

    def test_v1_index_stays_intact_during_v2_pagination(self):
        index = self.history / "runs.jsonl"
        original = (
            b'{"run_id":"OLD:1","schema_version":"1.0.0","status":"empty"}\r\n'
            b'{"run_id":"_DEMO","finding_count":4}\r\n'
            b'{"run_id":"OLD_2","schema_version":"1.1.0","partial_count":0}\r\n'
            b'{"run_id":"NEW","schema_version":"1.2.0","version":"0.2.34",'
            b'"targets":["synthetic"],"manifest_path":"output/NEW/manifest.json","finding_count":2}\r\n'
        )
        index.write_bytes(original)
        first = self.get("/api/history?limit=2")
        self.assertEqual(first["schema_version"], "2.0.0")
        self.assertEqual(first["runs"], [
            {"run_id": "NEW", "finding_count": 2}, {"run_id": "OLD_2", "partial_count": 0},
        ])
        self.assertTrue(first["available"] and first["has_more"])
        self.assertEqual(first["count"], len(first["runs"]))
        self.assertEqual(first["degradation"]["invalid_run_id_count"], 1)
        last = self.get("/api/history?" + urlencode({"cursor": first["next_cursor"]}))
        self.assertEqual(last["runs"], [{"run_id": "OLD:1", "status": "empty"}])
        self.assertIsNone(last["next_cursor"])
        self.assertFalse(last["degraded"])
        self.assertEqual(index.read_bytes(), original)
        self.assertFalse((self.history / "latest.json").exists())

    def test_legacy_manifests_are_preserved_without_inventing_findings(self):
        for version in ("1.0.0", "1.1.0", "1.2.0"):
            with self.subTest(version=version):
                source = ROOT / "tests" / "fixtures" / "findings" / f"manifest-{version}.json"
                raw = source.read_bytes()
                manifest = json.loads(raw)
                run_id = manifest["run_id"]
                row = {"run_id": run_id, "manifest_path": f"output/{run_id}/manifest.json"}
                detail = self.detail(row, raw)
                self.assertEqual(detail["detail_source"], "manifest")
                self.assertEqual(detail["run"], manifest)
                self.assertEqual(detail["history_entry"], row)
                if version == "1.2.0":
                    self.assertEqual(len(detail["run"]["findings"]), 2)
                else:
                    self.assertNotIn("findings", detail["run"])
                self.assertFalse(any(report["available"] for report in detail["reports"]))

    def test_incomplete_or_unencodable_detail_falls_back_to_recorded_count(self):
        row = {"run_id": "R1", "manifest_path": "output/R1/manifest.json", "finding_count": 2}
        for fragment in (
            b'"schema_version":"1.2.0","summary":{"findings":{"total_count":2}}',
            b'"schema_version":"1.2.0","summary":{"findings":{"total_count":2}},"findings":[]',
            b'"value":NaN', b'"value":-Infinity', b'"value":1e9999', b'"name":"\\ud800"',
        ):
            with self.subTest(fragment=fragment):
                detail = self.detail(row, b'{"run_id":"R1",' + fragment + b'}')
                self.assertEqual(detail["detail_source"], "history")
                self.assertEqual(detail["detail_error"], "invalid_manifest")
                self.assertEqual(detail["run"]["finding_count"], 2)
                self.assertFalse(any(report["available"] for report in detail["reports"]))

    def test_zero_and_unknown_counts_are_distinct(self):
        row = {"run_id": "R1", "manifest_path": "output/R1/manifest.json", "finding_count": 0}
        raw = b'{"run_id":"R1","schema_version":"1.2.0","findings":[],"summary":{"findings":{"total_count":0}}}'
        self.assertEqual(self.detail(row, raw)["detail_source"], "manifest")
        (self.history / "runs.jsonl").write_bytes(
            b'{"run_id":"R1","finding_count":0}\n{"run_id":"R2","finding_count":null}\n'
            b'{"run_id":"R3","finding_count":true}\n{"run_id":"R4","finding_count":NaN}\n'
            b'{"run_id":"R5","profile":"\\ud800"}\n'
        )
        page = self.get("/api/history")
        self.assertEqual(page["degradation"]["invalid_line_count"], 2)
        self.assertEqual(page["runs"], [
            {"run_id": "R3"}, {"run_id": "R2"}, {"run_id": "R1", "finding_count": 0},
        ])

    def test_missing_storage_and_stale_cursor_are_distinguished(self):
        self.assertEqual(self.get("/api/history")["runs"], [])
        error = self.get("/api/history?cursor=" + "a" * 40, 400)
        self.assertEqual(error["error"], "invalid_cursor")
        (self.history / "runs.jsonl").mkdir()
        unavailable = self.get("/api/history", 503)
        self.assertFalse(unavailable["available"])
        self.assertEqual(unavailable["error"], "history_unavailable")

    def test_strict_client_gets_a_structured_error_for_invalid_command_output(self):
        for raw in (b'{"status":NaN}', b'{"value":"\xff"}', b'[]'):
            with self.subTest(raw=raw), self.assertLogs(server.LOGGER, level="ERROR"):
                code, payload = server.run_json_command([
                    sys.executable, "-c", f"import sys; sys.stdout.buffer.write({raw!r})",
                ])
                self.assertNotEqual(code, 0)
                self.assertEqual(payload["error"], "invalid_command_output")
                json.dumps(payload, allow_nan=False).encode("utf-8")


if __name__ == "__main__":
    unittest.main()

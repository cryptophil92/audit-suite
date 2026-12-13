#!/usr/bin/env python3
"""Offline tests of the read-only dashboard contract."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import history_store as history
import server


class HistoryPageTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "runs.jsonl"

    def test_ten_thousand_records_stable_under_append(self) -> None:
        with self.path.open("w", encoding="utf-8") as index:
            for number in range(10_000):
                record = {
                    "run_id": f"R{number}", "status": "partial", "finding_count": 2,
                    "targets": ["x" * 1000], "manifest_path": "private", "findings": [{}],
                }
                index.write(json.dumps(record) + "\n")
        page = history.read_page(self.path)
        self.assertEqual(page["count"], 50)
        self.assertLess(len(json.dumps(page).encode()), 250 * 1024)
        self.assertEqual(page["runs"][0], {
            "run_id": "R9999", "status": "partial", "finding_count": 2,
        })
        with self.path.open("a", encoding="utf-8") as index:
            index.write('{"run_id":"NEW"}\n')
        found = []
        while True:
            self.assertEqual(len(page["runs"]), page["count"])
            self.assertLessEqual(page["count"], 50)
            found.extend(entry["run_id"] for entry in page["runs"])
            if not page["has_more"]:
                break
            self.assertLess(len(found), 10_000)
            page = history.read_page(self.path, cursor=page["next_cursor"])
        self.assertIsNone(page["next_cursor"])
        self.assertEqual(found, [f"R{n}" for n in reversed(range(10_000))])
        self.assertEqual(history.read_page(self.path, 1)["runs"][0]["run_id"], "NEW")

    def test_malformed_and_legacy_rows_are_counted_once(self) -> None:
        self.path.write_bytes(
            b'{"run_id":"R1"}\r\n\r\n{"run_id":"_DEMO"}\n\xff\n'
            + b"x" * (history.MAX_RECORD_BYTES + 1)
            + b'\n{"run_id":"R2"}\n{"truncated"'
        )
        first = history.read_page(self.path, 1)
        self.assertEqual(first["runs"], [{"run_id": "R2"}])
        self.assertEqual(first["degradation"], {
            "invalid_line_count": 3, "invalid_run_id_count": 1, "ignored_line_count": 1,
        })
        self.assertEqual(first["error_count"], 4)
        second = history.read_page(self.path, 1, first["next_cursor"])
        self.assertEqual(second["runs"], [{"run_id": "R1"}])
        self.assertFalse(second["degraded"])
        self.assertFalse(second["has_more"])

    def test_empty_missing_and_unterminated_index(self) -> None:
        self.assertEqual(history.read_page(self.path)["runs"], [])
        self.path.touch()
        self.assertEqual(history.read_page(self.path)["count"], 0)
        self.path.write_bytes(b'{"run_id":"R1"}\n{"run_id":"R2"}')
        with mock.patch.object(history, "BLOCK_SIZE", 3):
            page = history.read_page(self.path)
        self.assertEqual(page["runs"], [{"run_id": "R2"}, {"run_id": "R1"}])

    def test_scan_budget_always_advances_past_bad_rows(self) -> None:
        self.path.write_bytes(b'{"run_id":"A"}\n' + b"bad\n" * 4)
        with mock.patch.object(history, "MAX_PAGE_ROWS", 4):
            first = history.read_page(self.path)
        self.assertEqual(first["count"], 0)
        self.assertTrue(first["has_more"])
        self.assertEqual(history.read_page(self.path, cursor=first["next_cursor"])["count"], 1)

    def test_invalid_cursor_limits_and_index_replacement(self) -> None:
        self.path.write_bytes(b'{"run_id":"R1"}\n{"run_id":"R2"}\n')
        for limit in (0, 51):
            with self.assertRaises(ValueError):
                history.read_page(self.path, limit)
        for invalid in ("", "xyz", "0" * 40, "f" * 40):
            with self.assertRaises(history.InvalidCursor):
                history.read_page(self.path, cursor=invalid)
        cursor = history.read_page(self.path, 1)["next_cursor"]
        self.path.write_bytes(b'{"run_id":"R3"}\n{"run_id":"R4"}\n')
        with self.assertRaises(history.InvalidCursor):
            history.read_page(self.path, cursor=cursor)
        self.path.unlink()
        with self.assertRaises(history.InvalidCursor):
            history.read_page(self.path, cursor=cursor)


class ContractTests(unittest.TestCase):
    def test_operations_match_handlers(self) -> None:
        routes = set(server.ROUTES) | {
            "/api/routes", "/api/health", "/api/run", "/api/report", "/api/plan",
            "/api/openapi.json",
        }
        self.assertEqual(set(server.api_operations()), routes)
        self.assertTrue(routes.isdisjoint(server.WEB_ASSETS))
        for path, operation in server.api_operations().items():
            for param in operation.get("parameters", []):
                schema = param["schema"]
                if param["name"] == "run_id":
                    self.assertEqual(schema["pattern"], history.RUN_ID_PATTERN.pattern)
                if param["name"] == "cursor":
                    self.assertEqual(schema["pattern"], history.CURSOR_PATTERN.pattern)
                if param["name"] == "limit":
                    self.assertEqual(schema["maximum"], history.MAX_PAGE)
                if param["name"] == "kind":
                    self.assertEqual(set(schema["enum"]), set(server.REPORT_VARIANTS))
            if path in server.ROUTE_TIMEOUT_SECONDS:
                self.assertTrue({"502", "504"}.issubset(operation["responses"]))

    def test_plan_identifiers_and_explicit_empty_selection(self) -> None:
        for run_id in ("A", "A:._-0", "A" * 128):
            command, error = server.build_plan_command({"targets": ["127.0.0.1"], "run_id": [run_id]})
            self.assertIsNone(error)
            self.assertIn(run_id, command)
            self.assertEqual(command[:2], ["bash", "bin/plan_json.sh"])
        for key, values in (("run_id", ["_DEMO"]), ("run_id", ["X" * 129]),
                            ("run_id", ["À"]), ("categories", [""]), ("targets", ["a", "b"]),
                            ("categories", ["\x00"]), ("allow_public", ["unexpected"])):
            command, error = server.build_plan_command({"targets": ["127.0.0.1"], key: values})
            self.assertIsNone(command)
            self.assertEqual(error["param"], key)

    def test_manifest_unavailable_keeps_index_count_and_reason(self) -> None:
        for body, error, reason in ((None, "manifest_missing", "manifest_missing"),
                                    (b"{", None, "invalid_manifest")):
            with mock.patch.object(server, "read_manifest_descriptor", return_value=(body, error)):
                entry = {"run_id": "R1", "finding_count": 2, "manifest_path": "output/R1/manifest.json"}
                detail = server.enrich_run_payload({"found": True, "run_id": "R1", "run": entry})
                self.assertEqual(detail["detail_source"], "history")
                self.assertEqual(detail["detail_error"], reason)
                self.assertEqual(detail["run"]["finding_count"], 2)


if __name__ == "__main__":
    unittest.main()

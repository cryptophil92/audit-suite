#!/usr/bin/env python3
"""A disappearance is not a negative retest of the same asset and check."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE = "20_portscan_nmap"


def finding(status="observed", after=False):
    stamp = "2026-11-06T11:05:00Z" if after else "2026-11-06T10:05:00Z"
    return {
        "id": "finding.port.22", "title": "Port SSH", "type": "observation",
        "category": "service_inventory", "severity": "informational",
        "confidence": "high", "validation_status": status,
        "scoring": {"status": "unscored", "rationale": "Inventory only"},
        "asset": {"id": "asset.router", "address": "192.168.1.10"},
        "service": {"transport": "tcp", "port": 22, "name": "ssh"},
        "source": {"module": MODULE, "collected_at": stamp, "provenance": "Fixture retest"},
        "evidence": [{"id": "evidence.after" if after else "evidence.before",
                      "source": MODULE, "kind": "file_reference",
                      "path": "20_portscan_nmap/after.txt" if after else "20_portscan_nmap/before.txt",
                      "sha256": ("b" if after else "a") * 64, "captured_at": stamp}],
        "observation": "Port checked", "impact": "Inventory",
        "remediation": {"verification": "Retest SSH"},
        "references": [], "limitations": []
    }


def manifest(after=False):
    hour = "11" if after else "10"
    return {
        "run_id": "AFTER" if after else "BEFORE", "profile": "fast",
        "created_at": f"2026-11-06T{hour}:10:00Z", "targets": ["192.168.1.0/24"],
        "modules": [{"id": MODULE, "status": "success", "rc": 0,
                     "started_at": f"2026-11-06T{hour}:00:00Z",
                     "finished_at": f"2026-11-06T{hour}:09:00Z"}],
        "findings": [] if after else [finding()]
    }


class ComparisonRetestTests(unittest.TestCase):
    def setUp(self):
        self.before = manifest()
        self.after = manifest(True)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def run_compare(self, text=False):
        paths = [self.base / "before.json", self.base / "after.json"]
        for path, data in zip(paths, [self.before, self.after]):
            path.write_text(json.dumps(data))
        command = ["bash", "bin/compare_runs.sh"]
        if not text:
            command.append("--json")
        result = subprocess.run(command + [str(p) for p in paths], cwd=ROOT,
                                capture_output=True, text=True, timeout=8)
        return result

    def compare(self):
        result = self.run_compare()
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def assert_not_resolved(self):
        result = self.compare()
        self.assertEqual(result["summary"]["resolved_finding_count"], 0)
        self.assertEqual(result["summary"]["finding_improvement_count"], 0)
        self.assertTrue(any(row["change"] == "not_retested" for row in result["findings"]))
        return result

    def add_retest(self):
        self.after["findings"] = [finding("resolved", True)]

    def test_disappearance_never_resolves_even_with_success_and_coverage(self):
        for coverage in (None, [], [{"module_id": MODULE, "state": "complete",
                                    "execution_status": "success"}]):
            with self.subTest(coverage=coverage):
                self.after.pop("coverage", None)
                if coverage is not None:
                    self.after["coverage"] = coverage
                self.assert_not_resolved()

    def test_other_target_or_other_asset_does_not_retest_missing_finding(self):
        self.after["targets"] = ["10.0.0.0/24"]
        other = finding(after=True)
        other["id"] = "finding.other"
        other["asset"] = {"id": "asset.other", "address": "10.0.0.1"}
        self.after["findings"] = [other]
        self.after["coverage"] = [{"module_id": MODULE, "state": "complete"}]
        result = self.assert_not_resolved()
        self.assertEqual(result["summary"]["new_finding_count"], 1)

    def test_explicit_fresh_negative_retest_resolves_same_asset_and_service(self):
        self.add_retest()
        result = self.compare()
        self.assertEqual(result["findings"][0]["change"], "resolved")
        self.assertEqual(result["summary"]["resolved_finding_count"], 1)
        self.assertEqual(result["summary"]["finding_improvement_count"], 1)
        self.assertTrue(result["findings"][0]["coverage"]["complete"])

    def test_reused_id_on_other_endpoint_is_not_matched(self):
        for field, value in (("address", "192.168.1.11"), ("id", "asset.other")):
            with self.subTest(field=field):
                self.add_retest()
                self.after["findings"][0]["asset"][field] = value
                result = self.assert_not_resolved()
                self.assertEqual(result["summary"]["new_finding_count"], 1)
        for service in (None, {"transport": "udp", "port": 22}, {"transport": "tcp", "port": 23}):
            with self.subTest(service=service):
                self.add_retest()
                self.after["findings"][0]["service"] = service
                self.assert_not_resolved()

    def test_new_id_does_not_close_old_finding(self):
        self.add_retest()
        self.after["findings"][0]["id"] = "finding.different.check"
        self.assert_not_resolved()

    def test_missing_failed_partial_or_skipped_module_never_resolves(self):
        for state in ("missing", "failed", "partial", "skipped", "aborted", "unknown"):
            with self.subTest(state=state):
                self.after = manifest(True)
                self.add_retest()
                if state == "missing":
                    self.after["modules"] = []
                else:
                    self.after["modules"][0]["status"] = state
                self.after["coverage"] = [{"module_id": MODULE, "state": "complete",
                                          "execution_status": "success"}]
                self.assert_not_resolved()
        self.after = manifest(True)
        self.add_retest()
        self.after["modules"][0]["rc"] = 7
        self.assert_not_resolved()

    def test_incomplete_coverage_does_not_override_explicit_retest(self):
        self.add_retest()
        for state in ("partial", "missing_evidence", "not_run", "unknown"):
            with self.subTest(state=state):
                self.after["coverage"] = [{"module_id": MODULE, "state": state}]
                self.assert_not_resolved()

    def test_resolution_requires_new_evidence_and_provenance(self):
        for mutation in ("absent", "old", "no_hash", "wrong_source", "no_provenance", "unsafe_path"):
            with self.subTest(mutation=mutation):
                self.add_retest()
                item = self.after["findings"][0]
                if mutation == "absent":
                    item["evidence"] = []
                elif mutation == "old":
                    item["evidence"] = copy.deepcopy(self.before["findings"][0]["evidence"])
                elif mutation == "no_hash":
                    item["evidence"][0].pop("sha256")
                elif mutation == "wrong_source":
                    item["evidence"][0]["source"] = "other_module"
                elif mutation == "no_provenance":
                    item["source"].pop("provenance")
                else:
                    item["evidence"][0]["path"] = "../old.txt"
                self.assert_not_resolved()

    def test_stale_future_missing_or_invalid_timestamps_never_resolve(self):
        for stamp in ("2026-11-06T09:00:00Z", "2026-11-06T12:00:00Z",
                      "2026-02-31T11:05:00Z", "", "not-a-date"):
            with self.subTest(stamp=stamp):
                self.add_retest()
                self.after["findings"][0]["evidence"][0]["captured_at"] = stamp
                self.assert_not_resolved()
        for field in ("started_at", "finished_at"):
            with self.subTest(field=field):
                self.after = manifest(True)
                self.add_retest()
                self.after["modules"][0].pop(field)
                self.assert_not_resolved()

    def test_timezones_are_compared_as_instants(self):
        self.add_retest()
        item = self.after["findings"][0]
        item["source"]["collected_at"] = "2026-11-06T12:05:00.500+01:00"
        item["evidence"][0]["captured_at"] = "2026-11-06T06:05:00.250-05:00"
        self.assertEqual(self.compare()["summary"]["resolved_finding_count"], 1)

    def test_same_or_reversed_run_is_not_a_new_retest(self):
        for mode in ("same_id", "same_time", "reversed"):
            with self.subTest(mode=mode):
                self.after = manifest(True)
                self.add_retest()
                if mode == "same_id":
                    self.after["run_id"] = self.before["run_id"]
                elif mode == "same_time":
                    self.after["created_at"] = self.before["created_at"]
                else:
                    self.before["created_at"] = "2026-11-06T12:00:00Z"
                self.assert_not_resolved()

    def test_missing_identity_or_source_never_resolves(self):
        for field in ("id", "address"):
            with self.subTest(field=field):
                self.before = manifest()
                self.add_retest()
                self.before["findings"][0]["asset"].pop(field)
                self.after["findings"][0]["asset"].pop(field)
                self.assert_not_resolved()
        self.before = manifest()
        self.add_retest()
        for m in (self.before, self.after):
            m["findings"][0].pop("source")
        self.assert_not_resolved()

    def test_duplicate_ids_and_malformed_arrays_are_rejected(self):
        for key in ("findings", "modules", "coverage"):
            with self.subTest(key=key):
                self.after = manifest(True)
                if key == "coverage":
                    self.after[key] = [{"module_id": MODULE, "state": "complete"}] * 2
                elif key == "findings":
                    self.after[key] = [finding(after=True)] * 2
                else:
                    self.after[key] *= 2
                result = self.run_compare()
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
        for key in ("findings", "modules", "coverage"):
            for value in (False, {}, "invalid"):
                with self.subTest(key=key, value=value):
                    self.after = manifest(True)
                    self.after[key] = value
                    self.assertNotEqual(self.run_compare().returncode, 0)

    def test_existing_resolved_state_is_not_counted_as_new_improvement(self):
        self.before["findings"][0]["validation_status"] = "resolved"
        self.add_retest()
        result = self.compare()
        self.assertEqual(result["summary"]["finding_improvement_count"], 0)
        self.assertEqual(result["summary"]["resolved_finding_count"], 0)

    def test_positive_reobservation_and_content_changes_are_preserved(self):
        self.after["findings"] = [finding(after=True)]
        self.assertEqual(self.compare()["findings"][0]["change"], "unchanged")
        self.after["findings"][0]["observation"] = "SSH version changed"
        self.assertEqual(self.compare()["findings"][0]["change"], "changed")

    def test_skipping_a_failed_module_is_not_an_improvement(self):
        self.before["modules"][0]["status"] = "failed"
        self.before["modules"][0]["rc"] = 1
        self.after["modules"][0]["status"] = "skipped"
        result = self.compare()
        self.assertEqual(result["summary"]["improvement_count"], 0)

    def test_text_output_explains_unverified_resolution(self):
        self.add_retest()
        self.after["findings"][0]["evidence"] = []
        result = self.run_compare(text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("not_retested", result.stdout)
        self.assertIn("missing_fresh_evidence", result.stdout)


    def test_invalid_run_and_source_dates_do_not_silently_drop_findings(self):
        for where, field in (("run", "created_at"), ("source", "collected_at"),
                             ("module", "started_at"), ("module", "finished_at")):
            with self.subTest(where=where, field=field):
                self.after = manifest(True)
                self.add_retest()
                owner = (self.after if where == "run" else
                         self.after["findings"][0]["source"] if where == "source" else
                         self.after["modules"][0])
                owner[field] = "invalid date"
                result = self.assert_not_resolved()
                self.assertEqual(result["summary"]["total_findings_compared"], 1)

    def test_retest_requires_asset_in_both_scopes(self):
        for targets in ([], ["192.168.2.0/24"], ["192.168.1.0/24", "invalid"],
                        ["192.168.1.11/32"], ["192.168.1.0/024"]):
            with self.subTest(targets=targets):
                self.after = manifest(True)
                self.add_retest()
                self.after["targets"] = targets
                self.assert_not_resolved()
        self.after = manifest(True)
        self.add_retest()
        self.after["targets"] = ["192.168.1.10/32"]
        self.assertEqual(self.compare()["summary"]["resolved_finding_count"], 1)

    def test_complete_module_coverage_is_compatible_with_explicit_retest(self):
        self.add_retest()
        self.after["coverage"] = [{"module_id": MODULE, "state": "complete",
                                  "execution_status": "success"}]
        self.assertEqual(self.compare()["summary"]["resolved_finding_count"], 1)

    def test_relabeling_old_evidence_does_not_prove_new_measurement(self):
        self.add_retest()
        self.after["findings"][0]["evidence"][0]["sha256"] = "A" * 64
        self.assert_not_resolved()

    def test_changed_check_definition_does_not_resolve(self):
        for field in ("type", "category"):
            with self.subTest(field=field):
                self.add_retest()
                self.after["findings"][0][field] = "different_check"
                self.assert_not_resolved()
                self.before["findings"][0].pop(field)
                self.after["findings"][0].pop(field)
                self.assert_not_resolved()
                self.before = manifest()

    def test_multiple_json_documents_are_rejected_and_inputs_stay_unchanged(self):
        self.add_retest()
        self.compare()
        before = (self.base / "before.json").read_bytes()
        after = (self.base / "after.json").read_bytes()
        result = subprocess.run(["bash", "bin/compare_runs.sh", "--json",
                                 str(self.base / "before.json"), str(self.base / "after.json")],
                                cwd=ROOT, capture_output=True, timeout=8)
        self.assertEqual(result.returncode, 0)
        self.assertEqual((self.base / "before.json").read_bytes(), before)
        self.assertEqual((self.base / "after.json").read_bytes(), after)
        with (self.base / "after.json").open("ab") as output:
            output.write(b"\n{}")
        result = subprocess.run(["bash", "bin/compare_runs.sh", "--json",
                                 str(self.base / "before.json"), str(self.base / "after.json")],
                                cwd=ROOT, capture_output=True, timeout=8)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")


    def test_trailing_newlines_in_addresses_dates_and_proof_hashes_are_not_accepted(self):
        for part in ("address", "date", "hash", "target"):
            with self.subTest(part=part):
                self.before = manifest()
                self.after = manifest(True)
                self.add_retest()
                if part == "address":
                    for doc in (self.before, self.after):
                        doc["findings"][0]["asset"]["address"] += "\n"
                elif part == "date":
                    self.after["findings"][0]["evidence"][0]["captured_at"] += "\n"
                elif part == "hash":
                    self.after["findings"][0]["evidence"][0]["sha256"] += "\n"
                else:
                    self.after["targets"][0] += "\n"
                self.assert_not_resolved()


if __name__ == "__main__":
    unittest.main(verbosity=2)

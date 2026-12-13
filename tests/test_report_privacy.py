"""Shareable reports must not expose identifiers recorded in the manifest."""
import copy
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids = []
        self.links = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])


class ReportPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="report-privacy-")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.manifest = json.loads((ROOT / "tests/fixtures/findings/manifest-1.2.0.json").read_text())

    def command(self, *args):
        return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=20)

    def render(self, mode="shareable"):
        source = self.directory / "manifest.json"
        source.write_text(json.dumps(self.manifest, ensure_ascii=False))
        before = source.read_bytes()
        output = self.directory / (mode + ".html")
        result = self.command("bash", "bin/report_html.sh", "--" + mode, str(source), str(output))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(source.read_bytes(), before, "Renderer changed its source manifest")
        return output.read_text()

    def assert_hidden(self, rendered, values):
        decoded = html.unescape(rendered).casefold()
        for value in values:
            with self.subTest(secret=value):
                self.assertTrue(value.casefold() not in decoded, "Identifier leaked: " + value)
                self.assertTrue(quote(value, safe="").casefold() not in decoded, "Encoded identifier leaked: " + value)

    def test_adapter_identifiers_do_not_leak_addresses(self):
        run = self.directory / "run"
        (run / "20_portscan_nmap").mkdir(parents=True)
        shutil.copyfile(ROOT / "tests/fixtures/findings/adapters/nmap-portscan-positive.gnmap",
                        run / "20_portscan_nmap/fast.gnmap")
        result = self.command("bash", "bin/findings_from_modules.sh", "--collected-at",
                              "2026-07-30T12:05:00Z", str(run), "192.0.2.0/24")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.manifest["findings"] = json.loads((run / "findings.json").read_text())
        findings = self.manifest["findings"]
        self.manifest["summary"]["findings"] = {
            "total_count": len(findings), "scored_count": 0, "unscored_count": len(findings),
            "by_severity": {key: sum(f["severity"] == key for f in findings) for key in
                            ("informational", "low", "medium", "high", "critical", "unknown")},
            "by_confidence": {key: sum(f["confidence"] == key for f in findings) for key in ("low", "medium", "high")}}
        secrets = {f["asset"]["address"] for f in findings}
        secrets.update(f["id"] for f in findings)
        secrets.update(e["id"] for f in findings for e in f["evidence"])
        private = self.render("private")
        for secret in secrets:
            self.assertIn(secret, private)
        shared = self.render()
        self.assert_hidden(shared, secrets | {"web-01.example.invalid"})
        self.assertIn("TCP/443", shared)
        self.assertIn("VULNERABLE synthetic label", shared)
        self.assertIn("Copie à contrôler avant transmission", shared)
        self.assertNotIn("Rapport privé · données sensibles", shared)
        for report in (private, shared):
            self.assertIn("Aucune action prioritaire identifiée", report)
            self.assertIn("Aucun contrôle enregistré", report)
            self.assertNotIn("Tous les contrôles enregistrés sont terminés", report)
            self.assertNotIn('<ol class="priority-list">', report)
            self.assertNotIn('<div class="action-group">', report)
            self.assertEqual(report.count('<article class="finding '), len(findings))
            links = Links(report)
            for href in links.links:
                if href.startswith("#"):
                    self.assertIn(href[1:], links.ids)

    def test_only_open_actions_reach_decision_sections(self):
        item = self.manifest["findings"][0]
        self.assertIn("À confirmer", self.render().split('id="couverture"')[0])
        for state, label in (("resolved", "Résolu"), ("accepted_risk", "Risque accepté"),
                             ("false_positive", "Faux positif")):
            with self.subTest(state=state):
                item["validation_status"] = state
                rendered = self.render()
                self.assertIn("Aucune action prioritaire identifiée", rendered)
                self.assertNotIn('<div class="action-group">', rendered)
                self.assertIn(label, rendered)
                self.assertIn(item["title"], rendered)

    def test_shared_copy_does_not_replace_private_file(self):
        source = self.directory / "manifest.json"
        source.write_text(json.dumps(self.manifest))
        private = self.directory / "report.html"
        private.write_text("original")
        for destination in (private, source):
            before = destination.read_bytes()
            result = self.command("bash", "bin/report_html.sh", "--shareable", str(source), str(destination))
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(destination.read_bytes(), before)

    def test_known_identifiers_are_scrubbed_from_free_text(self):
        finding = self.manifest["findings"][0]
        secrets = [finding["id"], finding["evidence"][0]["id"], finding["asset"]["id"],
                   finding["asset"]["address"], finding["asset"]["hostname"], finding["scope"]["target"],
                   finding["evidence"][0]["path"], self.manifest["paths"]["output"], self.manifest["run_id"]]
        text = "Revoir " + " ; ".join(secrets) + " <script>alert('fixture')</script>"
        for key in ("title", "observation", "impact"):
            finding[key] = text
        for key in ("action", "rationale", "change_risk", "compensating_control", "verification"):
            finding["remediation"][key] = text
        finding["remediation"]["prerequisites"] = [text]
        finding["limitations"] = [text]
        finding["source"].update(tool=text, tool_version=text, module=text, collected_at=text)
        finding["scoring"].update(rationale=text, source=text, method_version=text)
        finding["evidence"][0].update(source=text, captured_at=text)
        self.manifest["modules"] = [{"id": text, "name": text, "status": "failed", "rc": 1,
                                      "duration_seconds": 1, "output_path": "private/path", "reason": text}]
        for key in ("created_at", "profile", "version", "commit"):
            self.manifest[key] = text
        shared = self.render()
        self.assert_hidden(shared, secrets)
        self.assertIn("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N", shared)
        self.assertIn("Gravité Moyenne", shared)
        self.assertIn("Revoir", shared)
        self.assertIn("&lt;script&gt;", shared)
        self.assertNotIn("<script>", shared)

    def test_ipv6_case_and_encoded_references(self):
        finding = self.manifest["findings"][0]
        address = "2001:db8:abcd::42"
        host = "Private-Host.example.invalid"
        finding["asset"].update(address=address, hostname=host)
        finding["id"] = "finding.ipv6.2001:db8:abcd::42"
        finding["evidence"][0]["id"] = "evidence." + address
        finding["references"] = ["https://[" + address.upper() + "]/private", "https://" + host.upper() + "/check",
                                   "https://example.invalid/check?asset=" + quote(address, safe=""),
                                   "https://www.rfc-editor.org/rfc/rfc7525"]
        finding["observation"] = address.upper() + " " + host.lower()
        shared = self.render()
        self.assert_hidden(shared, [address, host])
        links = Links(shared)
        self.assertIn("https://www.rfc-editor.org/rfc/rfc7525", links.links)
        self.assertFalse(any("masqu" in link for link in links.links))

    def test_masking_handles_control_characters_and_multiple_batches(self):
        finding = self.manifest["findings"][0]
        address = finding["asset"]["address"]
        finding["limitations"] = [f"Texte {index:03d} {address}" for index in range(260)]
        for separator in (" ; ", "\u001f"):
            with self.subTest(separator=separator):
                finding["impact"] = f"Attention{separator}{address}"
                shared = self.render()
                self.assert_hidden(shared, [address])
                self.assertIn(f"Attention{separator}[masqué]", shared)
                self.assertIn("Texte 000 [masqué]", shared)
                self.assertIn("Texte 259 [masqué]", shared)

    def test_literal_matching_and_overlapping_addresses(self):
        first, second = self.manifest["findings"]
        first["asset"].update(address="192.0.2.1", hostname="a+b[1].example.invalid")
        second["asset"].update(address="192.0.2.10")
        first["observation"] = "192.0.2.10 192.0.2.1 a+b[1].example.invalid 192X0X2X1"
        shared = self.render()
        self.assert_hidden(shared, ["192.0.2.1", "192.0.2.10", "a+b[1].example.invalid"])
        self.assertIn("192X0X2X1", shared)

    def test_generated_aliases_do_not_cascade_or_collide(self):
        first, second = self.manifest["findings"]
        first["asset"].update(id="Actif 2", address="192.0.2.10", hostname="Actif")
        second["asset"].update(id="Actif 1", address="192.0.2.11")
        first["evidence"][0]["id"] = "Preuve 2"
        second["evidence"][0]["id"] = "Preuve 1"
        shared = self.render()
        self.assertIn("Actif 1", shared)
        self.assertIn("Actif 2", shared)
        finding_ids = re.findall(r'· <code>(Constat \d+)</code>', shared)
        self.assertEqual(len(set(finding_ids)), 2)
        evidence_ids = re.findall(r'<li><strong>(Preuve \d+)</strong>', shared)
        self.assertEqual(len(set(evidence_ids)), 2)
        links = Links(shared)
        self.assertEqual(len(links.ids), len(set(links.ids)))
        for href in links.links:
            if href.startswith("#"):
                self.assertIn(href[1:], links.ids)

    def test_private_report_and_source_remain_complete(self):
        original = copy.deepcopy(self.manifest)
        private_before = self.render("private")
        self.render()
        self.assertEqual(self.render("private"), private_before)
        self.assertEqual(self.manifest, original)
        self.assertIn("192.0.2.10", private_before)
        self.assertIn("finding.synthetic.tls-legacy.001", private_before)
        self.assertIn("synthetic-tls-check.json", private_before)

    def test_enum_word_identifiers_preserve_severity_and_actions(self):
        finding = self.manifest["findings"][0]
        finding["asset"].update(id="short_term", hostname="medium")
        finding["observation"] = "Vérifier medium avant intervention."
        shared = self.render()
        self.assertIn("Gravité Moyenne", shared)
        self.assertIn("Confiance Moyenne", shared)
        self.assertIn("Court terme", shared)
        self.assertIn("Vérifier [masqué] avant intervention.", shared)
        self.assertIn("5.3/10", shared)

    def test_evidence_fingerprints_are_removed_from_shared_copy(self):
        fingerprint = "a" * 64
        finding = self.manifest["findings"][0]
        finding["evidence"][0]["sha256"] = fingerprint
        finding["observation"] = "Preuve " + fingerprint
        self.assertIn(fingerprint, self.render("private"))
        self.assert_hidden(self.render(), [fingerprint])

    def test_aliases_are_stable_when_findings_are_reordered(self):
        before = self.render()
        self.manifest["findings"].reverse()
        self.assertEqual(self.render(), before)

    def test_malformed_display_fields_fail_without_replacing_report(self):
        for mutate in (lambda m: m.update(profile={"192.0.2.99": "secret"}),
                       lambda m: m.update(targets=[{"192.0.2.99": "secret"}]),
                       lambda m: m.update(modules=[{"id": {"192.0.2.99": "secret"}}]),
                       lambda m: m["summary"].update(total_duration_seconds={"192.0.2.99": "secret"})):
            with self.subTest(mutate=mutate):
                manifest = copy.deepcopy(self.manifest)
                mutate(manifest)
                source = self.directory / "invalid.json"
                source.write_text(json.dumps(manifest))
                output = self.directory / "existing.html"
                output.write_text("previous safe report")
                result = self.command("bash", "bin/report_html.sh", "--shareable", str(source), str(output))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(output.read_text(), "previous safe report")
                self.assertEqual(list(self.directory.glob("*.tmp.*")), [])

    def test_legacy_manifest_without_findings_still_works(self):
        self.manifest["schema_version"] = "1.1.0"
        self.manifest.pop("findings")
        self.manifest.pop("findings_schema_version")
        self.manifest["profile"] = "fast"
        shared = self.render()
        self.assertNotIn("192.0.2.0", shared)
        self.assertIn("Périmètre 1", shared)
        self.assertIn("Aucun constat structuré", shared)


if __name__ == "__main__":
    unittest.main(verbosity=2)

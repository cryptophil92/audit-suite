"""Preparation must treat module scripts as inert files, including over HTTP."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request


class PreparationSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="plan-safety-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        shutil.copytree(Path(__file__).resolve().parents[1], self.root,
                        ignore=shutil.ignore_patterns(".git", "output", "logs", "tmp", "history", "__pycache__"))
        self.marker = self.root / "SCRIPT_EXECUTED"
        self.module = self.root / "modules/10_network_discovery.sh"
        self.sentinel = "printf 'sourced\\n' >> " + shlex.quote(str(self.marker)) + "\n"
        self.module.write_text(self.sentinel + self.module.read_text())

    def command(self, *args):
        return subprocess.run(args, cwd=self.root, text=True, capture_output=True, timeout=20)

    def plan(self, category="10_network_discovery.sh"):
        return self.command("bash", "bin/plan_json.sh", "--targets", "192.168.1.1",
                            "--categories", category)

    def assert_inert(self):
        self.assertFalse(self.marker.exists(), "Preparation executed module shell code")

    def test_plan_does_not_source_selected_module(self):
        result = self.plan()
        self.assertEqual(result.returncode, 0, result.stderr)
        json.loads(result.stdout)
        self.assert_inert()

    def test_all_plan_does_not_source_modules(self):
        result = self.plan("all")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_inert()

    def test_prefixed_name_is_supported_and_other_paths_are_rejected(self):
        self.assertEqual(self.plan("modules/10_network_discovery.sh").returncode, 0)
        for token in ("/modules/10_network_discovery.sh", "modules/modules/10_network_discovery.sh",
                      "modules\\10_network_discovery.sh", "./modules/10_network_discovery.sh",
                      "10_network_discovery.sh,99_unregistered.sh"):
            with self.subTest(token=token):
                self.assertNotEqual(self.plan(token).returncode, 0)
                self.assert_inert()

    def test_catalogue_does_not_source_modules(self):
        result = self.command("bash", "bin/modules_json.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["count"], 10)
        self.assert_inert()

    def test_preflight_does_not_source_modules(self):
        result = self.command("bash", "-c", 'source core/lib_preflight.sh; preflight_run "10_network_discovery.sh"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_inert()

    def test_dry_run_does_not_source_modules(self):
        result = self.command("bash", "audit.sh", "--dry-run", "--targets", "192.168.1.1",
                              "--categories", "10_network_discovery.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_inert()

    def test_path_traversal_is_rejected_without_execution(self):
        (self.root / "bin/plan_sentinel.sh").write_text(self.sentinel)
        for token in ("../bin/plan_sentinel.sh", "modules/../bin/plan_sentinel.sh"):
            with self.subTest(token=token):
                self.assertNotEqual(self.plan(token).returncode, 0)
                self.assert_inert()

    def test_unregistered_module_is_rejected_without_execution(self):
        (self.root / "modules/99_unregistered.sh").write_text(self.sentinel)
        self.assertNotEqual(self.plan("99_unregistered.sh").returncode, 0)
        self.assert_inert()

    def assert_preparation_rejected(self):
        for result in (self.plan(), self.plan("all"), self.command("bash", "bin/modules_json.sh")):
            self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assert_inert()

    def test_invalid_catalogue_fails_closed(self):
        path = self.root / "etc/module-catalog.json"
        original = path.read_text()
        duplicate = json.loads(original)
        duplicate["modules"].append(duplicate["modules"][0])
        invalid_entries = []
        for key, value in (("path", "modules/../bin/plan_sentinel.sh"), ("selectable", "true"),
                           ("name", "../10_network_discovery.sh"), ("display_name", "injected|field")):
            changed = json.loads(original)
            changed["modules"][0][key] = value
            invalid_entries.append(json.dumps(changed))
        for value in ("", "{", "null", "[]", json.dumps(duplicate), original + original, *invalid_entries):
            with self.subTest(catalogue=value[:80]):
                path.write_text(value)
                self.assert_preparation_rejected()
        path.unlink()
        self.assert_preparation_rejected()

    def test_special_catalogue_files_are_rejected(self):
        path = self.root / "etc/module-catalog.json"
        saved = self.root / "catalogue-copy.json"
        path.rename(saved)
        path.symlink_to(saved)
        self.assert_preparation_rejected()
        path.unlink()
        os.mkfifo(path)
        self.assert_preparation_rejected()

    def test_special_module_files_are_rejected(self):
        saved = self.root / "module-copy.sh"
        self.module.rename(saved)
        self.module.symlink_to(saved)
        self.assert_preparation_rejected()
        self.module.unlink()
        os.mkfifo(self.module)
        self.assert_preparation_rejected()
        self.module.unlink()
        self.assert_preparation_rejected()

    def test_symlinked_module_directory_is_rejected(self):
        directory = self.root / "modules"
        saved = self.root / "module-copy"
        directory.rename(saved)
        directory.symlink_to(saved, target_is_directory=True)
        self.assert_preparation_rejected()

    def test_catalogue_matches_literal_module_contracts(self):
        # Parse only literal declarations; never execute a module to check metadata.
        validation = self.command("jq", "-es", "-f", "schemas/module-catalog-1.0.0.validator.jq", "etc/module-catalog.json")
        self.assertEqual(validation.returncode, 0, validation.stderr + validation.stdout)
        catalogue = json.loads((self.root / "etc/module-catalog.json").read_text())
        for entry in catalogue["modules"]:
            literals = {}
            for line in (self.root / entry["path"]).read_text().splitlines():
                if not line.startswith("MOD_") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                literals[key] = shlex.split(value.strip("()"))
            with self.subTest(module=entry["name"]):
                for field, key in (("id", "MOD_ID"), ("display_name", "MOD_NAME"),
                                   ("maturity", "MOD_MATURITY"), ("intrusiveness", "MOD_INTRUSIVENESS"),
                                   ("limitations", "MOD_LIMITATIONS")):
                    self.assertEqual(entry[field], literals[key][0])
                self.assertEqual(entry["selectable"], literals["MOD_SELECTABLE"] == ["1"])
                for field, key in (("capabilities", "MOD_CAPABILITIES"), ("privileges", "MOD_PRIVILEGES")):
                    self.assertEqual(entry[field], literals[key])
                self.assertEqual(entry["requirements"]["commands"], literals["MOD_REQUIRES"])
                self.assertEqual(entry["requirements"]["raw_socket_profiles"], literals.get("MOD_RAW_SOCKET_PROFILES", []))
                self.assertEqual(entry["requirements"]["raw_socket_for_udp"], literals.get("MOD_RAW_SOCKET_FOR_UDP") == ["1"])
                self.assertEqual(entry["requirements"]["degraded_fallback"], (literals.get("MOD_RAW_SOCKET_FALLBACK") or [None])[0])
                self.assertEqual(entry["skip_option"], (literals.get("MOD_SKIP_OPTION") or [None])[0])
        self.assert_inert()

    def test_http_preparation_is_inert(self):
        server = subprocess.Popen([sys.executable, "-u", "-c",
            "import sys; sys.path.insert(0,'api'); from server import create_server; s=create_server('127.0.0.1',0); "
            "s.quiet=True; print(s.server_port,flush=True); s.serve_forever()"],
            cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        def stop():
            server.terminate()
            server.communicate(timeout=5)
        self.addCleanup(stop)
        port = int(server.stdout.readline())
        for endpoint in ("/api/modules", "/api/plan?" + urllib.parse.urlencode({
                "targets": "192.168.1.1", "categories": "10_network_discovery.sh"})):
            with self.subTest(endpoint=endpoint):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{endpoint}", timeout=20) as response:
                    self.assertEqual(response.status, 200)
                    json.load(response)
                self.assert_inert()
        (self.root / "bin/plan_sentinel.sh").write_text(self.sentinel)
        for token in ("../bin/plan_sentinel.sh", "modules/../bin/plan_sentinel.sh"):
            endpoint = "/api/plan?" + urllib.parse.urlencode({"targets": "192.168.1.1", "categories": token})
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(f"http://127.0.0.1:{port}{endpoint}", timeout=20)
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
            self.assert_inert()


if __name__ == "__main__":
    unittest.main(verbosity=2)

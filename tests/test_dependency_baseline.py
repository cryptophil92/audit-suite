#!/usr/bin/env python3
"""Reject known-old tools and incomplete security upgrades without network I/O."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("toolchain_check", ROOT / "bin/check_toolchain.py")
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


class DependencyBaselineTests(unittest.TestCase):
    def test_known_old_python_releases_fail(self):
        for value in ("3.10.22", "3.11.18", "3.12.10", "3.12.15", "3.13.17", "3.14.8", "3.14.9", "3.15.1"):
            with self.subTest(value=value):
                self.assertFalse(check.accepted("python", value))

    def test_corrected_supported_python_branches_pass(self):
        for value in ("3.12.16", "3.13.18", "3.14.10", "3.15.2"):
            with self.subTest(value=value):
                self.assertTrue(check.accepted("python", value))

    def test_known_old_node_releases_fail(self):
        for value in ("20.20.1", "22.23.3", "24.17.0", "24.21.0", "24.22.0", "26.12.0"):
            with self.subTest(value=value):
                self.assertFalse(check.accepted("node", value))

    def test_corrected_node_releases_pass(self):
        for value in ("22.23.4", "24.22.1", "26.12.1"):
            self.assertTrue(check.accepted("node", value))

    def test_prereleases_suffixes_and_future_unreviewed_branches_fail(self):
        for value in ("24.22.1-rc1", "v24.22.1", "27.0.0", "999.0.0", "24.22.1; touch bad"):
            self.assertFalse(check.accepted("node", value))

    def test_latest_python_does_not_mask_old_transitive_expat(self):
        pins = check.read_pins(ROOT / "etc/toolchain.env")
        with mock.patch.object(check, "probe", side_effect=lambda name: ({"python": "3.12.16", "expat": "2.9.0", "jq": "1.8.2"}[name], None)):
            rows = check.inspect(pins, False, False)
        self.assertEqual([row["tool"] for row in rows if row["status"] == "fail"], ["expat"])

    def test_old_jq_ruby_and_nmap_fail(self):
        for tool, old, new in (("jq", "1.8.1", "1.8.2"), ("nmap", "7.991", "7.993"), ("addressable", "2.9.0", "2.9.1"),
                               ("ruby", "3.3.8", "3.3.13"), ("expat", "2.9.0", "2.10.0")):
            with self.subTest(tool=tool):
                self.assertFalse(check.accepted(tool, old))
                self.assertTrue(check.accepted(tool, new))

    def test_missing_command_is_not_a_pass(self):
        with mock.patch.object(check.shutil, "which", return_value=None):
            self.assertEqual(check.probe("node"), (None, "missing"))

    def test_failed_command_cannot_forge_a_good_version(self):
        output = subprocess.CompletedProcess([], 9, "v24.22.1\n", "")
        with mock.patch.object(check.shutil, "which", return_value="/fixture/node"), mock.patch.object(check.subprocess, "run", return_value=output):
            self.assertEqual(check.probe("node"), (None, "unrecognized_version"))

    def test_probe_timeout_is_a_failure(self):
        with mock.patch.object(check.shutil, "which", return_value="/fixture/node"), mock.patch.object(check.subprocess, "run", side_effect=subprocess.TimeoutExpired("node", 5)):
            self.assertEqual(check.probe("node"), (None, "unreadable_version"))

    def test_real_path_override_is_detected_without_running_tests(self):
        with tempfile.TemporaryDirectory() as temp:
            node = Path(temp) / "node"
            node.write_text("#!/bin/sh\nprintf 'v24.17.0\\n'\n")
            node.chmod(0o700)
            result = subprocess.run([sys.executable, str(ROOT / "bin/check_toolchain.py"), "--exact", "--json"],
                                    env={**os.environ, "PATH": temp + os.pathsep + os.environ["PATH"]},
                                    capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 1)
        self.assertIn("24.17.0", result.stdout)
        self.assertIn("below_reviewed_baseline", result.stdout)

    def test_configuration_is_data_and_duplicate_keys_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "toolchain.env"
            for content in ("NODE_VERSION=$(touch marker)\n", "NODE_VERSION=24.22.1\nNODE_VERSION=24.17.0\n"):
                path.write_text(content)
                with self.assertRaises(ValueError):
                    check.read_pins(path)
            self.assertFalse((Path(temp) / "marker").exists())

    def test_installer_rejects_tampered_download_before_extraction(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "bin").mkdir()
            (root / "etc").mkdir()
            (root / "commands").mkdir()
            (root / "bin/ci_install_tools.sh").write_bytes((ROOT / "bin/ci_install_tools.sh").read_bytes())
            (root / "etc/toolchain.env").write_bytes((ROOT / "etc/toolchain.env").read_bytes())
            curl = root / "commands/curl"
            curl.write_text('#!/bin/bash\nwhile (( $# )); do if [[ $1 == --output ]]; then printf tampered > "$2"; exit 0; fi; shift; done\nexit 2\n')
            curl.chmod(0o700)
            tar = root / "commands/tar"
            tar.write_text('#!/bin/sh\ntouch "$EXTRACT_MARKER"\nexit 99\n')
            tar.chmod(0o700)
            marker = root / "extracted"
            result = subprocess.run(["bash", str(root / "bin/ci_install_tools.sh")],
                                    env={**os.environ, "PATH": str(root / "commands") + os.pathsep + os.environ["PATH"],
                                         "AUDIT_SUITE_TOOLCHAIN_DIR": str(root / "installed"), "EXTRACT_MARKER": str(marker)},
                                    capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("FAILED", result.stdout)
            self.assertFalse(marker.exists())
            self.assertEqual(list((root / "installed/bin").iterdir()), [])

    def test_offline_installer_refuses_bad_cache_and_never_uses_network(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cache = root / "cache"
            cache.mkdir()
            marker = root / "curl-called"
            curl = root / "curl"
            curl.write_text('#!/bin/sh\ntouch "$MARKER"\nexit 99\n')
            curl.chmod(0o700)
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                       MARKER=str(marker), AUDIT_SUITE_INPUT_CACHE=str(cache),
                       AUDIT_SUITE_TOOLCHAIN_DIR=str(root / "private"))
            def run():
                res = subprocess.run(["bash", str(ROOT / "bin/ci_install_tools.sh")],
                                     capture_output=True, text=True, env=env, timeout=15)
                self.assertNotEqual(res.returncode, 0)
                self.assertFalse(marker.exists())
                return res.stdout + res.stderr
            self.assertIn("invalid cached input", run())
            archive = cache / "expat.tar.xz"
            archive.symlink_to(curl)
            self.assertIn("invalid cached input", run())
            archive.unlink()
            archive.write_bytes(b"synthetic wrong input")
            self.assertIn("FAILED", run())

    def test_installer_never_sources_the_lock_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "bin").mkdir()
            (root / "etc").mkdir()
            script = root / "bin/ci_install_tools.sh"
            script.write_bytes((ROOT / "bin/ci_install_tools.sh").read_bytes())
            pins = (ROOT / "etc/toolchain.env").read_text()
            for extra in ("touch forbidden", "NODE_VERSION=24.22.1", "NODE_VERSION=0"):
                (root / "etc/toolchain.env").write_text(pins + "\n" + extra + "\n")
                result = subprocess.run(["bash", str(script), "--invalid"], cwd=root,
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Invalid or incomplete toolchain.env", result.stderr)
                self.assertFalse((root / "forbidden").exists())

    def test_installer_rejects_a_prefix_resolving_to_root(self):
        result = subprocess.run(["bash", str(ROOT / "bin/ci_install_tools.sh")],
                                env={**os.environ, "AUDIT_SUITE_TOOLCHAIN_DIR": "/."},
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_version_files_and_checksum_pins_are_complete(self):
        pins = check.read_pins(ROOT / "etc/toolchain.env")
        self.assertEqual((ROOT / ".python-version").read_text().strip(), pins["PYTHON_VERSION"])
        self.assertEqual((ROOT / ".nvmrc").read_text().strip(), pins["NODE_VERSION"])
        for tool in ("PYTHON", "NODE", "EXPAT", "JQ", "SHELLCHECK", "NMAP", "RUBY", "ADDRESSABLE", "PUBLIC_SUFFIX", "WHATWEB"):
            keys = [key for key in pins if key.startswith(tool + "_") and key.endswith("_SHA256")]
            self.assertEqual(len(keys), 1)
            self.assertRegex(pins[keys[0]], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()

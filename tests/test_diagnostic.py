"""Vérification hors ligne du diagnostic avec versions et commandes factices."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
import diagnostic


class FirstInstallationTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="diagnostic-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.pins = self.root / "etc/toolchain.env"
        self.pins.parent.mkdir()
        shutil.copyfile(ROOT / "etc/toolchain.env", self.pins)
        versions = diagnostic.check_toolchain.read_pins(self.pins)
        self.versions = {k[:-8].lower(): (v, None) for k, v in versions.items()
                         if k.endswith("_VERSION")}
        for name in diagnostic.INTERFACE_FILES:
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("fixture", encoding="utf-8")
        self.commands = {"bash", "timeout", "tar", "gzip"}
        self.timeout = subprocess.CompletedProcess("timeout", 0, b"timeout (GNU coreutils) 9.5")
        self.tools = []

    def probe(self, tool):
        self.tools.append(tool)
        return self.versions[tool]

    def run_diagnostic(self, exact=False):
        stream = StringIO()
        with patch.object(diagnostic, "ROOT", self.root), \
             patch.object(sys, "platform", "linux"), \
             patch.object(diagnostic.check_toolchain, "probe", side_effect=self.probe), \
             patch.object(shutil, "which", side_effect=lambda name: name in self.commands), \
             patch.object(subprocess, "run", return_value=self.timeout) as command, \
             redirect_stdout(stream), redirect_stderr(stream):
            status = diagnostic.diagnostic(exact)
            for call in command.call_args_list:
                self.assertEqual(call.args[0], ["timeout", "--version"])
        return status, stream.getvalue()

    def test_default_checks_only_reviewed_base_and_reads_existing_files(self):
        def contents():
            return {p.relative_to(self.root): p.read_bytes() if p.is_file() else None
                    for p in self.root.rglob("*")}

        before = contents()
        code, output = self.run_diagnostic()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.tools, ["python", "expat", "jq"])
        self.assertIn("Interface · prérequis réunis", output)
        self.assertIn("[NON VÉRIFIÉ]", output)
        self.assertEqual(contents(), before)

    def test_absent_command_and_non_gnu_timeout_are_explained(self):
        self.commands.remove("gzip")
        self.timeout.stdout = b"other implementation"
        code, output = self.run_diagnostic()
        self.assertEqual(code, 1)
        self.assertIn("gzip absent", output)
        self.assertIn("GNU timeout requis", output)
        self.assertIn("Interface · bloquée", output)

    def test_baseline_is_enforced_even_for_the_exact_profile(self):
        self.versions.update(expat=("2.8.0", None), jq=(None, "unrecognized_version"))
        for exact in (False, True):
            with self.subTest(exact=exact):
                code, output = self.run_diagnostic(exact)
                self.assertEqual(code, 1)
                self.assertIn("Seuil non atteint", output)
                self.assertIn("Version non reconnue", output)
                self.assertIn("Socle · bloqué", output)

    def test_interface_failure_does_not_hide_core_success(self):
        (self.root / "web/app.js").unlink()
        code, output = self.run_diagnostic()
        self.assertEqual(code, 1)
        self.assertIn("web/app.js absent", output)
        self.assertIn("Socle · conforme", output)
        self.assertIn("Interface · bloquée", output)

    def test_unsupported_python_branch_and_missing_expat_have_distinct_guidance(self):
        self.versions.update(python=("3.7.1", None), expat=(None, "missing"))
        code, output = self.run_diagnostic()
        self.assertEqual(code, 1)
        self.assertIn("Branche non reconnue", output)
        self.assertIn("pyexpat", output)

    def test_newer_patch_can_pass_minimum_and_fail_exact(self):
        self.versions["python"] = ("3.12.99", None)
        self.assertEqual(self.run_diagnostic()[0], 0)
        code, output = self.run_diagnostic(exact=True)
        self.assertEqual(code, 1)
        self.assertIn("Socle · conforme", output)
        self.assertIn("Version différente", output)
        self.assertIn("Versions de livraison · non conformes", output)

    def test_exact_includes_all_reviewed_tools_and_transitive_dependencies(self):
        code, output = self.run_diagnostic(exact=True)
        self.assertEqual(code, 0, output)
        self.assertEqual(set(self.tools), set(diagnostic.check_toolchain.MINIMUMS))
        self.assertIn("Versions de livraison · conformes", output)
        self.versions["resolv"] = (None, "missing")
        code, output = self.run_diagnostic(exact=True)
        self.assertEqual(code, 1)
        self.assertIn("resolv · version non vérifiée", output)

    def test_invalid_configuration_stops_the_check(self):
        self.pins.write_text("invalid\n", encoding="utf-8")
        code, output = self.run_diagnostic()
        self.assertEqual(code, 2)
        self.assertIn("etc/toolchain.env", output)
        self.assertFalse(self.tools)

    @unittest.skipUnless(os.name == "posix", "Test du point d’entrée Bash sous Linux")
    def test_shell_entry_point_without_python_never_installs(self):
        bash = shutil.which("bash")
        for args, expected, message in (
            ([], 1, "python3 est absent"), (["--exact"], 1, "python3 est absent"),
            (["--help"], 0, "hors ligne"), (["--install"], 2, "Usage"),
            (["--targets", "interdit"], 2, "Usage"),
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [bash, str(ROOT / "bin/diagnostic.sh"), *args], cwd=self.root,
                    env={"PATH": str(self.root)}, stdin=subprocess.DEVNULL,
                    capture_output=True, encoding="utf-8", timeout=5,
                )
                self.assertEqual(result.returncode, expected, result)
                self.assertIn(message, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()

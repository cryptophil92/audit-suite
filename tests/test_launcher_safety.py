"""Vérifie le lanceur dans un dépôt jetable ne contenant que deux modules factices."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIRST = "10_network_discovery.sh"
SECOND = "20_portscan_nmap.sh"
ARGS = ["--profile", "fast", "--targets", "127.0.0.1, 127.0.0.2",
        "--categories", f"{FIRST},{SECOND}"]
CONFIRM = "--confirm-authorized"


@unittest.skipUnless(os.name == "posix", "Nécessite le terminal et les signaux POSIX")
class LauncherSafetyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="launcher-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("core", "etc", "schemas"):
            shutil.copytree(ROOT / name, self.root / name)
        for name in ("audit.sh", "VERSION"):
            shutil.copy(ROOT / name, self.root)
        for name in ("modules", "bin"):
            (self.root / name).mkdir()
        catalogue = json.loads((self.root / "etc/module-catalog.json").read_text(encoding="utf-8"))
        catalogue["modules"] = [m for m in catalogue["modules"] if m["name"] in (FIRST, SECOND)]
        self.write("etc/module-catalog.json", json.dumps(catalogue))
        shutil.copy(ROOT / "bin/finalize_reports.sh", self.root / "bin")
        self.write("core/lib_detect.sh", "detect_env() { :; }\n")
        with (self.root / "core/lib_menu.sh").open("a", encoding="utf-8") as menu:
            menu.write("\n_has() { return 1; }\n")
        self.module(FIRST, "printf 'first\\n' >> started")
        self.module(SECOND, "printf 'second\\n' >> started")
        self.write("bin/findings_from_modules.sh", "printf '[]\\n' > \"$RUN_DIR/findings.json\"\n")
        self.write("bin/report_html.sh", """
echo html > "$RUN_DIR/report.html"
echo "$RUN_DIR/report.html"
""")
        self.write("bin/report_pack.sh", """
echo private > "$RUN_DIR/test_PRIVATE_report_pack.tar.gz"
echo "$RUN_DIR/test_PRIVATE_report_pack.tar.gz"
""")
        self.command = ["bash", "audit.sh", "--run-id", "test"]
        self.env = dict(os.environ, AUDIT_HISTORY_DIR="history",
                        AUDIT_PREFLIGHT_FORCE_RAW_SOCKET="1",
                        AUDIT_PREFLIGHT_FORCE_MISSING_COMMANDS="ip python3",
                        AUDIT_PREFLIGHT_FORCE_AVAILABLE_COMMANDS="nmap")
        self.env.pop("AUDIT_FINDINGS_FILE", None)
        self.output = self.root / "output/test"

    def write(self, name, content):
        (self.root / name).write_text(content, encoding="utf-8")

    def module(self, name, body, requires=""):
        self.write("modules/" + name, f"""
MOD_ID="{name[:-3]}"
MOD_NAME="Tâche factice"
MOD_TIMEOUT=30
MOD_REQUIRES=({requires})
mod_pre() {{ :; }}
mod_run() {{ {body}; }}
mod_post() {{ :; }}
""")

    def launch(self, *args, tty_input=None):
        if tty_input is None:
            return subprocess.run(self.command + list(args), cwd=self.root, env=self.env,
                                  text=True, capture_output=True, timeout=30, input="OUI\n")
        master, slave = os.openpty()
        try:
            os.write(master, tty_input.encode())
            return subprocess.run(self.command + list(args), cwd=self.root, env=self.env,
                                  text=True, capture_output=True, timeout=30, stdin=slave)
        finally:
            os.close(slave)
            os.close(master)

    def manifest(self):
        return json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))

    def assert_no_launch(self, result):
        self.assertEqual(result.returncode, 2, result)
        for path in ("started", "output", "logs", "history", "tmp"):
            self.assertFalse((self.root / path).exists(), path)

    def test_piped_answer_or_incomplete_arguments_never_authorize_execution(self):
        for args in ([], ARGS, ARGS[2:] + [CONFIRM], ARGS[:2] + ARGS[4:] + [CONFIRM],
                     ARGS[:4] + [CONFIRM], ARGS + ["--run-id", "_DEMO", CONFIRM]):
            with self.subTest(args=args):
                self.assert_no_launch(self.launch(*args))

    def test_every_interactive_step_can_cancel(self):
        answers = ["fast", "127.0.0.1", FIRST, "oui", "OUI"]
        for index in range(len(answers)):
            with self.subTest(index=index):
                self.assert_no_launch(self.launch(tty_input="\n".join(answers[:index] + ["", ""])))

    def test_explicit_interactive_confirmation(self):
        result = self.launch(tty_input=f"fast\n127.0.0.1\n{FIRST}\noui\nOUI\n")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Périmètre", result.stderr)
        self.assertIn("Cibles (1) · 127.0.0.1", result.stderr)
        self.assertEqual(self.manifest()["summary"]["status"], "success")

    def test_unavailable_preflight_cannot_start(self):
        self.env["AUDIT_PREFLIGHT_FORCE_MISSING_COMMANDS"] += " nmap"
        result = self.launch(*ARGS, CONFIRM)
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("Aucun contrôle réalisable", result.stdout)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / "started").exists())

    def test_skipped_and_completed_is_partial(self):
        self.module(SECOND, "exit 1", "missing_fake_requirement")
        result = self.launch(*ARGS, CONFIRM)
        self.assertEqual(result.returncode, 3, result)
        self.assertIn("1 sur 2", result.stdout)
        self.assertEqual(self.manifest()["summary"]["status"], "partial")
        self.assertEqual(self.manifest()["targets"], ["127.0.0.1", "127.0.0.2"])

    def test_failed_module_is_not_success(self):
        self.module(FIRST, "return 7")
        result = self.launch(*ARGS, CONFIRM)
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(self.manifest()["summary"]["status"], "failed")

    def test_export_failure_preserves_html_and_history(self):
        self.write("bin/report_pack.sh", "exit 6\n")
        result = self.launch(*ARGS, CONFIRM)
        self.assertEqual(result.returncode, 4, result)
        self.assertIn("output/test/report.html", result.stdout)
        self.assertIn("bash bin/report_pack.sh output/test/manifest.json", result.stderr)
        self.assertNotIn("bash bin/report_html.sh", result.stderr)
        self.assertTrue((self.root / "history/latest.json").is_file())
        self.assertEqual(self.manifest()["summary"]["status"], "success")

    def test_missing_html_stops_pack_even_with_zero_exit(self):
        self.write("bin/report_html.sh", "echo output/test/report.html\n")
        result = self.launch(*ARGS, CONFIRM)
        self.assertEqual(result.returncode, 4, result)
        self.assertIn("bash bin/report_html.sh output/test/manifest.json", result.stderr)
        self.assertFalse((self.output / "test_PRIVATE_report_pack.tar.gz").exists())

    def test_history_failure_keeps_manifest_and_returns_incomplete(self):
        self.write("history", "fichier témoin")
        result = self.launch(*ARGS, CONFIRM)
        self.assertEqual(result.returncode, 4, result)
        self.assertIn("Historique non actualisé", result.stderr)
        self.assertEqual(self.manifest()["summary"]["status"], "success")
        self.assertEqual((self.root / "history").read_text(encoding="utf-8"), "fichier témoin")

    def check_interrupt(self, sig):
        with (self.root / "modules" / SECOND).open("a", encoding="utf-8") as second:
            second.write("touch second_loaded\n")
        self.module(FIRST, """printf 'partiel' > "$RUN_DIR/premier"
printf '%s\\n' "$BASHPID" > started
exec sleep 25""")
        proc = subprocess.Popen(self.command + ARGS + [CONFIRM], cwd=self.root, env=self.env,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            marker = self.root / "started"
            deadline = time.monotonic() + 15
            while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(marker.exists(), "Le premier double n'a pas démarré")
            proc.send_signal(sig)
            out, err = proc.communicate(timeout=10)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 128 + sig, (out, err))
        self.assertIn("Audit interrompu", err)
        self.assertEqual((self.output / "premier").read_text(), "partiel")
        self.assertFalse((self.root / "second_loaded").exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)
        self.assertFalse((self.output / "findings.json").exists())
        self.assertFalse((self.output / "report.html").exists())
        manifest = self.manifest()
        self.assertEqual(manifest["summary"]["status"], "interrupted")
        self.assertEqual([m["status"] for m in manifest["modules"]], ["failed", "skipped"])
        self.assertEqual(manifest["modules"][0]["rc"], 128 + sig)
        history = json.loads((self.root / "history/runs.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(history["status"], "interrupted")

    def test_interrupt_stops_queue(self):
        self.check_interrupt(signal.SIGINT)

    def test_term_stops_queue(self):
        self.check_interrupt(signal.SIGTERM)


if __name__ == "__main__":
    unittest.main()

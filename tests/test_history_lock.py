#!/usr/bin/env python3
"""Fallback ownership, bounded contention and hostile legacy lock entries."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


class HistoryLockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.lock = self.root / ".write.lock"
        self.env = dict(os.environ, LOCK=str(self.lock), AUDIT_HISTORY_LOCK_ATTEMPTS="2",
                        AUDIT_HISTORY_STALE_LOCK_SECONDS="1")

    def shell(self, code, ok=True):
        result = subprocess.run(["bash", "-c", 'source core/lib_history.sh\n' + code],
                                cwd=ROOT, env=self.env, text=True, capture_output=True, timeout=2)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_live_owner_is_not_reclaimed_due_to_age(self):
        self.lock.mkdir()
        (self.lock / "owner").write_text(f"{os.getpid()} 1\n")
        self.shell('! history_acquire_lock "$LOCK"')
        self.assertEqual((self.lock / "owner").read_text(), f"{os.getpid()} 1\n")

    def test_unknown_and_dead_legacy_owners_are_not_reclaimed(self):
        for value in ("", "broken\n", "999999999 1\n"):
            with self.subTest(value=value):
                self.lock.mkdir(exist_ok=True)
                (self.lock / "owner").write_text(value)
                os.utime(self.lock, (1, 1))
                self.shell('! history_acquire_lock "$LOCK"')
                self.assertEqual((self.lock / "owner").read_text(), value)

    def test_old_lock_without_metadata_is_not_reclaimed(self):
        self.lock.mkdir()
        os.utime(self.lock, (1, 1))
        self.shell('! history_acquire_lock "$LOCK"')
        self.assertTrue(self.lock.is_dir())

    def test_owner_fifo_is_never_opened(self):
        self.lock.mkdir()
        os.mkfifo(self.lock / "owner")
        self.shell('! history_acquire_lock "$LOCK"')
        self.assertTrue((self.lock / "owner").exists())

    def test_lock_symlink_does_not_modify_target(self):
        victim = self.root / "victim"
        victim.mkdir()
        (victim / "owner").write_text("999999999 1\n")
        self.lock.symlink_to(victim, target_is_directory=True)
        self.shell('! history_acquire_lock "$LOCK"')
        self.assertEqual((victim / "owner").read_text(), "999999999 1\n")

    def test_foreign_release_cannot_remove_lock(self):
        self.lock.mkdir()
        (self.lock / "owner").write_text("unchanged\n")
        self.shell('! history_release_fallback_lock "$LOCK"')
        self.assertEqual((self.lock / "owner").read_text(), "unchanged\n")

    def test_own_lock_releases_and_can_be_reacquired(self):
        self.shell('history_acquire_lock "$LOCK"; history_release_fallback_lock "$LOCK"; '
                   'history_acquire_lock "$LOCK"; history_release_fallback_lock "$LOCK"')
        self.assertFalse(self.lock.exists())

    def test_failed_reentrant_acquire_preserves_ownership(self):
        self.shell('history_acquire_lock "$LOCK"; ! history_acquire_lock "$LOCK"; '
                   'history_release_fallback_lock "$LOCK"')
        self.assertFalse(self.lock.exists())

    def test_child_cannot_release_parent_lock(self):
        self.shell('history_acquire_lock "$LOCK"; '
                   '( ! history_release_fallback_lock "$LOCK" ); '
                   '[[ -d "$LOCK" ]]; history_release_fallback_lock "$LOCK"')

    def test_replaced_directory_cannot_be_released(self):
        self.shell('history_acquire_lock "$LOCK"; mv "$LOCK" "$LOCK.saved"; mkdir "$LOCK"; '
                   '! history_release_fallback_lock "$LOCK"; [[ -d "$LOCK" ]]')

    def test_permissions_are_private_even_with_permissive_umask(self):
        self.shell('umask 000; history_acquire_lock "$LOCK"; '
                   '[[ "$(stat -c %a "$LOCK")" == 700 ]]; history_release_fallback_lock "$LOCK"')

    def test_invalid_retry_limit_fails_without_creating_lock(self):
        for attempts in ("0", "-1", "oops", "1+1", "999999999999999999999"):
            with self.subTest(attempts=attempts):
                self.env["AUDIT_HISTORY_LOCK_ATTEMPTS"] = attempts
                self.shell('! history_acquire_lock "$LOCK"')
                self.assertFalse(self.lock.exists())

    def test_sigkill_orphan_is_preserved_until_controlled_recovery(self):
        crashed = self.shell('history_acquire_lock "$LOCK"; kill -KILL "$BASHPID"', ok=False)
        self.assertNotEqual(crashed.returncode, 0)
        before = sorted(path.name for path in self.lock.iterdir())
        self.shell('! history_acquire_lock "$LOCK"')
        self.assertEqual(sorted(path.name for path in self.lock.iterdir()), before)

    def test_record_failure_releases_own_lock(self):
        manifest = self.root / "manifest.json"
        manifest.write_text('{"run_id":"R","modules":[],"summary":{}}')
        self.env["AUDIT_HISTORY_DIR"] = str(self.root)
        self.env["MANIFEST"] = str(manifest)
        result = self.shell('emit() { :; }; cat() { return 19; }; history_record_run "$MANIFEST"', ok=False)
        self.assertEqual(result.returncode, 19)
        self.assertFalse(self.lock.exists())
        self.assertEqual(list(self.root.glob(".record.*")), [])
        self.assertEqual(list(self.root.glob(".latest.*")), [])

    def test_conditional_writer_does_not_publish_after_failed_append(self):
        manifest = self.root / "manifest.json"
        manifest.write_text('{"run_id":"NEW","modules":[],"summary":{}}')
        self.env.update(AUDIT_HISTORY_DIR=str(self.root), MANIFEST=str(manifest))
        old = '{"run_id":"OLD"}\n'
        index, latest = self.root / "runs.jsonl", self.root / "latest.json"
        index.write_text(old)
        latest.write_text(old)
        # A caller checking the return status disables Bash's implicit errexit.
        result = self.shell('emit() { :; }; cat() { return 19; }; '
                            'if history_record_run "$MANIFEST"; then exit 90; else exit "$?"; fi',
                            ok=False)
        self.assertEqual(result.returncode, 19, result.stdout + result.stderr)
        self.assertEqual(index.read_text(), old)
        self.assertEqual(latest.read_text(), old)
        self.assertFalse(self.lock.exists())
        self.assertEqual(list(self.root.glob(".record.*")), [])
        self.assertEqual(list(self.root.glob(".latest.*")), [])


if __name__ == "__main__":
    unittest.main()

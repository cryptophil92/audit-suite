#!/usr/bin/env python3
"""Real Linux special files and deterministic races at the artifact boundary."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
SPEC = importlib.util.spec_from_file_location("artifact_api", ROOT / "api/server.py")
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


@contextlib.contextmanager
def deadline():
    def expired(*_args):
        raise TimeoutError("special file blocked")
    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, 1)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux artifact boundary")
class ManifestSpecialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.run = self.repo / "output" / "RUN_1"
        self.run.mkdir(parents=True)
        self.path = self.run / "manifest.json"
        self.body = b'{"run_id":"RUN_1","modules":[],"findings":[]}'
        self.path.write_bytes(self.body)
        patcher = mock.patch.object(api, "REPO_DIR", self.repo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def load(self):
        return api.load_verified_manifest("RUN_1", {"manifest_path": "output/RUN_1/manifest.json"})

    def fast_rejection(self, reader=None):
        start = time.monotonic()
        with deadline():
            body, error = (reader or (lambda: api.read_manifest_descriptor(self.run)))()
        self.assertLess(time.monotonic() - start, 0.5, "opening a special file blocked")
        self.assertIsNone(body)
        self.assertIsNotNone(error)
        self.assertNotIn(str(self.repo), error)

    def test_regular_manifest_is_accepted(self):
        self.assertEqual(self.load(), (json.loads(self.body), self.run, None))

    def test_fifo_without_writer_never_blocks(self):
        self.path.unlink()
        os.mkfifo(self.path)
        self.fast_rejection()

    def test_fifo_with_writer_is_never_read(self):
        self.path.unlink()
        os.mkfifo(self.path)
        fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        try:
            os.write(fd, self.body)
            with mock.patch.object(api.os, "read", side_effect=AssertionError("read FIFO")):
                self.fast_rejection()
        finally:
            os.close(fd)

    def test_directory_is_rejected(self):
        self.path.unlink()
        self.path.mkdir()
        self.fast_rejection()

    def test_unix_socket_is_rejected(self):
        self.path.unlink()
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(self.path))
            self.fast_rejection()

    def test_character_device_is_not_opened_for_io(self):
        real_open = os.open
        def checked_open(path, flags, *args, **kwargs):
            if str(path) == "null":
                self.assertTrue(flags & os.O_PATH, "device opened before its type was checked")
            return real_open(path, flags, *args, **kwargs)
        with mock.patch.object(api.os, "open", side_effect=checked_open):
            self.fast_rejection(lambda: api._read_bounded_descriptor(Path("/dev"), "null", 100, "manifest"))

    def test_symlink_to_regular_file_is_rejected(self):
        target = self.run / "other.json"
        self.path.rename(target)
        self.path.symlink_to(target)
        self.fast_rejection()

    def test_symlink_to_fifo_is_rejected(self):
        target = self.run / "pipe"
        os.mkfifo(target)
        self.path.unlink()
        self.path.symlink_to(target)
        self.fast_rejection()

    def test_run_directory_symlink_is_rejected(self):
        moved = self.repo / "elsewhere"
        self.run.rename(moved)
        self.run.symlink_to(moved, target_is_directory=True)
        self.assertIsNone(self.load()[0])

    def test_output_directory_symlink_is_rejected(self):
        moved = self.repo / "elsewhere"
        (self.repo / "output").rename(moved)
        (self.repo / "output").symlink_to(moved, target_is_directory=True)
        self.assertIsNone(self.load()[0])

    def test_regular_file_replaced_by_fifo_during_open(self):
        real_open = os.open
        replaced = False
        def racing_open(path, flags, *args, **kwargs):
            nonlocal replaced
            if str(path) == "manifest.json" and not replaced:
                replaced = True
                self.path.unlink()
                os.mkfifo(self.path)
            return real_open(path, flags, *args, **kwargs)
        with mock.patch.object(api.os, "open", side_effect=racing_open):
            self.fast_rejection()
        self.assertTrue(replaced)

    def test_parent_replaced_by_symlink_during_open(self):
        real_open = os.open
        replaced = False
        def racing_open(path, flags, *args, **kwargs):
            nonlocal replaced
            if str(path) in {"RUN_1", str(self.run)} and not replaced:
                replaced = True
                moved = self.repo / "moved"
                self.run.rename(moved)
                self.run.symlink_to(moved, target_is_directory=True)
            return real_open(path, flags, *args, **kwargs)
        with mock.patch.object(api.os, "open", side_effect=racing_open):
            self.fast_rejection()
        self.assertTrue(replaced)

    def test_size_limit_is_checked_before_reading(self):
        with mock.patch.object(api.os, "read", side_effect=AssertionError("oversize read")):
            self.assertEqual(api.read_manifest_descriptor(self.run, 2), (None, "manifest_too_large"))

    def test_growth_during_read_is_rejected(self):
        real_read = os.read
        def growing_read(fd, count):
            body = real_read(fd, count)
            with self.path.open("ab") as handle:
                handle.write(b" ")
            return body
        with mock.patch.object(api.os, "read", side_effect=growing_read):
            self.assertEqual(api.read_manifest_descriptor(self.run), (None, "manifest_changed_during_read"))

    def test_path_replacement_after_inode_check_cannot_redirect_read(self):
        real_open = os.open
        replaced = False
        def racing_open(path, flags, *args, **kwargs):
            nonlocal replaced
            if str(path).startswith("/proc/self/fd/"):
                replaced = True
                self.path.rename(self.run / "previous.json")
                os.mkfifo(self.path)
            return real_open(path, flags, *args, **kwargs)
        with mock.patch.object(api.os, "open", side_effect=racing_open), deadline():
            body, error = api.read_manifest_descriptor(self.run)
        self.assertTrue(replaced)
        self.assertTrue(body == self.body or (body is None and error is not None))

    def test_unavailable_procfs_does_not_fall_back_to_path_read(self):
        real_open = os.open
        def denied_open(path, flags, *args, **kwargs):
            if str(path).startswith("/proc/self/fd/"):
                raise PermissionError("fixture denies procfs")
            return real_open(path, flags, *args, **kwargs)
        with mock.patch.object(api.os, "open", side_effect=denied_open):
            with mock.patch.object(api.os, "read", side_effect=AssertionError("unexpected read")):
                self.assertEqual(api.read_manifest_descriptor(self.run), (None, "manifest_unavailable"))

    def test_truncation_during_read_is_rejected(self):
        real_read = os.read
        def truncated_read(fd, count):
            self.path.write_bytes(b"{}")
            return real_read(fd, count)
        with mock.patch.object(api.os, "read", side_effect=truncated_read):
            self.assertEqual(api.read_manifest_descriptor(self.run), (None, "manifest_changed_during_read"))

    def test_invalid_utf8_is_controlled(self):
        self.path.write_bytes(b"\xff")
        self.assertEqual(self.load()[2], "invalid_manifest")

    def test_wrong_run_and_invalid_json_are_rejected(self):
        self.path.write_bytes(b'{"run_id":"OTHER"}')
        self.assertEqual(self.load()[2], "manifest_run_mismatch")
        self.path.write_bytes(b"{")
        self.assertEqual(self.load()[2], "invalid_manifest")

    def test_traversal_and_other_filename_are_rejected(self):
        for name in ("../manifest.json", "/dev/null", "other.json"):
            with self.subTest(name=name):
                self.fast_rejection(lambda: api._read_bounded_descriptor(self.run, name, 100, "manifest"))

    def test_descriptors_are_closed_after_success_and_failure(self):
        before = len(os.listdir("/proc/self/fd"))
        for _ in range(30):
            api.read_manifest_descriptor(self.run)
            api.read_manifest_descriptor(self.run, 1)
        self.path.unlink()
        os.mkfifo(self.path)
        for _ in range(30):
            self.fast_rejection()
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_report_handler_rejects_fifo_without_blocking(self):
        report = self.run / "report.html"
        os.mkfifo(report)
        handler = object.__new__(api.AuditSuiteHandler)
        handler._write_json = mock.Mock()
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler._write_security_headers = mock.Mock()
        handler.end_headers = mock.Mock()
        handler.wfile = io.BytesIO()
        start = time.monotonic()
        with deadline():
            handler._write_report(report, "report.html")
        self.assertLess(time.monotonic() - start, 0.5)
        handler._write_json.assert_called_once()
        self.assertEqual(handler.wfile.getvalue(), b"")


if __name__ == "__main__":
    unittest.main()

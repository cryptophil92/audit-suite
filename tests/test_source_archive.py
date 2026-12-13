"""Exercise the source ZIP checker with disposable Git fixtures only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile


CHECKER = Path(__file__).resolve().parents[1] / "bin" / "check_source_archive.py"
VERSION = "0.3.0-rc.2"
PREFIX = f"audit-suite-{VERSION}/"


class SourceArchiveTests(unittest.TestCase):
    @classmethod
    def git(cls, *args):
        return subprocess.run(
            ["git", "-C", cls.repo, "-c", "core.autocrlf=false", "-c", "user.name=Test",
             "-c", "user.email=ci@example.invalid", *args],
            env=cls.env, capture_output=True, check=True,
        ).stdout

    @classmethod
    def commit(cls, name):
        cls.git("add", "--all")
        cls.git("update-index", "--chmod=+x", "audit.sh")
        cls.git("commit", "-qm", name)
        return cls.git("rev-parse", "HEAD").decode("ascii").strip()

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="source-archive-")
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name).resolve()
        cls.repo = cls.folder / "repo"
        cls.repo.mkdir()
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        cls.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        cls.git("init", "-q")
        (cls.repo / "api").mkdir()
        (cls.repo / "VERSION").write_bytes((VERSION + "\n").encode())
        (cls.repo / "api/openapi.json").write_bytes(json.dumps({"info": {"version": VERSION}}).encode())
        (cls.repo / "audit.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
        (cls.repo / "notes.txt").write_bytes(b"synthetic data\n" * 100)
        cls.valid = cls.commit("version")
        cls.git("tag", "test-release", cls.valid)
        (cls.repo / "api/openapi.json").write_bytes(b'{"info":{"version":"other"}}')
        cls.inconsistent = cls.commit("incorrect version")
        cls.git("restore", "--source", cls.valid, "--", "api/openapi.json")
        (cls.repo / "output").mkdir()
        (cls.repo / "output/private-fixture.txt").write_bytes(b"private-synthetic-value")
        cls.runtime = cls.commit("unexpected tracked output")
        cls.original = cls.git("archive", "--format=zip", "--prefix=" + PREFIX, cls.valid)

    def setUp(self):
        self.archive = self.folder / "release.zip"
        self.archive.write_bytes(self.original)

    def check(self, *args, revision="test-release", code=1):
        command = [sys.executable, CHECKER, self.archive, "--repo", self.repo]
        if revision is not None:
            command.extend(("--revision", revision))
        result = subprocess.run(command + list(args), cwd=self.folder, env=self.env,
                                text=True, encoding="utf-8", errors="replace", capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("private-fixture", result.stderr + result.stdout)
        self.assertNotIn("private-synthetic-value", result.stderr + result.stdout)
        return result.stdout

    def rewrite(self, mutate):
        self.archive.write_bytes(self.original)
        with zipfile.ZipFile(self.archive) as source:
            entries = [(copy.copy(info), source.read(info)) for info in source.infolist()]
        with zipfile.ZipFile(self.archive, "w") as target, warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Duplicate name")
            target.comment = self.valid.encode()
            for member, data in mutate(entries):
                attributes = member.external_attr
                target.writestr(member, data)
                # zipfile supplies default permissions for zero attributes.
                member.external_attr = attributes

    def test_selected_commit_not_working_directory(self):
        result = self.check("--expected-version", VERSION, code=0)
        self.assertIn("commit=" + self.valid, result)
        self.assertIn("files=4", result)
        self.assertIn("sha256=" + hashlib.sha256(self.original).hexdigest(), result)
        self.rewrite(lambda entries: entries)
        self.check(revision=self.valid, code=0)

    def test_explicit_revision_and_version(self):
        self.check(revision=None, code=2)
        self.check(revision="missing-tag")
        self.check("--expected-version", "0.3.0")
        for rev in (self.inconsistent, self.runtime):
            with self.subTest(rev=rev):
                self.archive.write_bytes(self.git("archive", "--format=zip", "--prefix=" + PREFIX, rev))
                self.check(revision=rev)

    def test_truncated_appended_and_wrong_root(self):
        for data in (self.original[:30], self.original + b"hidden", b"hidden" + self.original,
                     self.git("archive", "--format=zip", "--prefix=other/", self.valid)):
            self.archive.write_bytes(data)
            self.check()
        self.archive.write_bytes(self.original)
        with zipfile.ZipFile(self.archive, "a") as archive:
            archive.comment = b"f" * 40
        self.check()

    def test_duplicate_missing_and_changed_content(self):
        self.rewrite(lambda items: items + [items[-1]])
        self.check()
        self.rewrite(lambda items: items[:-1])
        self.check()
        self.rewrite(lambda items: [(info, data.replace(b"synthetic", b"DIFFERENT")) for info, data in items])
        self.check()

    def test_unexpected_and_special_paths(self):
        for name in ("extra", "logs/private-fixture.txt", "../escaped", "/absolute", "C:/file", "a\\b"):
            with self.subTest(name=name):
                self.rewrite(lambda items: items + [(zipfile.ZipInfo(PREFIX + name), b"private-synthetic-value")])
                self.check()
        self.assertFalse((self.folder / "escaped").exists())

    def test_changed_mode_and_symlink(self):
        for mode in (0o100644, 0o120777):
            def change(items):
                member = next(info for info, _ in items if info.filename.endswith("/audit.sh"))
                member.external_attr = mode << 16
                return items

            self.rewrite(change)
            self.check()


if __name__ == "__main__":
    unittest.main()

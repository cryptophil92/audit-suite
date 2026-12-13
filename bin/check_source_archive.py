#!/usr/bin/env python3
"""Check a source-only git archive ZIP against a deliberately selected local commit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
import zipfile
import zlib


class Refused(Exception):
    """Only fixed messages may be printed. Never reveal rejected archive paths."""


def git(repo, *args):
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)
    env.update(GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "-C", repo, *args], env=env, capture_output=True)
    if result.returncode:
        raise Refused("Dépôt, révision ou objet Git local indisponible.")
    return result.stdout


def check_path(path):
    parts = path.split("/")
    for part in parts:
        if (part in ("", ".", "..") or part.endswith((" ", "."))
                or re.search(r'[<>:"\\|?*]', part)
                or any(unicodedata.category(c) in {"Cc", "Cf"} for c in part)
                or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])", part.split(".")[0])):
            raise Refused("Chemin non portable dans la révision Git.")
        if part.casefold() in {".git", ".env", ".venv", "__pycache__", "node_modules",
                               "output", "logs", "tmp", "history"}:
            raise Refused("Dossier privé, temporaire ou de résultats dans la révision Git.")
    name = parts[-1].casefold()
    if (name in {"manifest.json", "combined.log", "findings.json", "runs.jsonl", "report.html",
                 "report-shareable.html", "report-technical.html"}
            or name.endswith(("_report_pack.tar.gz", ".pyc", ".bak"))):
        raise Refused("Résultat ou fichier local dans la révision Git.")


def source_tree(repo, commit):
    files = {}
    directories = {""}
    listing = git(repo, "ls-tree", "--full-tree", "-rlz", commit)
    for record in listing.split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        mode, kind, oid, size = metadata.split()
        if kind != b"blob" or mode not in {b"100644", b"100755"}:
            raise Refused("Lien symbolique, sous-module ou entrée Git spéciale.")
        path = raw_path.decode("utf-8")
        check_path(path)
        files[path] = (oid.decode("ascii"), int(size), mode == b"100755")
        while "/" in path:
            path = path.rsplit("/", 1)[0]
            directories.add(path + "/")
    folded = {unicodedata.normalize("NFC", p.rstrip("/")).casefold() for p in set(files) | directories}
    if len(folded) != len(files) + len(directories):
        raise Refused("Collision de noms sur un système insensible à la casse.")
    if not {"VERSION", "api/openapi.json", "audit.sh"} <= files.keys():
        raise Refused("Sources ou métadonnées de version incomplètes.")
    return files, directories


def source_version(repo, files, expected):
    raw = git(repo, "cat-file", "blob", files["VERSION"][0]).decode("ascii")
    version = raw.removesuffix("\n").removesuffix("\r")
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}(?:-[A-Za-z0-9.-]+)?(?:\+[A-Za-z0-9.-]+)?", version):
        raise Refused("VERSION incorrecte dans la révision Git.")
    if expected is not None and version != expected:
        raise Refused("La révision Git ne correspond pas à la version attendue.")
    api = json.loads(git(repo, "cat-file", "blob", files["api/openapi.json"][0]))
    if (not isinstance(api, dict) or not isinstance(api.get("info"), dict)
            or api["info"].get("version") != version):
        raise Refused("VERSION et OpenAPI ne correspondent pas.")
    return version


def check_file(archive, member, spec):
    oid, size, executable = spec
    # git archive stores ordinary files with DOS attributes and executables
    # with Unix mode 100755. Refuse all links, devices and mode changes.
    expected_mode = (3, 0o100755 << 16) if executable else (0, 0)
    if (member.create_system, member.external_attr) != expected_mode:
        raise Refused("Type ou permissions de fichier incorrects.")
    if member.file_size != size:
        raise Refused("Taille de fichier différente de Git.")
    digest = hashlib.new("sha1" if len(oid) == 40 else "sha256", usedforsecurity=False)
    digest.update(f"blob {size}\0".encode("ascii"))
    with archive.open(member) as stream:
        while chunk := stream.read(1024 * 128):
            digest.update(chunk)
    if digest.hexdigest() != oid:
        raise Refused("Contenu de fichier différent de Git.")


def check_archive(stream, commit, version, files, directories):
    prefix = f"audit-suite-{version}/"
    pending = set(files) | directories
    with zipfile.ZipFile(stream) as archive:
        if archive.comment != commit.encode("ascii"):
            raise Refused("Le commentaire Git du ZIP ne correspond pas au commit.")
        if not archive.infolist() or archive.infolist()[0].header_offset != 0:
            raise Refused("Données inattendues avant le ZIP.")
        for member in archive.infolist():
            name = member.orig_filename
            if (not name.startswith(prefix) or name != member.filename or member.comment
                    or member.flag_bits & ~0x808
                    or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise Refused("Préfixe, nom ou format d’entrée ZIP inattendu.")
            path = name[len(prefix):]
            if path not in pending:
                raise Refused("Entrée supplémentaire, spéciale ou en double dans le ZIP.")
            pending.remove(path)
            if path in directories:
                if (member.create_system, member.external_attr, member.file_size, member.compress_size) != (0, 16, 0, 0):
                    raise Refused("Dossier ZIP invalide.")
                # Opening also checks the local header against the central directory.
                with archive.open(member) as entry:
                    entry.read(1)
            else:
                check_file(archive, member, files[path])
    if pending:
        raise Refused("Des fichiers ou dossiers de la révision manquent dans le ZIP.")
    stream.seek(-22 - len(commit), os.SEEK_END)
    if stream.read(4) != b"PK\x05\x06":
        raise Refused("Données inattendues après le ZIP.")


def main():
    parser = argparse.ArgumentParser(description="Contrôler un ZIP source Audit Suite sans l’extraire.")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--revision", required=True, help="Commit, branche ou tag Git local explicite")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Dépôt Git de référence")
    parser.add_argument("--expected-version", help="Version attendue, sans préfixe v")
    args = parser.parse_args()
    try:
        commit = git(args.repo, "rev-parse", "--verify", "--end-of-options",
                     args.revision + "^{commit}").decode("ascii").strip()
        files, directories = source_tree(args.repo, commit)
        version = source_version(args.repo, files, args.expected_version)
        if args.archive.is_symlink() or not args.archive.is_file():
            raise Refused("Le ZIP doit être un fichier ordinaire.")
        with args.archive.open("rb") as stream:
            check_archive(stream, commit, version, files, directories)
            stream.seek(0)
            checksum = hashlib.sha256()
            while chunk := stream.read(1024 * 128):
                checksum.update(chunk)
            digest = checksum.hexdigest()
    except Refused as exc:
        print(f"[REFUS] {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, EOFError, zipfile.BadZipFile, zlib.error, NotImplementedError):
        print("[REFUS] ZIP, source Git ou métadonnées illisibles.", file=sys.stderr)
        return 1
    print(f"[OK] version={version} commit={commit} files={len(files)} sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

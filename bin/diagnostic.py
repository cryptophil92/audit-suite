"""Diagnostic local en lecture seule. Point d'entrée recommandé : bin/diagnostic.sh."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import check_toolchain


ROOT = Path(__file__).resolve().parents[1]
INTERFACE_FILES = (
    "api/server.py", "api/history_store.py", "api/version.py", "api/openapi.json",
    "web/index.html", "web/app.js", "web/styles.css",
)
ACTIONS = {
    "missing": "Composant absent. Vérifiez l’environnement actif et le chemin des outils.",
    "unreadable_version": "Version illisible ou délai dépassé. Vérifiez l’exécutable local.",
    "unrecognized_version": "Version non reconnue. Vérifiez la distribution du composant.",
    "different_from_pin": "Version différente. Sélectionnez l’environnement de livraison.",
}


def check_commands() -> list[str]:
    problems = []
    if not sys.platform.startswith("linux"):
        problems.append("Plateforme non prise en charge. Utilisez un environnement Linux.")
    for command in ("bash", "timeout", "tar", "gzip"):
        if not shutil.which(command):
            problems.append(f"{command} absent. Vérifiez les commandes accessibles dans PATH.")
        elif command == "timeout":
            try:
                result = subprocess.run(
                    ["timeout", "--version"], env={**os.environ, "LC_ALL": "C"},
                    capture_output=True, timeout=5, check=False,
                )
                if result.returncode or not result.stdout.startswith(b"timeout (GNU coreutils)"):
                    problems.append("GNU timeout requis. Vérifiez la provenance de timeout dans PATH.")
            except (OSError, subprocess.TimeoutExpired):
                problems.append("GNU timeout non vérifiable. Vérifiez l’exécutable local.")
    return problems


def check_interface() -> list[str]:
    problems = []
    for name in INTERFACE_FILES:
        path = ROOT / name
        try:
            if path.is_file() and os.access(path, os.R_OK) and path.stat().st_size:
                continue
        except OSError:
            pass
        problems.append(f"{name} absent, vide ou illisible. Vérifiez la copie du projet.")
    return problems


def explain_version(row: dict) -> str:
    if row["tool"] == "expat" and row["reason"] == "missing":
        return "Expat absent. Vérifiez le module pyexpat de l’interpréteur Python actif."
    if row["reason"] == "below_reviewed_baseline_or_unsupported_branch":
        branches = check_toolchain.MINIMUMS[row["tool"]]
        for branch, minimum in branches.items():
            if row["version"].startswith(".".join(map(str, branch)) + "."):
                threshold = ".".join(map(str, minimum))
                return f"Seuil non atteint. Vérifiez que la version active est au moins {threshold}."
        supported = ", ".join(".".join(map(str, branch)) for branch in branches)
        return f"Branche non reconnue. Vérifiez les branches prises en charge ({supported})."
    return ACTIONS.get(row["reason"], "Contrôle impossible. Vérifiez le composant.")


def show_versions(rows: list[dict], exact: bool) -> bool:
    for row in rows:
        passed = row["status"] == "pass"
        detail = f"{row['tool']} · {row['version'] or 'version non vérifiée'}"
        if exact:
            detail += f" · attendu {row['pin']}"
        print(f"  [{'OK' if passed else 'BLOQUÉ'}] {detail}")
        if not passed:
            print("    " + explain_version(row))
    return bool(rows) and all(row["status"] == "pass" for row in rows)


def diagnostic(exact: bool) -> int:
    print("AUDIT-SUITE · Diagnostic local hors ligne")
    print(f"Référentiel de versions du {check_toolchain.REVIEW_DATE}")
    try:
        pins = check_toolchain.read_pins(ROOT / "etc/toolchain.env")
        base = check_toolchain.inspect(pins, exact=False, network_tools=False)
        delivery = check_toolchain.inspect(pins, exact=True, network_tools=True) if exact else []
    except (OSError, ValueError, KeyError):
        print("[ERREUR] Référentiel absent, incomplet ou invalide. Vérifiez etc/toolchain.env.",
              file=sys.stderr)
        return 2

    print("\n1. Socle Linux et versions minimales")
    problems = check_commands()
    for message in problems:
        print(f"  [BLOQUÉ] {message}")
    if not problems:
        print("  [OK] Linux, Bash, GNU timeout, tar et gzip disponibles.")
    base_ok = show_versions(base, exact=False) and not problems

    print("\n2. Interface locale")
    missing = check_interface()
    for message in missing:
        print(f"  [BLOQUÉ] {message}")
    if not missing:
        print("  [OK] Fichiers de l’API et de l’interface présents. Service non démarré.")
    if not base_ok:
        print("  [BLOQUÉ] Corrigez d’abord les prérequis du socle.")
    interface_ok = base_ok and not missing

    print("\n3. Profil exact de livraison")
    if exact:
        delivery_ok = show_versions(delivery, exact=True)
    else:
        delivery_ok = False
        print("  [NON VÉRIFIÉ] Réservé à la préparation d’une livraison. Option --exact.")

    print("\nBilan")
    print(f"  Socle · {'conforme' if base_ok else 'bloqué'}")
    print(f"  Interface · {'prérequis réunis' if interface_ok else 'bloquée'}")
    if exact:
        print(f"  Versions de livraison · {'conformes' if delivery_ok else 'non conformes'}")
    if not interface_ok or (exact and not delivery_ok):
        print("Reprenez les éléments signalés, puis relancez le diagnostic. Voir docs/DIAGNOSTIC.md.")
        return 1
    print("Étape suivante · Consultez les aperçus sans exécution dans docs/LOCAL_QUICKSTART.md.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--exact"]):
        print("Usage: bash bin/diagnostic.sh [--exact]", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(diagnostic(bool(sys.argv[1:])))

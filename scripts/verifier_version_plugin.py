#!/usr/bin/env python3
"""Refuse un plugin Calibre modifié sans que sa version augmente.

Usage : python scripts/verifier_version_plugin.py origin/main
"""

import ast
import subprocess
import sys
from pathlib import Path


PLUGIN = "tools/calibre-plugin/plugin"


def _git(racine: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=racine, check=True, capture_output=True, text=True
    ).stdout


def _version(racine: Path, commit: str) -> tuple[int, ...] | None:
    """Version du plugin à ce commit ; None s'il n'y existe pas."""
    fichier = f"{PLUGIN}/__init__.py"
    if not _git(racine, "ls-tree", "--name-only", commit, "--", fichier):
        return None
    for noeud in ast.walk(ast.parse(_git(racine, "show", f"{commit}:{fichier}"))):
        if (
            isinstance(noeud, ast.Assign)
            and isinstance(noeud.targets[0], ast.Name)
            and noeud.targets[0].id == "version"
        ):
            return tuple(ast.literal_eval(noeud.value))
    raise ValueError(f"Version introuvable dans {fichier} ({commit})")


def verifier(base: str, racine: Path) -> str | None:
    """Message d'erreur, ou None si tout va bien."""
    depart = _git(racine, "merge-base", base, "HEAD").strip()
    if not _git(racine, "diff", "--name-only", depart, "HEAD", "--", PLUGIN):
        return None
    avant, apres = _version(racine, depart), _version(racine, "HEAD")
    if avant is None or apres is None or apres > avant:
        return None
    return (
        f"Le plugin Calibre change, mais sa version passe de "
        f"{'.'.join(map(str, avant))} à {'.'.join(map(str, apres))} : "
        f"augmentez `version` dans {PLUGIN}/__init__.py"
    )


if __name__ == "__main__":
    erreur = verifier(sys.argv[1], Path.cwd())
    if erreur:
        sys.exit(erreur)
    print("Version du plugin Calibre : rien à redire")

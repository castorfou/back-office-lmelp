# ruff: noqa
# PROTOTYPE : exécuté par lancer.sh dans le Python de Calibre, sur la copie seulement.
import os
import sys

from calibre.gui2 import dynamic, gprefs
from calibre.library import db as ouvrir
from calibre.utils.config import prefs


lib, plugin = sys.argv[1:3]
if not os.path.exists(os.path.join(lib, "PROTOTYPE")):
    raise SystemExit("pas la copie : arrêt")
prefs["library_path"] = lib  # un redémarrage de Calibre rouvre la copie, pas la vraie
dynamic.set("welcome_wizard_was_run", True)
for barre in ("action-layout-toolbar", "action-layout-toolbar-device"):
    actions = list(gprefs[barre])
    if "lmelp PROTOTYPE" not in actions:
        gprefs[barre] = ["lmelp PROTOTYPE"] + actions

source = open(os.path.join(plugin, "ui.py"), encoding="utf-8").read()
debut = source.index("COLONNES = (")
ns = {}
exec(source[debut : source.index("COLONNES_C")], ns)
base = ouvrir(lib)
for label, nom, modele, tri in ns["COLONNES"]:
    if "#" + label not in base.field_metadata.custom_field_metadata():
        base.create_custom_column(
            label,
            nom,
            "composite",
            False,
            display={
                "composite_template": modele,
                "composite_sort": tri,
                "make_category": False,
                "contains_html": False,
                "use_decorations": 0,
                "description": "",
            },
        )
base.close()

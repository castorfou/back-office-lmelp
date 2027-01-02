"""Exécuté par Calibre : réglages, bibliothèque factice et plugins à essayer."""

import sys

from calibre.customize.ui import add_plugin
from calibre.db.legacy import LibraryDatabase
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import config, gprefs
from calibre.utils.config import dynamic, prefs


ici, bibliotheque, colonnes, *plugins = sys.argv[1:]
sys.path.insert(0, ici)

from livres_inventes import LIVRES  # noqa: E402


dynamic.set("welcome_wizard_was_run", True)
gprefs["quick_start_guide_added"] = True  # sinon Calibre ajoute ce livre
config["new_version_notification"] = False
prefs["language"] = "fr"
prefs["library_path"] = bibliotheque

for plugin in plugins:
    add_plugin(plugin)

base = LibraryDatabase(bibliotheque)
base.create_custom_column("read", "Read", "bool", False)
if colonnes == "avec-colonnes":
    from calibre_plugins.lmelp.adaptateur.colonnes import creer

    creer(base)
base.close()

base = LibraryDatabase(bibliotheque)  # Calibre ne lit les colonnes qu'à l'ouverture
for numero, livre in enumerate(LIVRES):
    fiche = Metadata(livre["titre"], [("Anne Exemple", "Bruno Modèle")[numero % 2]])
    fiche.tags = livre.get("etiquettes", ["roman"])
    calibre_id = base.new_api.create_book_entry(fiche)
    if "lu" in livre:
        base.new_api.set_field("#read", {calibre_id: livre["lu"]})
base.close()

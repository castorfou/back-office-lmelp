"""Exécuté par Calibre : réglages, bibliothèque factice et plugins à essayer."""

import sys

from calibre.customize.ui import add_plugin
from calibre.db.legacy import LibraryDatabase
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import config, gprefs
from calibre.utils.config import dynamic, prefs


# Titres et auteurs inventés : aucune donnée d'une vraie bibliothèque
LIVRES = [
    ("Le Phare immobile", "Anne Exemple"),
    ("Trois hivers à Nulle-Part", "Bruno Modèle"),
    ("L'Été des brouillons", "Anne Exemple"),
]


bibliotheque, *plugins = sys.argv[1:]

dynamic.set("welcome_wizard_was_run", True)
gprefs["quick_start_guide_added"] = True  # sinon Calibre ajoute ce livre
config["new_version_notification"] = False
prefs["language"] = "fr"
prefs["library_path"] = bibliotheque

base = LibraryDatabase(bibliotheque)
for titre, auteur in LIVRES:
    base.new_api.create_book_entry(Metadata(titre, [auteur]))
base.close()

for plugin in plugins:
    add_plugin(plugin)

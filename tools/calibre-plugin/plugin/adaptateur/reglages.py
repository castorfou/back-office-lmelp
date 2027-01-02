"""Réglages du plugin, gardés par Calibre hors de la bibliothèque et du ZIP."""

import json

from calibre.gui2 import error_dialog
from calibre.utils.config import JSONConfig
from calibre_plugins.lmelp.regles.adresse import (
    AdresseInvalideError,
    adresse_de_depart,
    normaliser,
)
from qt.core import QFormLayout, QLabel, QLineEdit, QWidget


reglages = JSONConfig("plugins/lmelp")
reglages.defaults["adresse"] = ""
# Dernière réponse réussie : {"recus_le": secondes, "livres": [...]}
reglages.defaults["donnees"] = None
reglages.defaults["un_seul_critique"] = False
# Bibliothèque où les colonnes de la vue attendent le prochain démarrage
reglages.defaults["colonnes_creees_dans"] = None


def reprendre_l_adresse_du_zip():
    """Au premier démarrage, copie dans les réglages l'adresse inscrite par lmelp."""
    # get_resources : fourni par Calibre ; None si lmelp n'a pas construit ce ZIP
    brut = get_resources("lmelp.json", print_tracebacks_for_missing_resources=False)  # noqa: F821
    inscrite = json.loads(brut).get("adresse") if brut else None
    adresse = adresse_de_depart(reglages["adresse"], inscrite)
    if adresse != reglages["adresse"]:
        reglages["adresse"] = adresse


class FenetreReglages(QWidget):
    # Calibre appelle alors validate() avant de fermer la fenêtre
    validate_before_accept = True

    def __init__(self):
        super().__init__()
        reprendre_l_adresse_du_zip()  # ouverte avant le premier redémarrage
        formulaire = QFormLayout(self)
        self.adresse = QLineEdit(reglages["adresse"])
        self.adresse.setMinimumWidth(320)
        self.adresse.setPlaceholderText("https://lmelp.exemple.fr")
        formulaire.addRow("Adresse de lmelp :", self.adresse)
        aide = QLabel(
            "Celle que vous ouvrez dans le navigateur. Une mise à jour ne la change pas."
        )
        aide.setWordWrap(True)
        formulaire.addRow(aide)

    def validate(self):
        try:
            normaliser(self.adresse.text())
        except AdresseInvalideError as e:
            error_dialog(self, "Adresse refusée", str(e), show=True)
            return False
        return True

    def enregistrer(self):
        reglages["adresse"] = normaliser(self.adresse.text())

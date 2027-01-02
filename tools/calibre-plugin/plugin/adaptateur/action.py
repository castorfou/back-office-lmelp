"""Bouton « lmelp » de la barre d'outils et son menu."""

from calibre.gui2.actions import InterfaceAction
from calibre_plugins.lmelp.adaptateur.donnees import Actualisation
from calibre_plugins.lmelp.adaptateur.reglages import reprendre_l_adresse_du_zip
from qt.core import QMenu, QToolButton


class ActionLmelp(InterfaceAction):
    name = "lmelp"
    action_spec = ("lmelp", None, "Le Masque et la Plume dans Calibre", ())
    popup_type = QToolButton.ToolButtonPopupMode.InstantPopup
    action_add_menu = True

    def genesis(self):
        reprendre_l_adresse_du_zip()
        # get_icons : fourni par Calibre à chaque module d'un plugin
        self.qaction.setIcon(get_icons("images/lmelp.png", "lmelp"))  # noqa: F821
        self.actualisation = Actualisation(self.gui, self.afficher_l_etat)
        self.demandee = False  # par un clic : le résultat va aussi dans la barre d'état
        self.menu = QMenu(self.gui)
        self.entree_actualiser = self.create_menu_action(
            self.menu, "lmelp-actualiser", "Actualiser", triggered=self.actualiser
        )
        self.entree_etat = self.menu.addAction(self.actualisation.etat)
        self.entree_etat.setEnabled(False)
        self.menu.addSeparator()
        self.create_menu_action(
            self.menu, "lmelp-reglages", "Réglages…", triggered=self.ouvrir_les_reglages
        )
        self.qaction.setMenu(self.menu)

    def initialization_complete(self):
        self.actualisation.lancer()

    def actualiser(self):
        self.demandee = True
        self.actualisation.lancer()

    def reglages_enregistres(self):
        self.demandee = True
        self.actualisation.suivre_l_adresse()

    def afficher_l_etat(self):
        etat = self.actualisation.etat
        self.entree_etat.setText(etat)
        self.entree_actualiser.setEnabled(not self.actualisation.en_cours)
        if self.demandee and not self.actualisation.en_cours:
            self.demandee = False
            self.gui.status_bar.show_message(etat, 5000)

    def ouvrir_les_reglages(self):
        self.interface_action_base_plugin.do_user_config(self.gui)

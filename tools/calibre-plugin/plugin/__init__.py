"""Plugin Calibre lmelp : ce que Calibre lit sans charger l'interface graphique."""

from calibre.customize import InterfaceActionBase


class LmelpPlugin(InterfaceActionBase):
    name = "lmelp"
    description = "Le Masque et la Plume dans Calibre, avec lmelp"
    author = "lmelp"
    supported_platforms = ["linux", "windows", "osx"]
    # À augmenter à chaque changement de ce dossier : un contrôle de CI le vérifie.
    version = (0, 2, 0)
    minimum_calibre_version = (9, 0, 0)
    actual_plugin = "calibre_plugins.lmelp.adaptateur.action:ActionLmelp"

    def is_customizable(self):
        return True

    # Imports différés : Calibre charge ce module aussi en ligne de commande, sans Qt.
    def config_widget(self):
        from calibre_plugins.lmelp.adaptateur.reglages import FenetreReglages

        return FenetreReglages()

    def save_settings(self, config_widget):
        config_widget.enregistrer()
        # None juste après l'installation : Calibre n'a pas encore chargé le bouton
        if self.actual_plugin_ is not None:
            self.actual_plugin_.reglages_enregistres()

"""Scores reçus au démarrage, puis « Actualiser »."""


def essai(gui, observer):
    from calibre_plugins.lmelp.adaptateur.reglages import reglages
    from calibre_plugins.pilote_lmelp.outils import (
        dates_de_modification,
        entree,
        fin_de_l_appel,
    )

    action = gui.iactions["lmelp"]

    def noter(nom):
        observer(
            nom,
            {
                "menu": [
                    [e.text(), e.isEnabled()] for e in action.qaction.menu().actions()
                ],
                "donnees": reglages["donnees"],
                "livres_modifies": dates_de_modification(gui),
                "barre_d_etat": gui.status_bar.currentMessage(),
            },
        )

    yield from fin_de_l_appel(action)
    noter("au_demarrage")
    actualiser = entree(gui, "Actualiser")
    actualiser.trigger()
    actualiser.trigger()  # impatience : un seul appel à la fois
    noter("pendant")
    yield from fin_de_l_appel(action)
    noter("apres")

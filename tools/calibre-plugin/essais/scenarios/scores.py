"""Scores reçus au démarrage, puis « Actualiser »."""


def essai(gui, observer):
    from calibre_plugins.lmelp.adaptateur.reglages import reglages

    action = gui.iactions["lmelp"]
    base = gui.current_db.new_api

    def noter(nom):
        observer(
            nom,
            {
                "menu": [
                    [entree.text(), entree.isEnabled()]
                    for entree in action.qaction.menu().actions()
                ],
                "donnees": reglages["donnees"],
                "livres_modifies": {
                    i: str(base.field_for("last_modified", i))
                    for i in base.all_book_ids()
                },
                "barre_d_etat": gui.status_bar.currentMessage(),
            },
        )

    yield from fin_de_l_appel(action)
    noter("au_demarrage")
    actualiser = next(
        e for e in action.qaction.menu().actions() if e.text() == "Actualiser"
    )
    actualiser.trigger()
    actualiser.trigger()  # impatience : un seul appel à la fois
    noter("pendant")
    yield from fin_de_l_appel(action)
    noter("apres")


def fin_de_l_appel(action):
    for _ in range(300):
        yield 0.1
        if not action.actualisation.en_cours:
            return
    raise RuntimeError("L'appel à lmelp ne finit pas")

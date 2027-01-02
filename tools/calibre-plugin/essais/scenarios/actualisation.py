"""Entrer pendant le premier appel, puis actualiser sans quitter la vue."""


def essai(gui, observer):
    from calibre_plugins.pilote_lmelp.outils import (
        bouton,
        entree,
        fin_de_l_appel,
        photo,
    )

    action = gui.iactions["lmelp"]
    entree(gui, "Mes recommandations").trigger()
    yield 0.2
    observer("premier_calcul", photo(gui))
    yield from fin_de_l_appel(action)
    observer("rempli", photo(gui))

    gui.library_view.select_rows([12])
    gui.search.setEditText("recherche en train d'être tapée")
    bouton(gui, "Actualiser").click()
    observer("pendant", photo(gui))
    observer("bouton_actif", bouton(gui, "Actualiser").isEnabled())
    yield from fin_de_l_appel(action)
    observer("apres", photo(gui))

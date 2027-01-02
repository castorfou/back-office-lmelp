"""Ouvrir une autre bibliothèque pendant la vue, puis revenir."""

import os


def essai(gui, observer):
    from calibre_plugins.pilote_lmelp.outils import entree, fin_de_l_appel, photo

    yield from fin_de_l_appel(gui.iactions["lmelp"])
    chemin = gui.current_db.library_path
    vue = gui.library_view
    vue.column_header.resizeSection(vue.column_map.index("title"), 123)
    gui.current_db.set_marked_ids({2: "à moi"})
    observer("avant", photo(gui))
    entree(gui, "Mes recommandations").trigger()
    yield 0.2
    autre = os.path.join(os.path.dirname(chemin), "autre")
    os.mkdir(autre)
    gui.library_moved(autre)
    yield 0.5
    observer("autre", photo(gui))
    gui.library_moved(chemin)
    yield 0.5
    observer("apres", photo(gui))

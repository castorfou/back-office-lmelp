"""Après le redémarrage : la vue est prête ; l'utilisateur affiche une colonne."""


def essai(gui, observer):
    from calibre_plugins.pilote_lmelp.outils import entree, fin_de_l_appel, photo

    yield from fin_de_l_appel(gui.iactions["lmelp"])
    observer("liste", photo(gui))
    basculer = entree(gui, "Mes recommandations").trigger
    basculer()
    yield 0.2
    observer("vue", photo(gui))
    basculer()
    vue = gui.library_view
    vue.column_header.setSectionHidden(vue.column_map.index("#lmelp_score"), False)
    vue.save_state()

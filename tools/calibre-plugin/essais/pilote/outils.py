"""Ce que les scénarios ont en commun. Une valeur observée doit tenir en JSON."""

from qt.core import QModelIndex


def fin_de_l_appel(action):
    for _ in range(300):
        yield 0.1
        if not action.actualisation.en_cours:
            return
    raise RuntimeError("L'appel à lmelp ne finit pas")


def entree(gui, texte):
    """Entrée du menu « lmelp »."""
    menu = gui.iactions["lmelp"].qaction.menu()
    return next(e for e in menu.actions() if e.text() == texte)


def bouton(gui, texte):
    """Bouton ou case du bandeau."""
    bandeau = gui.iactions["lmelp"].vue.bandeau
    return next(b for b in (bandeau.coche, *bandeau.boutons) if b.text() == texte)


def photo(gui):
    """Tout ce que la vue change dans Calibre, et doit rendre."""
    vue = gui.library_view
    modele = vue.model()
    entete = vue.column_header
    visibles = sorted(
        (i for i in range(entete.count()) if not entete.isSectionHidden(i)),
        key=entete.visualIndex,
    )
    lignes = range(modele.rowCount(QModelIndex()))
    bandeau = gui.iactions["lmelp"].vue.bandeau
    return {
        "livres": [modele.id(ligne) for ligne in lignes],
        "colonnes": [vue.column_map[i] for i in visibles],
        "largeurs": {vue.column_map[i]: entete.sectionSize(i) for i in visibles},
        "premiere_ligne": [str(modele.data(modele.index(0, i))) for i in visibles]
        if lignes
        else None,
        "tri": [list(niveau) for niveau in modele.sort_history],
        "marques": {str(i): m for i, m in gui.current_db.data.marked_ids.items()},
        "recherche": gui.search.current_text,
        "selection": vue.get_selected_ids(),
        "surlignage": modele.highlight_only,
        "colonnes_enregistrees": vue.allow_save_state,
        "bandeau": bandeau.texte.text()
        if bandeau is not None and bandeau.isVisible()
        else None,
        "cochee": entree(gui, "Mes recommandations").isChecked(),
    }


def dates_de_modification(gui):
    base = gui.current_db.new_api
    return {
        str(i): str(base.field_for("last_modified", i)) for i in base.all_book_ids()
    }

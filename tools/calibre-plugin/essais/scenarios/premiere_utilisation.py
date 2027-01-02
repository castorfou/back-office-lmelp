"""Les deux colonnes n'existent pas encore."""


def essai(gui, observer):
    from calibre_plugins.lmelp.adaptateur import recommandations
    from calibre_plugins.pilote_lmelp.outils import (
        dates_de_modification,
        entree,
        fin_de_l_appel,
        photo,
    )

    yield from fin_de_l_appel(gui.iactions["lmelp"])
    faits = []
    reponses = {"colonnes": False, "redemarrer": False}

    def demander(parent, titre, message):
        faits.append("question")
        return reponses["colonnes"]

    def prevenir(message, parent):
        faits.append("redemarrage propose")
        return reponses["redemarrer"]

    recommandations.question_dialog = demander
    recommandations.show_restart_warning = prevenir
    vrai_quit = gui.quit
    gui.quit = lambda **options: faits.append(options)
    basculer = entree(gui, "Mes recommandations").trigger

    def clic(nom):
        faits.clear()
        basculer()
        observer(nom, list(faits))

    def creees():
        colonnes = gui.current_db.field_metadata.custom_field_metadata()
        return sorted(nom for nom in colonnes if nom.startswith("#lmelp"))

    observer("avant", photo(gui))
    observer("dates_avant", dates_de_modification(gui))
    clic("refus")
    observer("colonnes_apres_refus", creees())
    reponses["colonnes"] = True
    clic("accord")
    clic("deuxieme_clic")
    reponses["redemarrer"] = True
    clic("redemarrage")
    observer("apres", photo(gui))
    observer("dates_apres", dates_de_modification(gui))
    gui.quit = vrai_quit

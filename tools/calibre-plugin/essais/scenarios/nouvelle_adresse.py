"""L'adresse change dans les réglages : les scores sont redemandés."""


def essai(gui, observer):
    from calibre_plugins.lmelp.adaptateur.reglages import FenetreReglages, reglages

    action = gui.iactions["lmelp"]
    extension = action.interface_action_base_plugin
    while action.actualisation.en_cours:
        yield 0.1
    observer("avant", reglages["donnees"])

    fenetre = FenetreReglages()
    extension.save_settings(fenetre)  # OK sans rien changer
    observer("appel_inutile", action.actualisation.en_cours)

    fenetre.adresse.setText(reglages["adresse"].replace("127.0.0.1", "localhost"))
    extension.save_settings(fenetre)
    while action.actualisation.en_cours:
        yield 0.1
    observer("apres", reglages["donnees"])

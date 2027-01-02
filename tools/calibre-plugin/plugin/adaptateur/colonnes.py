"""Les deux colonnes de la vue, calculées par Calibre à partir des marques."""

from calibre_plugins.lmelp.adaptateur.reglages import reglages


# (nom interne, titre, modèle, tri) ; la marque est composée par regles/recommandations
COLONNES = (
    (
        "lmelp_score",
        "Score lmelp",
        "program: m = is_marked(); if '\\|' in m then list_item(m, 0, '|') fi",
        "number",
    ),
    (
        "lmelp_masque",
        "Masque",
        "program: m = is_marked(); if '\\|' in m then "
        "strcat(list_item(m, 1, '|'), ' (', list_item(m, 2, '|'), ')') fi",
        "text",
    ),
)
NOMS = ["#" + nom for nom, *_ in COLONNES]


def creer(base):
    """Crée celles qui manquent. Calibre ne sait les montrer qu'après un redémarrage."""
    existantes = base.field_metadata.custom_field_metadata()
    for nom, titre, modele, tri in COLONNES:
        if "#" + nom not in existantes:
            base.create_custom_column(
                nom,
                titre,
                "composite",
                False,
                display={
                    "composite_template": modele,
                    "composite_sort": tri,
                    "make_category": False,
                    "contains_html": False,
                    "use_decorations": 0,
                    "description": "",
                },
            )


def utilisables(gui):
    return all(nom in gui.library_view.column_map for nom in NOMS)


def attendent_un_redemarrage(gui):
    return reglages["colonnes_creees_dans"] == gui.current_db.library_id


def noter_la_creation(gui):
    reglages["colonnes_creees_dans"] = gui.current_db.library_id


def masquer_si_nouvelles(gui):
    """Calibre montre d'office une colonne nouvelle : vide, sauf dans la vue.

    Une seule fois : l'utilisateur peut ensuite les afficher.
    """
    if not attendent_un_redemarrage(gui):
        return
    reglages["colonnes_creees_dans"] = None
    for vue in (gui.library_view, gui.library_view.pin_view):
        for nom in NOMS:
            if nom in vue.column_map:
                vue.column_header.setSectionHidden(vue.column_map.index(nom), True)
    gui.library_view.save_state()

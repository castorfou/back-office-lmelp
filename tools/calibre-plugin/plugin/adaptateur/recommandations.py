"""Vue « Mes recommandations » : la liste de Calibre, réduite le temps de choisir.

Aucun livre n'est modifié : les scores sont des marques, que Calibre oublie en se
fermant. Tout ce que la vue change dans Calibre est noté en entrant et rendu en sortant.
"""

from calibre.gui2 import config, open_url, question_dialog, show_restart_warning
from calibre_plugins.lmelp.adaptateur import colonnes
from calibre_plugins.lmelp.adaptateur.bandeau import Bandeau
from calibre_plugins.lmelp.adaptateur.reglages import reglages
from calibre_plugins.lmelp.regles import recommandations as regles
from qt.core import QIcon, QTimer, QUrl


RECHERCHE = "marked:true"
COLONNES = [
    *colonnes.NOMS,
    "title",
    "authors",
    "series",
    "pubdate",
    "timestamp",
    "size",
    "tags",
]
LARGEURS = {
    "#lmelp_score": 120,
    "#lmelp_masque": 95,
    "title": 380,
    "authors": 200,
    "size": 60,
}


class VueRecommandations:
    """`au_changement()` : la vue s'ouvre ou se ferme."""

    def __init__(self, gui, actualisation, au_changement):
        self.gui = gui
        self.actualisation = actualisation
        self.au_changement = au_changement
        self.active = False
        self.avant = None  # ce qu'il faudra rendre
        self.recherche_de_la_vue = False  # notre recherche, pas celle de l'utilisateur
        self.choix = None
        self.scores_du = None  # date des scores montrés
        self.bandeau = None

    def suivre_les_recherches(self):
        self.gui.search.search.connect(self.recherche_lancee)

    # --- entrer et sortir ---

    def basculer(self):
        if self.active:
            self.sortir()
        elif self.colonnes_pretes():
            self.entrer()
        self.au_changement()  # un clic a déjà changé la coche du menu

    def colonnes_pretes(self):
        if colonnes.utilisables(self.gui):
            return True
        if not colonnes.attendent_un_redemarrage(self.gui):
            if not question_dialog(
                self.gui,
                "Première utilisation",
                "Cette vue a besoin de deux colonnes, « Score lmelp » et « Masque »."
                " Les ajouter à cette bibliothèque ? Vos livres ne sont pas modifiés.",
            ):
                return False
            colonnes.creer(self.gui.current_db)
            colonnes.noter_la_creation(self.gui)
        if show_restart_warning(
            "Les colonnes sont ajoutées. La vue sera prête après un redémarrage de"
            " Calibre.",
            self.gui,
        ):
            self.gui.quit(restart=True)
        return False

    def entrer(self):
        vue = self.gui.library_view
        self.avant = {
            "colonnes": vue.get_state(),
            "tri": list(vue.model().sort_history),
            "marques": dict(self.gui.current_db.data.marked_ids),
            "recherche": self.gui.search.current_text,
            "selection": vue.get_selected_ids(),
        }
        self.active = True
        self.reduire_les_colonnes()
        self.marquer()
        self.recherche_de_la_vue = True
        try:
            self.gui.search.set_search_string(RECHERCHE)
        finally:
            self.recherche_de_la_vue = False
        vue.multisort([("#lmelp_score", False), ("title", True)])
        vue.set_current_row(0)
        vue.scrollToTop()
        self.montrer_le_bandeau()

    def reduire_les_colonnes(self):
        vue = self.gui.library_view
        etat = vue.get_state()
        reste = [nom for nom in vue.column_map if nom not in COLONNES]
        # « ondevice » : Calibre la montre et la cache lui-même
        reste.remove("ondevice")
        etat["hidden_columns"] = reste
        ordre = ["ondevice", *COLONNES, *reste]
        etat["column_positions"] = {nom: rang for rang, nom in enumerate(ordre)}
        etat["column_sizes"] = etat["column_sizes"] | LARGEURS
        etat["sort_history"] = []  # triée plus tard, une seule fois
        vue.apply_state(etat, save_state=False)
        # Sinon Calibre garderait ces colonnes pour toujours. apply_state le remet à True.
        vue.allow_save_state = False

    def sortir(self, recherche=None):
        """`recherche` : celle que l'utilisateur vient de lancer, à garder."""
        self.active = False  # d'abord : rendre la recherche ne fait pas ressortir
        self.bandeau.hide()
        vue = self.gui.library_view
        modele = vue.model()
        modele.set_highlight_only(config["highlight_search_matches"])
        self.gui.current_db.set_marked_ids(self.avant["marques"])
        if recherche is None:
            self.gui.search.set_search_string(self.avant["recherche"])
        else:
            # Refaite avec ses marques et ses réglages, sans toucher au texte tapé
            modele.search(recherche)
        # Calibre ne rend que trois niveaux de tri si on ne lui dit rien
        vue.apply_state(
            self.avant["colonnes"],
            max_sort_levels=len(self.avant["tri"]),
            save_state=False,
        )
        modele.sort_history = self.avant["tri"]  # sans les colonnes de la vue
        vue.allow_save_state = True
        if recherche is None:
            vue.select_rows(self.avant["selection"])
        self.avant = None

    def recherche_lancee(self, texte):
        if self.active and not self.recherche_de_la_vue:
            # Après Calibre, qui reçoit le même signal
            QTimer.singleShot(0, lambda: self.suivre_la_recherche(texte))

    def suivre_la_recherche(self, texte):
        if not self.active:
            return
        if texte.strip() == RECHERCHE:
            self.remplir()  # la bibliothèque virtuelle a pu changer
        else:
            self.sortir(recherche=texte)
            self.au_changement()

    def emplacement_change(self, emplacement):
        """La liste montre la bibliothèque ou le contenu de la liseuse."""
        if self.bandeau is not None:
            self.bandeau.setVisible(self.active and emplacement == "library")

    # --- remplir ---

    def marquer(self):
        donnees = reglages["donnees"] or {"recus_le": None, "livres": []}
        self.scores_du = donnees["recus_le"]
        self.choix = regles.choisir(
            donnees["livres"],
            self.etats_des_livres(),
            reglages["un_seul_critique"],
        )
        marques = {x["calibre_id"]: regles.marque(x) for x in self.choix.livres}
        # Calibre tire au hasard une couleur d'épingle par marque, donc par score. Ce
        # détail interne peut disparaître : les épingles seraient alors de couleur.
        icones = getattr(self.gui.library_view.model(), "marked_text_icons", None)
        if icones is not None:
            epingle = ("#000", QIcon.ic("marked.png"))
            icones.update(dict.fromkeys(marques.values(), epingle))
        self.gui.current_db.set_marked_ids(marques)
        # En mode « surligner les résultats », une recherche ne réduit pas la liste
        self.gui.library_view.model().set_highlight_only(False)

    def etats_des_livres(self):
        """Colonne Read et étiquettes des livres de la bibliothèque virtuelle active."""
        base = self.gui.current_db
        visibles = base.data.search_getting_ids(
            "", base.data.get_search_restriction(), sort_results=False
        )
        lire = base.new_api.field_for
        return {i: (lire("#read", i), lire("tags", i) or ()) for i in visibles}

    def remplir(self):
        """Refait la liste sans quitter la vue ; le livre sélectionné le reste."""
        vue = self.gui.library_view
        livre = vue.current_id
        self.marquer()
        # Sans passer par la zone de recherche : l'utilisateur est peut-être en train
        # d'y écrire
        vue.model().search(RECHERCHE)
        vue.resort()
        if not vue.select_rows([livre]):
            vue.set_current_row(0)
        self.mettre_a_jour_le_bandeau()

    def suivre_l_actualisation(self):
        if not self.active:
            return
        donnees = reglages["donnees"]
        if donnees and donnees["recus_le"] != self.scores_du:
            self.remplir()
        else:
            self.mettre_a_jour_le_bandeau()

    # --- bandeau ---

    def montrer_le_bandeau(self):
        if self.bandeau is None:
            self.bandeau = Bandeau(
                self.gui,
                self.inclure_un_seul_critique,
                [
                    ("Fiche lmelp", self.ouvrir_la_fiche),
                    ("Actualiser", self.actualisation.lancer),
                    ("Quitter la vue", self.basculer),
                ],
            )
        self.bandeau.show()
        self.mettre_a_jour_le_bandeau()

    def mettre_a_jour_le_bandeau(self):
        en_cours = self.actualisation.en_cours
        self.bandeau.texte.setText(
            regles.bandeau(
                reglages["adresse"],
                self.scores_du,
                en_cours,
                self.actualisation.panne,
                proposes=len(self.choix.livres) - self.choix.ajoutes,
                total=self.choix.total,
                ajoutes=self.choix.ajoutes,
            )
        )
        self.bandeau.coche.setChecked(reglages["un_seul_critique"])
        self.bandeau.boutons[1].setEnabled(not en_cours)

    def inclure_un_seul_critique(self, oui):
        reglages["un_seul_critique"] = oui
        self.remplir()

    def ouvrir_la_fiche(self):
        selectionne = self.gui.library_view.current_id
        for livre in self.choix.livres:
            if livre["calibre_id"] == selectionne:
                open_url(QUrl(f"{reglages['adresse']}/livre/{livre['livre_id']}"))

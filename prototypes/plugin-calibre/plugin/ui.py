# ruff: noqa
# PROTOTYPE jetable (ticket #550) : trois variantes de la vue « Mes recommandations »
# dans la vraie liste de Calibre. Les scores viennent de scores.json (instantané), pas
# de lmelp : l'attente et la panne sont simulées. Refuse toute bibliothèque sans
# fichier PROTOTYPE, pour ne jamais tourner sur la vraie.
import json
import os
import time

from calibre.gui2 import error_dialog, open_url, question_dialog
from calibre.gui2.actions import InterfaceAction
from calibre.gui2.threaded_jobs import ThreadedJob
from calibre.utils.config import JSONConfig
from qt.core import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QIcon,
    QLabel,
    QMenu,
    QPixmap,
    QTimer,
    QToolButton,
    QUrl,
)


prefs = JSONConfig("plugins/lmelp_proto")
prefs.defaults["variante"] = "C"
prefs.defaults["un_critique"] = False
prefs.defaults["scores"] = []
prefs.defaults["date"] = None
LMELP = os.environ.get("LMELP_URL", "https://lmelp.ascot63.synology.me")
NB = 20
VARIANTES = {
    "A": "A - Discrète : le bouton filtre, rien d'autre",
    "B": "B - Bandeau au-dessus de la liste, tes colonnes",
    "C": "C - Bandeau et colonnes réduites pour choisir",
}
# Le score et la moyenne voyagent dans la marque : « 8.21|8.5|4 »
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
        "program: m = is_marked(); if '\\|' in m then strcat(list_item(m, 1, '|'), ' (', list_item(m, 2, '|'), ')') fi",
        "text",
    ),
)
COLONNES_C = [
    "#lmelp_score",
    "#lmelp_masque",
    "title",
    "authors",
    "series",
    "pubdate",
    "timestamp",
    "size",
    "tags",
]


def charger(donnees, panne, abort=None, log=None, notifications=None):
    time.sleep(1 if panne else float(os.environ.get("LMELP_ATTENTE", 6)))
    if panne:
        raise OSError("lmelp injoignable (simulé)")
    return json.loads(donnees)


class VueRecommandations(InterfaceAction):
    name = "lmelp PROTOTYPE"
    action_spec = (
        "Mes recommandations",
        "rating.png",
        "Mes prochaines lectures, par score lmelp",
        "Ctrl+Shift+L",
    )
    action_add_menu = True
    popup_type = QToolButton.ToolButtonPopupMode.MenuButtonPopup
    action_type = "current"

    def genesis(self):
        self.active = self.en_cours = self.panne = False
        self.erreur = None
        self.avant = None
        self.bandeau = None
        self.nouveaux = False
        image = QPixmap()
        image.loadFromData(self.load_resources(["lmelp.png"])["lmelp.png"])
        self.qaction.setIcon(QIcon(image))
        self.qaction.setCheckable(True)
        self.qaction.triggered.connect(self.basculer)
        self.menu = QMenu(self.gui)
        self.qaction.setMenu(self.menu)
        self.menu.aboutToShow.connect(self.remplir_menu)

    def initialization_complete(self):
        self.gui.search.search.connect(self.recherche_changee)
        if self.copie():
            QTimer.singleShot(1500, self.actualiser)

    def copie(self):
        return os.path.exists(
            os.path.join(self.gui.current_db.library_path, "PROTOTYPE")
        )

    # --- menu -----------------------------------------------------------
    def remplir_menu(self):
        m = self.menu
        m.clear()
        m.addAction("Actualiser les scores", self.actualiser).setEnabled(
            not self.en_cours
        )
        m.addAction("Ouvrir la fiche lmelp du livre sélectionné", self.ouvrir_fiche)
        a = m.addAction("Inclure les livres notés par un seul critique")
        a.setCheckable(True)
        a.setChecked(prefs["un_critique"])
        a.triggered.connect(self.changer_critique)
        m.addSeparator()
        for cle, nom in VARIANTES.items():
            a = m.addAction("PROTOTYPE " + nom)
            a.setCheckable(True)
            a.setChecked(prefs["variante"] == cle)
            a.triggered.connect(lambda _=False, c=cle: self.changer_variante(c))
        a = m.addAction("PROTOTYPE simuler lmelp injoignable")
        a.setCheckable(True)
        a.setChecked(self.panne)
        a.triggered.connect(lambda c: setattr(self, "panne", c))

    def changer_variante(self, cle):
        etait = self.active
        if etait:
            self.sortir()
        prefs["variante"] = cle
        if etait:
            self.entrer()

    def changer_critique(self, coche):
        prefs["un_critique"] = bool(coche)
        if self.active:
            self.appliquer()

    # --- scores ---------------------------------------------------------
    def actualiser(self):
        if self.en_cours:
            return
        self.en_cours = True
        self.maj_bandeau()
        donnees = self.load_resources(["scores.json"])["scores.json"]
        self.gui.job_manager.run_threaded_job(
            ThreadedJob(
                "lmelp",
                "Scores lmelp",
                charger,
                (donnees, self.panne),
                {},
                self.Dispatcher(self.recus),
            )
        )

    def recus(self, job):
        self.en_cours = False
        if job.failed:
            self.erreur = "lmelp injoignable"
        else:
            self.erreur = None
            premiere = not prefs["scores"]
            prefs["scores"] = job.result
            prefs["date"] = time.time()
            if self.active:
                self.appliquer()
            elif premiere:
                self.gui.status_bar.show_message("Scores lmelp reçus", 5000)
        self.maj_bandeau()

    # --- vue ------------------------------------------------------------
    def basculer(self):
        self.sortir() if self.active else self.entrer()

    def entrer(self):
        self.qaction.setChecked(False)
        if not self.copie():
            return error_dialog(
                self.gui,
                "PROTOTYPE",
                "Cette bibliothèque n'est pas la copie créée par lancer.sh.",
                show=True,
            )
        if not self.colonnes_pretes():
            return None
        vue = self.gui.library_view
        self.avant = {
            "etat": vue.get_state(),
            "recherche": self.gui.search.current_text,
            "marques": dict(self.gui.current_db.data.marked_ids),
            "livre": vue.current_id,
        }
        vue.allow_save_state = False
        self.active = True
        self.qaction.setChecked(True)
        if prefs["variante"] == "C":
            self.reduire_colonnes()
        elif "#lmelp_score" in vue.column_map:
            self.avancer_score()
        vue.allow_save_state = False
        self.appliquer()
        if prefs["variante"] != "A":
            self.montrer_bandeau()

    def colonnes_pretes(self):
        db = self.gui.current_db
        existantes = db.field_metadata.custom_field_metadata()
        manquantes = [c for c in COLONNES if "#" + c[0] not in existantes]
        if not manquantes:
            return True
        if question_dialog(
            self.gui,
            "Première utilisation",
            "Deux colonnes vont être ajoutées (score et moyenne du Masque). Calibre doit ensuite redémarrer, une seule fois. Continuer ?",
        ):
            for label, nom, modele, tri in manquantes:
                db.create_custom_column(
                    label,
                    nom,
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
            self.gui.quit(restart=True)
        return False

    def choisir(self):
        db = self.gui.current_db
        # Livres non lus d'après Calibre, dans la bibliothèque virtuelle active
        permis = set(
            db.data.search_getting_ids(
                'not #read:yes and not tags:"=lu" and not tags:"=onkindle"',
                "",
                use_virtual_library=True,
            )
        )
        livres = [s for s in prefs["scores"] if s["calibre_id"] in permis]
        livres.sort(key=lambda s: -s["score"])
        plusieurs = [s for s in livres if s["nb_critiques"] >= 2]
        self.total = len(plusieurs)
        # L'option ajoute des livres aux 20 recommandations, elle n'en retire aucune
        self.ajoutes = (
            [s for s in livres if s["nb_critiques"] == 1]
            if prefs["un_critique"]
            else []
        )
        return plusieurs[:NB] + self.ajoutes

    def appliquer(self):
        self.livres = self.choisir()
        marques = {
            s[
                "calibre_id"
            ]: f"{s['score']:.2f}|{s['masque_moyenne']}|{s['nb_critiques']}"
            for s in self.livres
        }
        # Sinon Calibre tire une couleur d'épingle au hasard par score (cache interne)
        icone = QIcon.ic("marked.png")
        self.gui.library_view.model().marked_text_icons.update(
            dict.fromkeys(marques.values(), ("#000", icone))
        )
        self.gui.current_db.set_marked_ids(marques)
        self.interne = True
        self.gui.search.set_search_string("marked:true")
        self.interne = False
        vue = self.gui.library_view
        vue.multisort([("#lmelp_score", False), ("title", True)])
        if self.livres:
            vue.set_current_row(0)
        vue.scrollToTop()
        self.maj_bandeau()

    def sortir(self, garder_recherche=False):
        self.active = False
        self.qaction.setChecked(False)
        if self.bandeau:
            self.bandeau.hide()
        vue = self.gui.library_view
        self.gui.current_db.set_marked_ids(self.avant["marques"])
        if not garder_recherche:
            self.gui.search.set_search_string(self.avant["recherche"])
        vue.apply_state(self.avant["etat"], save_state=False)
        vue.allow_save_state = True
        if not garder_recherche and self.avant["livre"]:
            vue.select_rows([self.avant["livre"]])
        self.gui.status_bar.clear_message()

    interne = False

    def recherche_changee(self, texte):
        # L'utilisateur tape ou efface une recherche : il quitte la vue, sa recherche reste
        if (
            self.active
            and not self.interne
            and str(texte or "").strip() != "marked:true"
        ):
            QTimer.singleShot(
                0, lambda: self.active and self.sortir(garder_recherche=True)
            )

    def avancer_score(self):
        """Score et moyenne juste après le titre, le temps de la vue."""
        vue = self.gui.library_view
        h, cm = vue.column_header, vue.column_map
        for nom in ("#lmelp_masque", "#lmelp_score"):
            i = cm.index(nom)
            h.setSectionHidden(i, False)
            h.moveSection(
                h.visualIndex(i),
                h.visualIndex(cm.index("title"))
                + (0 if h.visualIndex(i) < h.visualIndex(cm.index("title")) else 1),
            )
            h.resizeSection(i, 95)

    def reduire_colonnes(self):
        vue = self.gui.library_view
        etat = vue.get_state()
        cols = [c for c in COLONNES_C if c in vue.column_map]
        reste = [c for c in vue.column_map if c not in cols]
        etat["hidden_columns"] = [c for c in reste if c != "ondevice"]
        ordre = ["ondevice"] + cols + [c for c in reste if c != "ondevice"]
        etat["column_positions"] = {c: i for i, c in enumerate(ordre)}
        etat["column_sizes"].update(
            {
                "#lmelp_score": 95,
                "#lmelp_masque": 95,
                "title": 380,
                "authors": 200,
                "size": 60,
            }
        )
        vue.apply_state(etat, save_state=False)

    def shutting_down(self):
        if self.active:
            self.sortir()

    def library_changed(self, db):
        self.active = False
        self.qaction.setChecked(False)
        if self.bandeau:
            self.bandeau.hide()

    # --- bandeau --------------------------------------------------------
    def montrer_bandeau(self):
        if self.bandeau is None:
            b = self.bandeau = QFrame(self.gui)
            b.setFrameShape(QFrame.Shape.StyledPanel)
            l = QHBoxLayout(b)
            l.setContentsMargins(8, 3, 8, 3)
            self.texte = QLabel(b)
            self.coche = QCheckBox("Inclure un seul critique", b)
            self.coche.clicked.connect(self.changer_critique)
            l.addWidget(self.texte, 1)
            l.addWidget(self.coche)
            self.boutons = {}
            for nom, f in (
                ("Fiche lmelp", self.ouvrir_fiche),
                ("Actualiser", self.actualiser),
                ("Mes lectures", self.vers_lectures),
                ("Quitter la vue", self.sortir),
            ):
                t = self.boutons[nom] = QToolButton(b)
                t.setText(nom)
                t.clicked.connect(lambda _=False, f=f: f())
                l.addWidget(t)
            self.placer(b)
        self.bandeau.show()
        self.maj_bandeau()

    def vers_lectures(self):
        # Fonction sœur, dans l'autre prototype (ticket #552)
        a = self.gui.iactions.get("lmelp MENAGE PROTOTYPE")
        if a:
            a.ouvrir()

    def placer(self, b):
        # Entre les onglets de bibliothèque virtuelle et la zone de la liste
        lay = self.gui.centralwidget.layout()
        lay.insertWidget(lay.indexOf(self.gui.layout_container), b)

    def maj_bandeau(self):
        if not self.active:
            return
        date = (
            time.strftime("%d/%m à %H:%M", time.localtime(prefs["date"]))
            if prefs["date"]
            else None
        )
        if not prefs["scores"]:
            t = (
                "Calcul des scores par lmelp…"
                if self.en_cours
                else "Aucun score reçu de lmelp"
            )
        elif not self.livres:
            t = "Aucune recommandation dans cette bibliothèque virtuelle"
        else:
            t = f"{len(self.livres) - len(self.ajoutes)} recommandations sur {self.total}"
            if self.ajoutes:
                t += f" + {len(self.ajoutes)} avec un seul critique"
        if date:
            t += f" · scores du {date}"
        if self.en_cours and prefs["scores"]:
            t += " · actualisation…"
        elif self.erreur:
            t += f" · {self.erreur}"
        if self.bandeau and prefs["variante"] != "A":
            self.texte.setText(t)
            self.coche.setChecked(prefs["un_critique"])
            self.boutons["Actualiser"].setEnabled(not self.en_cours)
        else:
            self.gui.status_bar.show_message(t, 0, show_notification=False)

    def ouvrir_fiche(self):
        i = self.gui.library_view.current_id
        s = next((s for s in prefs["scores"] if s["calibre_id"] == i), None)
        if s is None:
            return error_dialog(
                self.gui, "Fiche lmelp", "Ce livre n'a pas de score lmelp.", show=True
            )
        open_url(QUrl(f"{LMELP}/livre/{s['livre_id']}"))

# ruff: noqa
# PROTOTYPE (ticket #552) : l'état du ménage et les gestes, communs aux trois variantes.
import json
import os

from calibre.db.listeners import EventType
from calibre.devices.folder_device.driver import FOLDER_DEVICE
from qt.core import QTimer


P, STATUT, DEBUT, FIN, MD5 = (
    "#ko_progfloat",
    "#ko_status",
    "#ko_start",
    "#ko_finish",
    "#ko_md5",
)


def absent(d):
    return d is None or d.year < 1000


class Moteur:
    def __init__(self, gui, dispatcher, babelio):
        self.gui = gui
        self.babelio = {int(k): v for k, v in json.loads(babelio).items()}
        self.abonnes = []
        self.journal = []
        self.signal = dispatcher(self.change)
        self.attente = False
        gui.job_manager.job_done.connect(lambda _: self.plus_tard())

    # --- lecture --------------------------------------------------------
    @property
    def db(self):
        return self.gui.current_db.new_api

    def brancher(self):
        # Calibre ne garde qu'une référence faible : il faut tenir la méthode soi-même
        self.ecouteur = self.evenement
        self.db.add_listener(self.ecouteur)

    def evenement(self, type_, lib, donnees):
        # Appelé hors du fil de l'interface
        if type_ is EventType.metadata_changed:
            self.signal(donnees[0])

    def change(self, champ):
        # Décocher Read à la main ne relance pas la règle ; une synchro KOReader, si
        if champ in (P, STATUT):
            self.regle = True
        self.plus_tard()

    regle = False

    def plus_tard(self):
        if not self.attente:
            self.attente = True
            QTimer.singleShot(400, self.reagir)

    def reagir(self):
        self.attente = False
        if self.regle:
            self.regle = False
            self.regle_100()
        self.etiqueter_presents()
        for f in self.abonnes:
            f()

    def cherche(self, q):
        return set(
            self.gui.current_db.data.search_getting_ids(q, "", use_virtual_library=True)
        )

    def val(self, champ, i):
        return self.db.field_for(champ, i)

    def titre(self, i):
        return self.val("title", i)

    def tags(self, i):
        return set(self.val("tags", i) or ())

    def connectee(self):
        # Seule la fausse liseuse (un dossier) est acceptée : jamais la vraie Kindle
        dm = self.gui.device_manager
        return bool(dm.is_device_present) and isinstance(dm.device, FOLDER_DEVICE)

    def chemins(self, ids):
        if not self.connectee() or self.gui.memory_view.model().db is None:
            return {}
        r = self.gui.memory_view.model().paths_for_db_ids(set(ids), as_map=True)
        return {k: v for k, v in r.items() if v}

    def presents(self):
        return set(self.chemins(self.cherche("")))

    def problemes(self, i):
        r = []
        if not self.val("rating", i):
            r.append("note absente")
        d, f = self.val(DEBUT, i), self.val(FIN, i)
        if absent(d):
            r.append("début absent")
        if absent(f):
            r.append("fin absente")
        if not absent(d) and not absent(f) and f.date() < d.date():
            r.append("fin avant le début")
        return r

    def etat(self):
        sur = self.presents()
        lus = self.cherche("#read:yes")
        ranger = self.cherche(
            '#read:yes and (not tags:"=lu" or tags:"=onkindle" or #ko_md5:true)'
        )
        babelio = self.cherche('tags:"=lu" and not tags:"=babelio"')
        supprimer = lus & sur
        seance = ranger | babelio | supprimer
        e = {
            "connectee": self.connectee(),
            "sur": sur,
            "seance": seance,
            "en_cours": self.cherche('not #read:yes and #ko_status:"=reading"'),
            "verifier": {i: p for i in seance if (p := self.problemes(i))},
            "ranger": ranger,
            "babelio": babelio,
            "supprimer": supprimer,
            "sans_md5": {i for i in sur - lus if not self.val(MD5, i)},
            "fantomes": self.cherche('tags:"=onkindle" and not #read:yes') - sur
            if self.connectee()
            else set(),
        }
        return e

    def trier(self, ids):
        def cle(i):
            f = self.val(FIN, i)
            return (absent(f), "" if absent(f) else f.isoformat(), self.titre(i))

        return sorted(ids, key=cle)

    # --- gestes ---------------------------------------------------------
    def ecrire(self, champ, valeurs):
        self.db.set_field(champ, valeurs)
        self.gui.library_view.model().refresh_ids(list(valeurs))

    def etiqueter(self, ids, plus=(), moins=()):
        self.ecrire(
            "tags",
            {i: tuple(sorted((self.tags(i) | set(plus)) - set(moins))) for i in ids},
        )
        self.gui.tags_view.recount()

    def finir(self, ids):
        self.ecrire("#read", dict.fromkeys(ids, True))
        self.ecrire(STATUT, dict.fromkeys(ids, "complete"))

    def regle_100(self):
        ids = {
            i
            for i in self.cherche("#ko_progfloat:>=0.995")
            if self.val(STATUT, i) != "abandoned"
            and (not self.val("#read", i) or self.val(STATUT, i) != "complete")
        }
        if ids:
            self.finir(ids)
            self.journal.append(
                "Lu coché (100 %) : " + ", ".join(self.titre(i) for i in ids)
            )
        return ids

    def etiqueter_presents(self):
        ids = {
            i
            for i in self.presents()
            if not self.val("#read", i) and "onkindle" not in self.tags(i)
        }
        if ids:
            self.etiqueter(ids, plus=["onkindle"])
            self.journal.append(
                "onkindle posé : " + ", ".join(self.titre(i) for i in ids)
            )
        return ids

    def ranger(self, ids):
        self.etiqueter(ids, plus=["lu"], moins=["onkindle"])
        self.ecrire(MD5, dict.fromkeys(ids, None))

    def supprimer(self, ids):
        if not self.connectee():
            return
        modele = self.gui.memory_view.model()
        paires = modele.paths_for_db_ids(set(ids))
        chemins = [b.path for _, b in paires]
        job = self.gui.remove_paths(chemins)
        self.gui.iactions["Remove Books"].delete_memory[job] = (chemins, modele)
        modele.mark_for_deletion(job, [r for r, _ in paires], rows_are_ids=True)

    def fausse_liseuse(self, oui):
        if oui:
            dossier = os.path.join(
                os.path.dirname(self.gui.current_db.library_path), "fausse-liseuse"
            )
            self.gui.connect_to_folder_named(dossier)
        else:
            self.gui.disconnect_mounted_device()

    def fiche(self, i):
        note = (self.val("rating", i) or 0) / 2

        def j(d):
            return "?" if absent(d) else d.astimezone().strftime("%d/%m/%Y")

        return {
            "titre": self.titre(i),
            "auteur": " & ".join(self.val("authors", i)),
            "note": f"{note:g}/5" if note else "aucune",
            "debut": j(self.val(DEBUT, i)),
            "fin": j(self.val(FIN, i)),
            "url": self.babelio.get(i),
        }

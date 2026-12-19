"""Segments et Passages d'un épisode en base.

- `episode_segments` : un document par épisode, les Segments du .json
  whisper (`-oj`) en ms, sans les Segments vides ou réduits à « ... » ;
- `passages` : un document par Passage, `{episode_oid, titre, livre_oid,
  debut_ms, fin_ms, origine, supprime}`. `titre` (celui du résumé) et
  `episode_oid` l'identifient tant que le livre n'est pas validé ; `livre_oid`
  est posé dès que le titre a un livre en base. Section et auteur ne sont pas
  stockés : ils se lisent dans le résumé.

Un livre cité par plusieurs critiques a un Passage par citation : les citations
après la première portent `critique`.

Un Passage partagé (`partage_avec`, `partage_critique`, `partage_rang`) vaut pour plusieurs livres :
le suiveur recopie les bornes de sa référence (`synchroniser_partages`), pour que
les lecteurs n'y voient qu'un Passage ordinaire.

Un Passage corrigé à la main (`origine: "corrige"`) ou supprimé
(`supprime: True`) n'est jamais refait par le repérage, et les Passages
automatiques voisins s'arrêtent à ses bornes.

`episode_oid` et `livre_oid` sont des String, comme dans `avis_critiques`,
`livresauteurs_cache` et `avis`.
"""

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from rapidfuzz import fuzz

from ..utils.rectification import Nature, Paire, SegmentsRectifies, rectifier
from ..utils.reperage_passages import (
    LivreDuResume,
    PassageRepere,
    Segment,
    livres_du_resume,
    reperer_passages,
)
from ..utils.text_utils import normalize_for_matching
from .mongodb_service import mongodb_service


logger = logging.getLogger(__name__)

ORIGINE_AUTO = "auto"
ORIGINE_CORRIGE = "corrige"
TOLERANCE_CONTACT_MS = 10  # deux bornes à moins de 10 ms se touchent
# un Passage repéré plus court (l'appel du critique, « Michel. ») qui touche le
# suivant est présenté avec lui : il partage son Passage
PARTAGE_AUTO_MS = 2_000


class CorrectionRefuseeError(ValueError):
    """Une correction qui casserait l'ordre des Passages."""


class PassageInconnuError(LookupError):
    """Aucun Passage avec cet id."""


class EmissionInconnueError(LookupError):
    """Aucun épisode avec cet id."""


SEUIL_TITRE_PROCHE = 90


def _nom_proche(titre_normalise: str, noms: dict[str, str]) -> str | None:
    """Id du livre dont le nom diffère à peine du titre du résumé, s'il est
    unique : le résumé garde « Peau d'ours » quand le livre validé est « Peau
    d'ourse » (Issue #481)."""
    proches = {
        livre
        for nom, livre in noms.items()
        if fuzz.ratio(nom, titre_normalise) >= SEUIL_TITRE_PROCHE
    }
    return proches.pop() if len(proches) == 1 else None


def _co_auteurs(auteur_normalise: str) -> set[str]:
    """Les auteurs d'un livre à plusieurs mains (« A et B », « A, B », « A & B »),
    noms normalisés : le résumé orthographie souvent mal l'un d'eux, alors que
    l'autre suffit à reconnaître le livre (Issue #486)."""
    parties = re.split(r",|&|\bet\b|\band\b", auteur_normalise)
    return {p.strip() for p in parties if p.strip()}


def _unites_utf16(texte: str) -> int:
    """Longueur du texte pour JavaScript (un emoji compte pour deux)."""
    return len(texte.encode("utf-16-le")) // 2


def segments_de_whisper(whisper: dict[str, Any]) -> list[dict[str, Any]]:
    """Segments d'une sortie whisper.cpp `-oj` (`transcription[].offsets` en ms).

    Les Segments vides ou réduits à « ... » (musique, silence) sont écartés.
    """
    segments = []
    for item in whisper.get("transcription", []):
        texte = item["text"].strip()
        if not texte.strip(". "):
            continue
        segments.append(
            {
                "debut_ms": int(item["offsets"]["from"]),
                "fin_ms": int(item["offsets"]["to"]),
                "texte": texte,
            }
        )
    return segments


def _statut(valide: bool, corrigee: bool) -> str:
    """Pastille d'une émission qui a des Segments."""
    if valide:
        return "valide"
    return "en_cours" if corrigee else "a_verifier"


def _sans_chevauchement(
    passage: dict[str, Any], proteges: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Coupe un Passage automatique aux bornes des Passages corrigés voisins.

    Rend None s'il ne reste rien entre deux bornes corrigées.
    """
    debut, fin = passage["debut_ms"], passage["fin_ms"]
    for protege in proteges:
        if protege["fin_ms"] <= debut or fin <= protege["debut_ms"]:
            continue
        if debut < protege["debut_ms"]:
            fin = protege["debut_ms"]
        else:
            debut = protege["fin_ms"]
    if fin <= debut:
        return None
    return {**passage, "debut_ms": debut, "fin_ms": fin}


def _meme_livre(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Deux Passages du même livre (deux citations) ne se partagent jamais."""
    if a.get("livre_oid") and a.get("livre_oid") == b.get("livre_oid"):
        return True
    return normalize_for_matching(a["titre"]) == normalize_for_matching(b["titre"])


def _partager_les_appels(
    nouveaux: list[dict[str, Any]], autres: list[dict[str, Any]]
) -> None:
    """Un Passage repéré de moins de `PARTAGE_AUTO_MS` qui touche le suivant
    partage le Passage de ce suivant (ou de la référence de ce suivant) : les
    livres présentés en rafale renvoient tous au même Passage. Une référence
    repérée commence alors à l'appel du premier livre (sinon l'appel resterait
    un trou) ; une référence corrigée garde ses bornes."""
    tous = sorted([*nouveaux, *autres], key=lambda p: (p["debut_ms"], p["fin_ms"]))
    # bornes repérées, avant qu'un partage ne les remplace
    bornes = [(p["debut_ms"], p["fin_ms"]) for p in tous]
    reference_de: dict[int, dict[str, Any]] = {}
    for index in range(len(tous) - 2, -1, -1):
        court, suivant = tous[index], tous[index + 1]
        (debut, fin), debut_suivant = bornes[index], bornes[index + 1][0]
        if (
            court.get("origine") != ORIGINE_AUTO
            or fin - debut >= PARTAGE_AUTO_MS
            or abs(debut_suivant - fin) >= TOLERANCE_CONTACT_MS
        ):
            continue
        reference: dict[str, Any] | None = reference_de.get(index + 1, suivant)
        if reference and reference.get("partage_avec"):  # suivant lié à la main
            titre = reference["partage_avec"]
            critique = reference.get("partage_critique") or ""
            reference = next(
                (
                    p
                    for p in tous
                    if p["titre"] == titre
                    and (p.get("critique") or "") == critique
                    and not p.get("partage_avec")
                ),
                None,
            )
        if reference is None or _meme_livre(court, reference):
            continue
        reference_de[index] = reference
        court["partage_avec"] = reference["titre"]
        court["partage_critique"] = reference.get("critique") or ""
        court["partage_rang"] = index  # l'ordre des livres dans l'émission
        if reference.get("origine") == ORIGINE_AUTO:
            reference["debut_ms"] = min(reference["debut_ms"], debut)
    for index, reference in reference_de.items():
        tous[index]["debut_ms"] = reference["debut_ms"]
        tous[index]["fin_ms"] = reference["fin_ms"]


Citation = tuple[str, str]  # (livre, critique), voir `PassagesService._citations`


@dataclass(frozen=True)
class PassagesCalcules:
    """Les Passages que `recalculer()` écrirait pour une émission, calculés
    sans rien écrire : les citations du résumé et le Passage repéré de chaque
    citation qui en a un, dans l'ordre du repérage."""

    citations: dict[Citation, LivreDuResume]
    reperes: list[tuple[Citation, PassageRepere]]
    noms: dict[str, str]

    @staticmethod
    def cles_du_repere(
        citation: Citation, repere: PassageRepere
    ) -> tuple[Citation, Citation]:
        """Un Passage repéré se retrouve par sa citation ou par son titre brut."""
        return citation, (
            PassagesService._cle(repere.livre.titre, None, {}),
            citation[1],
        )

    def cles_du_stocke(self, stocke: dict[str, Any]) -> tuple[Citation, Citation]:
        """Un Passage stocké se retrouve par sa citation (l'id de son livre)
        ou par son titre brut."""
        critique = normalize_for_matching(stocke.get("critique") or "")
        return (
            (
                PassagesService._cle(
                    stocke["titre"], stocke.get("livre_oid"), self.noms
                ),
                critique,
            ),
            (PassagesService._cle(stocke["titre"], None, {}), critique),
        )

    def repere_du_stocke(self, stocke: dict[str, Any]) -> PassageRepere | None:
        """Le Passage repéré de la citation d'un Passage stocké, s'il y en a un."""
        par_cle: dict[Citation, PassageRepere] = {}
        for citation, repere in self.reperes:
            for cle in self.cles_du_repere(citation, repere):
                par_cle.setdefault(cle, repere)
        return next(
            (par_cle[cle] for cle in self.cles_du_stocke(stocke) if cle in par_cle),
            None,
        )


class PassagesService:
    def __init__(self) -> None:
        self.mongodb_service = mongodb_service

    def enregistrer_segments(self, episode_oid: str, whisper: dict[str, Any]) -> None:
        """Enregistre les Segments d'un épisode, puis recalcule ses Passages."""
        self.mongodb_service.get_collection("episode_segments").update_one(
            {"episode_oid": episode_oid},
            {
                "$set": {
                    "segments": segments_de_whisper(whisper),
                    "updated_at": datetime.now(UTC),
                }
            },
            upsert=True,
        )
        self.recalculer(episode_oid)

    def episodes_sans_segments(self) -> list[dict[str, Any]]:
        """Épisodes non masqués qui ont un audio mais pas encore de Segments,
        du plus récent au plus ancien : la file de la retranscription
        horodatée de l'archive."""
        avec_segments = {
            d["episode_oid"]
            for d in self.mongodb_service.get_collection("episode_segments").find(
                {"segments.0": {"$exists": True}}, {"episode_oid": 1}
            )
        }
        episodes = self.mongodb_service.get_collection("episodes").find(
            {
                "masked": {"$ne": True},
                "audio_rel_filename": {"$nin": [None, ""]},
            },
            {"titre": 1, "date": 1},
        )
        resultat = []
        for episode in sorted(
            episodes, key=lambda e: e.get("date") or datetime.min, reverse=True
        ):
            if str(episode["_id"]) in avec_segments:
                continue
            date = episode.get("date")
            resultat.append(
                {
                    "id": str(episode["_id"]),
                    "titre": episode.get("titre"),
                    "date": date.isoformat() if isinstance(date, datetime) else date,
                }
            )
        return resultat

    def segments_de(self, episode_oid: str) -> list[dict[str, Any]]:
        document = self.mongodb_service.get_collection("episode_segments").find_one(
            {"episode_oid": episode_oid}
        )
        return list(document["segments"]) if document else []

    def paires_de_rectification(self, episode_oid: str) -> list[Paire]:
        """Les paires des livres validés de l'émission (entrées du cache au
        statut `mongo`) : l'écriture du résumé (`auteur`, `titre` de l'entrée)
        → le nom de l'auteur et le Titre du livre en base.

        Une requête sur le cache de l'émission, puis une sur `auteurs` et une
        sur `livres`. Une entrée sans livre ou sans auteur en base ne donne
        rien.
        """
        entrees = [
            e
            for e in self.mongodb_service.get_collection("livresauteurs_cache").find(
                {
                    "episode_oid": episode_oid,
                    "status": "mongo",
                    "book_id": {"$ne": None},
                    "author_id": {"$ne": None},
                },
                {"auteur": 1, "titre": 1, "book_id": 1, "author_id": 1},
            )
            if e.get("book_id") and e.get("author_id")
        ]
        if not entrees:
            return []
        noms = {
            a["_id"]: a["nom"]
            for a in self.mongodb_service.get_collection("auteurs").find(
                {"_id": {"$in": list({e["author_id"] for e in entrees})}}, {"nom": 1}
            )
            if a.get("nom")
        }
        titres = {
            livre["_id"]: livre["titre"]
            for livre in self.mongodb_service.get_collection("livres").find(
                {"_id": {"$in": list({e["book_id"] for e in entrees})}}, {"titre": 1}
            )
            if livre.get("titre")
        }
        return [
            Paire(Nature.AUTEUR, e["auteur"], noms[e["author_id"]])
            for e in entrees
            if e.get("auteur") and e["author_id"] in noms
        ] + [
            Paire(Nature.TITRE, e["titre"], titres[e["book_id"]])
            for e in entrees
            if e.get("titre") and e["book_id"] in titres
        ]

    def segments_rectifies(self, episode_oid: str) -> SegmentsRectifies:
        """Les Segments de l'émission tels que l'affichage et le repérage les
        lisent : rectifiés d'après ses livres validés, recalculés à chaque
        lecture (`episode_segments` n'est jamais modifié)."""
        segments = [
            Segment(s["debut_ms"], s["fin_ms"], s["texte"])
            for s in self.segments_de(episode_oid)
        ]
        if not segments:
            return SegmentsRectifies([])
        return rectifier(segments, self.paires_de_rectification(episode_oid))

    def _livres_du_resume(self, episode_oid: str) -> list[LivreDuResume]:
        avis = self.mongodb_service.get_collection("avis_critiques").find_one(
            {"episode_oid": episode_oid}
        )
        if not avis or not avis.get("summary"):
            return []
        return livres_du_resume(avis["summary"], avis.get("livres_ecartes"))

    def _noms_des_livres(
        self, episode_oid: str, lignes: list[LivreDuResume] | None = None
    ) -> dict[str, str]:
        """Nom normalisé → id du livre, pour les livres de l'épisode en base.

        Un livre est connu sous plusieurs noms : le titre extrait du résumé, le
        titre suggéré par Babelio et le titre validé, que la validation écrit
        aussi dans le résumé (« Quiche ta » devient « Kichta ») ; le titre du
        résumé lui-même (`titre_resume`, écrit une fois à la création de l'entrée,
        Issue #482) ; et le titre du
        livre en base, qui reste lié à l'épisode quand un nouveau résumé vide le
        cache livres-auteurs.
        """
        noms: dict[str, str] = {}
        for livre in self.mongodb_service.get_collection("livres").find(
            {"episodes": episode_oid}, {"titre": 1}
        ):
            if livre.get("titre"):
                noms[normalize_for_matching(livre["titre"])] = str(livre["_id"])
        for entree in self.mongodb_service.get_collection("livresauteurs_cache").find(
            {"episode_oid": episode_oid, "book_id": {"$ne": None}}
        ):
            if not entree.get("book_id"):
                continue
            for champ in (
                "titre",
                "titre_resume",
                "suggested_title",
                "validated_title",
            ):
                if entree.get(champ):
                    noms[normalize_for_matching(entree[champ])] = str(entree["book_id"])
        self._aliaser_par_auteur(episode_oid, noms, lignes)
        return noms

    def _aliaser_par_auteur(
        self,
        episode_oid: str,
        noms: dict[str, str],
        lignes: list[LivreDuResume] | None = None,
    ) -> None:
        """Ajoute à `noms` le titre d'une ligne du résumé qu'aucun nom connu ne
        retrouve (« 4 jours sans ma mère » pour « Quatre jours sans ma mère »),
        quand un seul livre de l'émission, pas déjà pris par une autre ligne, a
        le même auteur. Plusieurs livres du même auteur : on ne relie rien."""
        if lignes is None:
            lignes = self._livres_du_resume(episode_oid)
        non_reliees = []
        pris = set()
        for ligne in lignes:
            titre = normalize_for_matching(ligne.titre)
            livre = noms.get(titre) or _nom_proche(titre, noms)
            if livre:
                pris.add(livre)
            else:
                non_reliees.append((titre, normalize_for_matching(ligne.auteur)))
        if not non_reliees:
            return
        auteurs_des_livres = self._auteurs_des_livres(episode_oid, set(noms.values()))
        for titre, auteur in non_reliees:
            memes_auteurs = [a for _, a in non_reliees if a == auteur]
            ligne_auteurs = _co_auteurs(auteur)
            candidats = {
                livre
                for livre, auteurs in auteurs_des_livres.items()
                if livre not in pris
                and (
                    auteur in auteurs
                    or any(ligne_auteurs & _co_auteurs(a) for a in auteurs)
                )
            }
            if auteur and len(memes_auteurs) == 1 and len(candidats) == 1:
                noms[titre] = candidats.pop()

    def _auteurs_des_livres(
        self, episode_oid: str, livres: set[str]
    ) -> dict[str, set[str]]:
        """Livre (id) → noms normalisés de son auteur : celui de la base et ceux
        que le cache a vus (résumé, Babelio, validé)."""
        auteurs: dict[str, set[str]] = {livre: set() for livre in livres}
        for entree in self.mongodb_service.get_collection("livresauteurs_cache").find(
            {"episode_oid": episode_oid, "book_id": {"$ne": None}}
        ):
            for champ in ("auteur", "suggested_author", "validated_author"):
                if entree.get(champ):
                    auteurs.setdefault(str(entree["book_id"]), set()).add(
                        normalize_for_matching(entree[champ])
                    )
        docs = list(
            self.mongodb_service.get_collection("livres").find(
                {"_id": {"$in": [ObjectId(i) for i in livres]}}, {"auteur_id": 1}
            )
        )
        auteur_ids = list({d["auteur_id"] for d in docs if d.get("auteur_id")})
        noms_des_auteurs = {
            a["_id"]: a["nom"]
            for a in self.mongodb_service.get_collection("auteurs").find(
                {"_id": {"$in": auteur_ids}}, {"nom": 1}
            )
            if a.get("nom")
        }
        for livre in docs:
            nom = noms_des_auteurs.get(livre.get("auteur_id"))
            if nom:
                auteurs[str(livre["_id"])].add(normalize_for_matching(nom))
        return auteurs

    @staticmethod
    def _cle(titre: str, livre_oid: str | None, noms: dict[str, str]) -> str:
        """Ce qui identifie le livre d'un Passage : son id s'il est en base,
        sinon le titre du résumé."""
        titre_normalise = normalize_for_matching(titre)
        return (
            livre_oid
            or noms.get(titre_normalise)
            or _nom_proche(titre_normalise, noms)
            or f"titre:{titre_normalise}"
        )

    def _citations(
        self,
        episode_oid: str,
        noms: dict[str, str],
        lignes: list[LivreDuResume] | None = None,
    ) -> dict[tuple[str, str], LivreDuResume]:
        """Les citations du résumé, par (livre, critique) : un livre cité par
        deux critiques a deux citations, donc deux Passages. La première
        citation d'un livre a pour critique « » ; une ligne du même critique
        (ou sans critique) n'en ajoute pas."""
        citations: dict[tuple[str, str], LivreDuResume] = {}
        critiques_vus: dict[str, set[str]] = {}
        for livre in (
            lignes if lignes is not None else self._livres_du_resume(episode_oid)
        ):
            cle = self._cle(livre.titre, None, noms)
            critique = normalize_for_matching(livre.critique)
            vus = critiques_vus.setdefault(cle, set())
            if not vus:
                citations[(cle, "")] = livre
            elif critique and critique not in vus:
                citations[(cle, critique)] = livre
            vus.add(critique)
        return citations

    def _cle_citation(
        self, stocke: dict[str, Any], noms: dict[str, str]
    ) -> tuple[str, str]:
        """La citation d'un Passage stocké : son livre et, pour une citation
        autre que la première, le critique qui la fait."""
        return (
            self._cle(stocke["titre"], stocke.get("livre_oid"), noms),
            normalize_for_matching(stocke.get("critique") or ""),
        )

    def recalculer_pour_avis(self, avis_critique_id: ObjectId | str) -> None:
        """Recalcule les Passages de l'épisode d'un avis critique.

        Un échec est journalisé : il ne doit pas empêcher l'action de
        l'utilisateur (écarter ou rétablir un titre) d'aboutir.
        """
        try:
            avis = self.mongodb_service.get_collection("avis_critiques").find_one(
                {"_id": ObjectId(avis_critique_id)}, {"episode_oid": 1}
            )
            if avis and avis.get("episode_oid"):
                self.recalculer(str(avis["episode_oid"]))
        except Exception as exc:
            logger.error(
                f"Repérage des Passages non recalculé ({avis_critique_id}): {exc}"
            )

    def passages_calcules(
        self, episode_oid: str, segments: list[Segment] | None = None
    ) -> PassagesCalcules:
        """Les Passages que `recalculer()` écrirait, sans rien écrire ni tenir
        compte des Passages protégés. `segments` remplace les Segments
        rectifiés de l'émission (par exemple ceux de whisper tels quels)."""
        if segments is None:
            segments = self.segments_rectifies(episode_oid).segments
        lignes = self._livres_du_resume(episode_oid)
        noms = self._noms_des_livres(episode_oid, lignes)
        citations = self._citations(episode_oid, noms, lignes)
        citation_de = {livre: citation for citation, livre in citations.items()}
        reperes = [
            (citation_de[repere.livre], repere)
            for repere in reperer_passages(segments, lignes).passages
            # ligne du même critique : une seule citation
            if repere.livre in citation_de
        ]
        return PassagesCalcules(citations, reperes, noms)

    def recalculer(self, episode_oid: str) -> None:
        """Repère de nouveau les Passages de l'épisode, corrections conservées.

        Une citation (livre, critique) a au plus un Passage : un Passage corrigé
        ou supprimé protège sa citation, qu'elle soit retrouvée par l'id du livre
        ou par son titre.
        """
        segments = self.segments_rectifies(episode_oid).segments
        if not segments:
            return
        calcul = self.passages_calcules(episode_oid, segments)
        collection = self.mongodb_service.get_collection("passages")
        proteges = [
            p
            for p in collection.find({"episode_oid": episode_oid})
            if p.get("origine") == ORIGINE_CORRIGE or p.get("supprime")
        ]
        cles_protegees: set[Citation] = set()
        for protege in proteges:
            par_livre, par_titre = calcul.cles_du_stocke(protege)
            cles_protegees |= {par_livre, par_titre}
            cle = par_livre[0]
            # le livre d'un Passage corrigé avant sa validation lui est donné
            if not protege.get("livre_oid") and not cle.startswith("titre:"):
                collection.update_one(
                    {"_id": protege["_id"]}, {"$set": {"livre_oid": cle}}
                )
        bornes_corrigees = [p for p in proteges if not p.get("supprime")]

        maintenant = datetime.now(UTC)
        nouveaux = []
        for citation, repere in calcul.reperes:
            if cles_protegees.intersection(calcul.cles_du_repere(citation, repere)):
                continue
            cle, occurrence = citation
            document = {
                "episode_oid": episode_oid,
                "titre": repere.livre.titre,
                "livre_oid": None if cle.startswith("titre:") else cle,
                "debut_ms": repere.debut_ms,
                "fin_ms": repere.fin_ms,
                "origine": ORIGINE_AUTO,
                "supprime": False,
                "updated_at": maintenant,
            }
            if occurrence:
                document["critique"] = repere.livre.critique
            passage = _sans_chevauchement(document, bornes_corrigees)
            if passage:
                nouveaux.append(passage)
        _partager_les_appels(nouveaux, bornes_corrigees)

        # les nouveaux Passages sont prêts avant de retirer les anciens
        collection.delete_many(
            {
                "episode_oid": episode_oid,
                "origine": ORIGINE_AUTO,
                "supprime": {"$ne": True},
            }
        )
        if nouveaux:
            collection.insert_many(nouveaux)
        self.synchroniser_partages(episode_oid)

    def _reference_de(
        self,
        suiveur: dict[str, Any],
        references: list[dict[str, Any]],
        noms: dict[str, str],
    ) -> dict[str, Any] | None:
        """Le Passage (visible, non suiveur) dont le suiveur partage les bornes."""
        cible = self._cle(suiveur["partage_avec"], None, noms)
        brute = self._cle(suiveur["partage_avec"], None, {})
        # un livre cité par deux critiques a deux Passages de même titre :
        # `partage_critique` désigne la citation de la référence
        critique = normalize_for_matching(suiveur.get("partage_critique") or "")
        return next(
            (
                r
                for r in references
                if (
                    self._cle(r["titre"], r.get("livre_oid"), noms) in (cible, brute)
                    or self._cle(r["titre"], None, {}) == brute
                )
                and normalize_for_matching(r.get("critique") or "") == critique
            ),
            None,
        )

    def poser_livres(self, episode_oid: str) -> int:
        """Écrit `livre_oid` sur les Passages de l'épisode qui n'en ont pas
        encore et dont le livre est en base ; retourne leur nombre.

        L'export de lmelp-mobile lit `livre_oid` en base : un Passage qui ne
        l'a pas est écarté, même si la lecture le rattache à son livre par le
        titre. Les Passages protégés (corrigés, figés, supprimés) ne sont pas
        refaits par `recalculer()` : ils reçoivent leur livre ici.
        """
        collection = self.mongodb_service.get_collection("passages")
        sans_livre = list(
            collection.find(
                {
                    "episode_oid": episode_oid,
                    "$or": [{"livre_oid": None}, {"livre_oid": {"$exists": False}}],
                }
            )
        )
        if not sans_livre:
            return 0
        noms = self._noms_des_livres(episode_oid)
        poses = 0
        for passage in sans_livre:
            cle = self._cle(passage["titre"], None, noms)
            if cle.startswith("titre:"):
                continue
            collection.update_one({"_id": passage["_id"]}, {"$set": {"livre_oid": cle}})
            poses += 1
        return poses

    def rattraper_livres(self) -> int:
        """Pose `livre_oid` sur les Passages de toutes les émissions ;
        retourne le nombre de Passages mis à jour."""
        collection = self.mongodb_service.get_collection("passages")
        episodes = collection.distinct(
            "episode_oid",
            {"$or": [{"livre_oid": None}, {"livre_oid": {"$exists": False}}]},
        )
        return sum(self.poser_livres(str(episode)) for episode in episodes)

    def synchroniser_partages(self, episode_oid: str) -> None:
        """Recopie dans chaque suiveur les bornes (et le figeage) de sa
        référence ; un suiveur dont la référence a disparu perd son lien et
        garde ses dernières bornes."""
        collection = self.mongodb_service.get_collection("passages")
        stockes = list(collection.find({"episode_oid": episode_oid}))
        suiveurs = [
            p for p in stockes if p.get("partage_avec") and not p.get("supprime")
        ]
        if not suiveurs:
            return
        lignes = self._livres_du_resume(episode_oid)
        noms = self._noms_des_livres(episode_oid, lignes)
        # une référence écartée du résumé n'est plus un Passage de l'émission
        resume = self._citations(episode_oid, noms, lignes)
        references = [
            p
            for p in stockes
            if not p.get("supprime")
            and not p.get("partage_avec")
            and self._cle_citation(p, noms) in resume
        ]
        for suiveur in suiveurs:
            reference = self._reference_de(suiveur, references, noms)
            if reference is None:
                collection.update_one(
                    {"_id": suiveur["_id"]}, {"$unset": {"partage_avec": ""}}
                )
                continue
            copie = {
                "debut_ms": reference["debut_ms"],
                "fin_ms": reference["fin_ms"],
                "fige": bool(reference.get("fige")),
            }
            if any(suiveur.get(k) != v for k, v in copie.items()):
                collection.update_one({"_id": suiveur["_id"]}, {"$set": copie})

    def _a_des_segments(self, episode_oid: str) -> bool:
        return (
            self.mongodb_service.get_collection("episode_segments").find_one(
                {"episode_oid": episode_oid, "segments.0": {"$exists": True}},
                {"_id": 1},
            )
            is not None
        )

    def _episode(self, episode_oid: str) -> dict[str, Any]:
        """Date de l'épisode (AAAA-MM-JJ) et validation de ses Passages."""
        episode = (
            self.mongodb_service.get_collection("episodes").find_one(
                {"_id": ObjectId(episode_oid)}, {"date": 1, "passages_valides_le": 1}
            )
            or {}
        )
        date = episode.get("date")
        if isinstance(date, datetime):
            date = date.strftime("%Y-%m-%d")
        return {
            "date": str(date)[:10] if date else None,
            "valide": bool(episode.get("passages_valides_le")),
        }

    def statuts(self) -> dict[str, str]:
        """Pastille de chaque émission qui a des Segments : `valide` (🟢),
        `en_cours` (🔵, corrigée mais pas validée) ou `a_verifier` (🟠). Une
        émission absente n'a pas de Segments (🔴)."""
        avec_segments = [
            d["episode_oid"]
            for d in self.mongodb_service.get_collection("episode_segments").find(
                {"segments.0": {"$exists": True}}, {"episode_oid": 1}
            )
        ]
        valides = {
            str(e["_id"])
            for e in self.mongodb_service.get_collection("episodes").find(
                {
                    "_id": {"$in": [ObjectId(o) for o in avec_segments]},
                    "passages_valides_le": {"$exists": True},
                },
                {"_id": 1},
            )
        }
        corrigees = set(
            self.mongodb_service.get_collection("passages").distinct(
                "episode_oid",
                {"$or": [{"origine": ORIGINE_CORRIGE}, {"supprime": True}]},
            )
        )
        return {o: _statut(o in valides, o in corrigees) for o in avec_segments}

    def _livres_en_base(self, livre_ids: set[str]) -> dict[str, dict[str, str | None]]:
        """Titre et auteur en base de chaque livre : la validation (Babelio) a pu
        corriger le titre du résumé (« Le temps de l'amour » → « Le temps, le
        temps »). Une requête par collection."""
        ids = [ObjectId(i) for i in livre_ids if ObjectId.is_valid(i)]
        if not ids:
            return {}
        livres = list(
            self.mongodb_service.get_collection("livres").find(
                {"_id": {"$in": ids}}, {"titre": 1, "auteur_id": 1}
            )
        )
        auteur_ids = [lv["auteur_id"] for lv in livres if lv.get("auteur_id")]
        noms = (
            {
                a["_id"]: a.get("nom")
                for a in self.mongodb_service.get_collection("auteurs").find(
                    {"_id": {"$in": auteur_ids}}, {"nom": 1}
                )
            }
            if auteur_ids
            else {}
        )
        return {
            str(lv["_id"]): {
                "titre": lv.get("titre"),
                "auteur": noms.get(lv.get("auteur_id")),
            }
            for lv in livres
        }

    def passages_de(
        self, episode_oid: str, avec_segments: bool = True
    ) -> dict[str, Any]:
        """Segments, Passages (dans l'ordre de l'émission) et livres sans Passage.

        Chaque Passage porte son épisode et sa date, de quoi lire son audio.
        Un livre sans Passage dit pourquoi : `pas_de_segments` (l'émission n'a
        pas de transcription horodatée), `supprime` (Passage retiré à la
        correction) ou `non_repere` ; il porte l'id de son livre s'il est en
        base, le titre du résumé pouvant différer du titre validé.

        Le livre de chaque Passage est retrouvé à la lecture. Un Passage dont le
        livre n'est plus dans le résumé (titre écarté) n'est pas rendu ; il
        revient, avec sa correction, si le titre est rétabli.
        """
        lignes = self._livres_du_resume(episode_oid)
        noms = self._noms_des_livres(episode_oid, lignes)
        resume = self._citations(episode_oid, noms, lignes)
        stockes = list(
            self.mongodb_service.get_collection("passages").find(
                {"episode_oid": episode_oid}
            )
        )
        # les livres qui partagent un Passage précèdent sa référence
        visibles = sorted(
            (p for p in stockes if not p.get("supprime")),
            key=lambda p: (
                p["debut_ms"],
                not p.get("partage_avec"),
                p.get("partage_rang") or 0,
            ),
        )
        references = [p for p in visibles if not p.get("partage_avec")]
        references_supprimees = [
            p
            for p in stockes
            if p.get("supprime") and not p.get("a_placer") and not p.get("partage_avec")
        ]

        def critique_de(citation: tuple[str, str]) -> str:
            return resume[citation].critique if citation in resume else ""

        def supprime_partage_avec(stocke: dict[str, Any]) -> str | None:
            """Livre supprimé avec le Passage partagé d'une référence supprimée :
            un seul Passage à restaurer."""
            if not stocke.get("partage_avec"):
                return None
            reference = self._reference_de(stocke, references_supprimees, noms)
            return str(reference["_id"]) if reference else None

        def partage_avec(stocke: dict[str, Any]) -> str | None:
            if not stocke.get("partage_avec"):
                return None
            reference = self._reference_de(stocke, references, noms)
            return str(reference["_id"]) if reference else None

        # un Passage remis à placer est gardé comme supprimé (ni le recalcul ni
        # l'export mobile ne le reprennent), mais son livre est « à placer »
        supprimes = {
            self._cle_citation(p, noms)
            for p in stockes
            if p.get("supprime") and not p.get("a_placer")
        }
        retires_a_la_main = {
            self._cle_citation(p, noms) for p in stockes if p.get("a_placer")
        }
        rectifies = (
            self.segments_rectifies(episode_oid)
            if avec_segments
            else SegmentsRectifies([])
        )
        segments = rectifies.segments
        a_des_segments = bool(segments) or (
            not avec_segments and self._a_des_segments(episode_oid)
        )
        episode = self._episode(episode_oid)
        date = episode["date"]

        def raison(citation: tuple[str, str]) -> str:
            if not a_des_segments:
                return "pas_de_segments"
            return "supprime" if citation in supprimes else "non_repere"

        def livre_id(cle: str) -> str | None:
            return None if cle.startswith("titre:") else cle

        cles = {self._cle_citation(p, noms)[0] for p in stockes}
        en_base = self._livres_en_base(
            {c for c in (cles | {r[0] for r in resume}) if not c.startswith("titre:")}
        )

        def titre(cle: str, titre_resume: str) -> str:
            return (en_base.get(cle) or {}).get("titre") or titre_resume

        def auteur(cle: str, auteur_resume: str) -> str:
            return (en_base.get(cle) or {}).get("auteur") or auteur_resume

        passages = []
        avec_passage = set()
        for stocke in visibles:
            citation = self._cle_citation(stocke, noms)
            cle = citation[0]
            livre = resume.get(citation)
            if livre is None:
                continue
            avec_passage.add(citation)
            passages.append(
                {
                    "id": str(stocke["_id"]),
                    "titre": titre(cle, stocke["titre"]),
                    "titre_resume": stocke["titre"],
                    "auteur": auteur(cle, livre.auteur),
                    "section": int(livre.section),
                    "critique": livre.critique,
                    "livre_id": livre_id(cle),
                    "episode_id": episode_oid,
                    "date": date,
                    "debut_ms": stocke["debut_ms"],
                    "fin_ms": stocke["fin_ms"],
                    "origine": stocke.get("origine", ORIGINE_AUTO),
                    "place_main": bool(stocke.get("place_main")),
                    "fige": bool(stocke.get("fige")),
                    # même Passage qu'un voisin : id du Passage de référence
                    "partage_avec": partage_avec(stocke),
                    # bornes sûres : confirmées une à une ou avec toute l'émission
                    "verifie": bool(stocke.get("fige")) or episode["valide"],
                }
            )

        corrigee = any(
            p.get("origine") == ORIGINE_CORRIGE or p.get("supprime") for p in stockes
        )
        reponse: dict[str, Any] = {
            "segments": [[s.debut_ms, s.fin_ms, s.texte] for s in segments],
            "a_des_segments": a_des_segments,
            "valide": episode["valide"],
            "statut": _statut(episode["valide"], corrigee),
            "passages": passages,
            "supprimes": [
                {
                    "id": str(p["_id"]),
                    "titre": titre(self._cle_citation(p, noms)[0], p["titre"]),
                    "titre_resume": p["titre"],
                    "critique": critique_de(self._cle_citation(p, noms)),
                    "partage_avec": supprime_partage_avec(p),
                }
                for p in stockes
                if p.get("supprime")
                and not p.get("a_placer")
                and self._cle_citation(p, noms) in resume
            ],
            "sans_passage": [
                {
                    "titre": titre(citation[0], livre.titre),
                    "titre_resume": livre.titre,
                    "auteur": auteur(citation[0], livre.auteur),
                    "section": int(livre.section),
                    "critique": livre.critique,
                    "livre_id": livre_id(citation[0]),
                    "raison": raison(citation),
                    "a_placer": citation in retires_a_la_main,
                }
                for citation, livre in resume.items()
                if citation not in avec_passage
            ],
        }
        if avec_segments:
            # mot rectifié : son Segment (index), sa position dans le texte
            # rectifié en unités UTF-16 (celles des chaînes JavaScript), et
            # l'écriture de whisper
            reponse["rectifications"] = [
                {
                    "segment": r.segment,
                    "position": _unites_utf16(segments[r.segment].texte[: r.position]),
                    "whisper": r.whisper,
                    "rectifie": r.rectifie,
                }
                for r in rectifies.rectifications
            ]
        return reponse

    def passages_du_livre(self, livre_oid: str) -> dict[str, Any]:
        """Les Passages d'un livre dans ses émissions, par date, les émissions
        où il n'en a pas, avec la raison, et celles dont les Passages sont validés."""
        livre = self.mongodb_service.get_collection("livres").find_one(
            {"_id": ObjectId(livre_oid)}, {"episodes": 1}
        )
        passages: list[dict[str, Any]] = []
        sans_passage: list[dict[str, Any]] = []
        episodes_valides: list[str] = []
        for episode_oid in (livre or {}).get("episodes") or []:
            emission = self.passages_de(str(episode_oid), avec_segments=False)
            if emission["valide"]:
                episodes_valides.append(str(episode_oid))
            trouves = [p for p in emission["passages"] if p["livre_id"] == livre_oid]
            passages += trouves
            if not trouves:
                absent = next(
                    (s for s in emission["sans_passage"] if s["livre_id"] == livre_oid),
                    None,
                )
                sans_passage.append(
                    {
                        "episode_id": str(episode_oid),
                        "raison": absent["raison"]
                        if absent
                        else (
                            "non_repere"
                            if emission["a_des_segments"]
                            else "pas_de_segments"
                        ),
                    }
                )
        return {
            "passages": sorted(passages, key=lambda p: p["date"] or ""),
            "sans_passage": sans_passage,
            "episodes_valides": episodes_valides,
        }

    def passages_des_livres(self, livre_oids: list[str]) -> dict[str, list[Any]]:
        """Les Passages de plusieurs livres, par date, sans segments.

        Chaque livre demandé a sa clé, avec une liste vide s'il n'a aucun
        Passage. Une émission n'est lue qu'une fois, même si plusieurs livres
        demandés y ont été présentés.
        """
        ids = list(dict.fromkeys(i for i in livre_oids if ObjectId.is_valid(i)))
        resultat: dict[str, list[Any]] = {i: [] for i in ids}
        if not ids:
            return resultat
        livres = self.mongodb_service.get_collection("livres").find(
            {"_id": {"$in": [ObjectId(i) for i in ids]}}, {"episodes": 1}
        )
        livres_par_episode: dict[str, set[str]] = {}
        for livre in livres:
            for episode_oid in livre.get("episodes") or []:
                livres_par_episode.setdefault(str(episode_oid), set()).add(
                    str(livre["_id"])
                )
        for episode_oid, demandes in livres_par_episode.items():
            emission = self.passages_de(episode_oid, avec_segments=False)
            for passage in emission["passages"]:
                if passage["livre_id"] in demandes:
                    resultat[passage["livre_id"]].append(passage)
        for passages in resultat.values():
            passages.sort(key=lambda p: (p["date"] or "", p["debut_ms"]))
        return resultat


class CorrectionPassages:
    """Corrections à la main des Passages d'une émission.

    Une borne se pose à l'heure exacte d'un Segment : un début au début d'une
    phrase, une fin au début ou à la fin d'une phrase. Deux Passages voisins
    partagent une frontière : déplacer le début d'un Passage déplace la fin du
    précédent s'ils se touchaient ou s'ils se chevaucheraient (un trou entre
    eux reste un trou), et symétriquement pour la fin. Toute correction passe
    les Passages touchés en `corrige` et retire la validation de l'émission.
    Elle ne relance pas le repérage : il refait seulement les Passages
    automatiques, en les arrêtant aux bornes des Passages corrigés, ce qui
    donne le même résultat.
    """

    def __init__(self, service: PassagesService) -> None:
        self.service = service

    def _collection(self, nom: str) -> Any:
        return self.service.mongodb_service.get_collection(nom)

    # ------------------------------------------------------------ lectures
    def _passage(self, passage_id: str) -> dict[str, Any]:
        document = (
            self._collection("passages").find_one({"_id": ObjectId(passage_id)})
            if ObjectId.is_valid(passage_id)
            else None
        )
        if not document:
            raise PassageInconnuError(passage_id)
        return dict(document)

    @staticmethod
    def _non_fige(passage: dict[str, Any]) -> dict[str, Any]:
        """Un Passage figé garde ses bornes : on le défige d'abord."""
        if passage.get("fige"):
            raise CorrectionRefuseeError(
                f"« {passage['titre']} » est figé : le défiger d'abord"
            )
        return passage

    def _verifier_episode(self, episode_oid: str) -> None:
        if not ObjectId.is_valid(episode_oid) or not self._collection(
            "episodes"
        ).find_one({"_id": ObjectId(episode_oid)}, {"_id": 1}):
            raise EmissionInconnueError(episode_oid)

    def _visibles(self, episode_oid: str) -> list[dict[str, Any]]:
        """Passages non supprimés, dans l'ordre ; un livre qui partage le
        Passage d'un voisin n'en est pas un : sa référence le représente."""
        return sorted(
            (
                p
                for p in self._collection("passages").find(
                    {"episode_oid": episode_oid, "supprime": {"$ne": True}}
                )
                if not p.get("partage_avec")
            ),
            key=lambda p: p["debut_ms"],
        )

    def _reference(self, passage: dict[str, Any]) -> dict[str, Any]:
        """Le Passage que corrige une action sur ce livre : celui qu'il
        partage, ou le sien."""
        if not passage.get("partage_avec") or passage.get("supprime"):
            return passage
        reference = self.service._reference_de(
            passage,
            self._visibles(passage["episode_oid"]),
            self.service._noms_des_livres(passage["episode_oid"]),
        )
        return dict(reference) if reference else passage

    def _suiveurs(
        self, reference: dict[str, Any], supprimes: bool = False
    ) -> list[dict[str, Any]]:
        """Les livres qui partagent ce Passage, dans l'ordre de l'émission ;
        `supprimes` : ceux qui ont été supprimés avec lui."""
        if reference.get("partage_avec"):
            return []
        noms = self.service._noms_des_livres(reference["episode_oid"])
        etat = {"supprime": True} if supprimes else {"supprime": {"$ne": True}}
        suiveurs = [
            p
            for p in self._collection("passages").find(
                {
                    "episode_oid": reference["episode_oid"],
                    **etat,
                    "partage_avec": {"$nin": [None, ""]},
                }
            )
            if self.service._reference_de(p, [reference], noms) is not None
        ]
        return sorted(
            suiveurs, key=lambda p: (p.get("partage_rang") or 0, str(p["_id"]))
        )

    def _phrases(self, episode_oid: str) -> tuple[set[int], set[int]]:
        """Débuts et fins des Segments de l'émission."""
        segments = self.service.segments_de(episode_oid)
        return {s["debut_ms"] for s in segments}, {s["fin_ms"] for s in segments}

    def _trous(
        self, episode_oid: str, visibles: list[dict[str, Any]]
    ) -> list[tuple[int, int]]:
        """Zones qu'aucun Passage ne couvre : entre deux voisins, et aussi avant
        le premier (depuis 0) et après le dernier (jusqu'à la fin de la dernière
        phrase), pour qu'un livre s'y dépose toujours."""
        segments = self.service.segments_de(episode_oid)
        fin_emission = segments[-1]["fin_ms"] if segments else 0
        bornes = [(0, 0), *((p["debut_ms"], p["fin_ms"]) for p in visibles)]
        bornes.append((fin_emission, fin_emission))
        return [
            (avant[1], apres[0])
            for avant, apres in zip(bornes, bornes[1:], strict=False)
            if apres[0] > avant[1]
        ]

    # ----------------------------------------------------------- écritures
    def _clore_signalements(self, passage: dict[str, Any]) -> None:
        """Une correction à la main du Passage clôt les signalements ouverts de
        son livre, et de ceux qui partagent son Passage ; un recalcul ne passe
        jamais par ici."""
        from .signalements_service import signalements_service

        episode_oid = passage["episode_oid"]
        noms = self.service._noms_des_livres(episode_oid)
        for livre in [passage, *self._suiveurs(passage)]:
            cle = livre.get("livre_oid") or self.service._cle(
                livre["titre"], None, noms
            )
            if not cle.startswith("titre:"):
                signalements_service.clore_pour_correction(episode_oid, cle)

    @staticmethod
    def _clore_signalements_de_l_emission(episode_oid: str) -> None:
        """La validation de l'émission clôt tous ses signalements ouverts."""
        from .signalements_service import signalements_service

        signalements_service.clore_pour_validation(episode_oid)

    def _corriger(self, passage: dict[str, Any], **bornes: int) -> None:
        self._collection("passages").update_one(
            {"_id": passage["_id"]},
            {
                "$set": {
                    **bornes,
                    "origine": ORIGINE_CORRIGE,
                    "updated_at": datetime.now(UTC),
                }
            },
        )
        self._clore_signalements(passage)

    def _marquer(self, passage: dict[str, Any], **champs: Any) -> None:
        self._collection("passages").update_one(
            {"_id": passage["_id"]},
            {"$set": {**champs, "updated_at": datetime.now(UTC)}},
        )
        self._clore_signalements(passage)

    def _devalider_et_relire(self, episode_oid: str) -> dict[str, Any]:
        """Une correction après validation fait repasser l'émission en 🟠."""
        self._collection("episodes").update_one(
            {"_id": ObjectId(episode_oid)}, {"$unset": {"passages_valides_le": ""}}
        )
        self.service.synchroniser_partages(episode_oid)
        self.service.poser_livres(episode_oid)
        return self.service.passages_de(episode_oid, avec_segments=False)

    # ---------------------------------------------------------------- bornes
    def _deplacer(self, passage_id: str, cote: str, ms: int) -> dict[str, Any]:
        """Déplace le début (`cote="debut"`) ou la fin d'un Passage ; la borne
        du voisin de ce côté suit s'ils se touchaient ou se chevaucheraient.
        Sur un livre qui partage un Passage, c'est le Passage partagé qui bouge."""
        passage = self._non_fige(self._reference(self._passage(passage_id)))
        if passage.get("supprime"):
            raise CorrectionRefuseeError("Un Passage supprimé se restaure d'abord")
        debuts, fins = self._phrases(passage["episode_oid"])
        if ms not in debuts and (cote == "debut" or ms not in fins):
            raise CorrectionRefuseeError(
                "Une borne se pose au début ou à la fin d'une phrase"
            )
        visibles = self._visibles(passage["episode_oid"])
        index = next(i for i, p in enumerate(visibles) if p["_id"] == passage["_id"])
        if cote == "debut":
            voisin = visibles[index - 1] if index > 0 else None
            if ms >= passage["fin_ms"]:
                raise CorrectionRefuseeError("Le début doit précéder la fin du Passage")
            if voisin and ms <= voisin["debut_ms"]:
                raise CorrectionRefuseeError(
                    f"Le début ne peut pas précéder celui de « {voisin['titre']} »"
                )
            borne_voisin, autre_borne = "fin_ms", "debut_ms"
            deborde = voisin is not None and voisin["fin_ms"] > ms
        else:
            voisin = visibles[index + 1] if index + 1 < len(visibles) else None
            if ms <= passage["debut_ms"]:
                raise CorrectionRefuseeError("La fin doit suivre le début du Passage")
            if voisin and ms >= voisin["fin_ms"]:
                raise CorrectionRefuseeError(
                    f"La fin ne peut pas dépasser celle de « {voisin['titre']} »"
                )
            borne_voisin, autre_borne = "debut_ms", "fin_ms"
            deborde = voisin is not None and voisin["debut_ms"] < ms
        se_touchaient = (
            voisin is not None
            and abs(voisin[borne_voisin] - passage[autre_borne]) < TOLERANCE_CONTACT_MS
        )
        # un voisin figé ne suit jamais : s'ils se touchaient, un trou s'ouvre
        if voisin and voisin.get("fige") and deborde:
            raise CorrectionRefuseeError(
                f"« {voisin['titre']} » est figé : la borne ne peut pas le chevaucher"
            )
        self._corriger(passage, **{autre_borne: ms})
        if (
            voisin
            and not voisin.get("fige")
            and voisin[borne_voisin] != ms
            and (se_touchaient or deborde)
        ):
            self._corriger(voisin, **{borne_voisin: ms})
        return self._devalider_et_relire(passage["episode_oid"])

    def deplacer_debut(self, passage_id: str, debut_ms: int) -> dict[str, Any]:
        return self._deplacer(passage_id, "debut", debut_ms)

    def deplacer_fin(self, passage_id: str, fin_ms: int) -> dict[str, Any]:
        return self._deplacer(passage_id, "fin", fin_ms)

    # --------------------------------------------------- supprimer, restaurer
    def supprimer(self, passage_id: str) -> dict[str, Any]:
        """Retire un Passage qui n'en est pas un ; il est gardé pour qu'un
        recalcul ne le recrée pas, et peut être restauré. Un Passage partagé
        part avec tous ses livres."""
        passage = self._non_fige(self._reference(self._passage(passage_id)))
        for livre in [*self._suiveurs(passage), passage]:
            self._marquer(livre, supprime=True)
        return self._devalider_et_relire(passage["episode_oid"])

    def restaurer(self, passage_id: str) -> dict[str, Any]:
        """Rend un Passage supprimé ; un Passage qui le chevauche s'arrête à
        son début et passe en `corrige`."""
        passage = self._passage(passage_id)
        if passage.get("partage_avec"):
            # un livre supprimé avec un Passage partagé : c'est le Passage
            # qu'on restaure, avec tous ses livres
            reference = self.service._reference_de(
                passage,
                [
                    p
                    for p in self._collection("passages").find(
                        {"episode_oid": passage["episode_oid"]}
                    )
                    if not p.get("partage_avec")
                ],
                self.service._noms_des_livres(passage["episode_oid"]),
            )
            if reference is None:  # sa référence a disparu : Passage ordinaire
                self._collection("passages").update_one(
                    {"_id": passage["_id"]}, {"$unset": {"partage_avec": ""}}
                )
                passage.pop("partage_avec")
            elif reference.get("supprime"):
                return self.restaurer(str(reference["_id"]))
            else:
                self._marquer(passage, supprime=False)
                return self._devalider_et_relire(passage["episode_oid"])
        visibles = sorted(
            [*self._visibles(passage["episode_oid"]), {**passage, "supprime": False}],
            key=lambda p: p["debut_ms"],
        )
        # un Passage figé garde ses bornes : c'est son voisin qui s'arrête
        corrections = []
        for avant, apres in zip(visibles, visibles[1:], strict=False):
            if avant["fin_ms"] <= apres["debut_ms"]:
                continue
            if not avant.get("fige"):
                corrections.append((avant, {"fin_ms": apres["debut_ms"]}))
            elif apres.get("fige") or avant["fin_ms"] >= apres["fin_ms"]:
                raise CorrectionRefuseeError(
                    f"« {passage['titre']} » chevauche un Passage figé"
                )
            else:
                corrections.append((apres, {"debut_ms": avant["fin_ms"]}))
        self._marquer(passage, supprime=False)
        for suiveur in self._suiveurs(passage, supprimes=True):
            self._marquer(suiveur, supprime=False)
        for cible, bornes in corrections:
            self._corriger(cible, **bornes)
        return self._devalider_et_relire(passage["episode_oid"])

    # ------------------------------------------------------ livre sur un trou
    def deposer(
        self,
        episode_oid: str,
        titre: str,
        debut_ms: int,
        fin_ms: int,
        critique: str | None = None,
    ) -> dict[str, Any]:
        """Place un livre sans Passage sur un trou, entre deux Passages : il va
        jusqu'à la fin du trou et commence à son début ou au début d'une
        phrase du trou. Il devient un Passage corrigé, placé à la main.
        `critique` désigne la citation quand un livre est cité par plusieurs
        critiques."""
        self._verifier_episode(episode_oid)
        etat = self.service.passages_de(episode_oid, avec_segments=False)
        cible = normalize_for_matching(titre)

        # le livre se désigne par son titre en base ou par celui du résumé
        def designe(livre: dict[str, Any]) -> bool:
            return cible in {
                normalize_for_matching(livre["titre"]),
                normalize_for_matching(livre["titre_resume"]),
            } and (
                not critique
                or normalize_for_matching(critique)
                == normalize_for_matching(livre["critique"])
            )

        if any(designe(s) for s in etat["supprimes"]):
            raise CorrectionRefuseeError(f"Le Passage de « {titre} » est à restaurer")
        livre = next((s for s in etat["sans_passage"] if designe(s)), None)
        if livre is None:
            raise CorrectionRefuseeError(f"« {titre} » n'est pas un livre à placer")
        # le trou est celui que la page montre : un Passage dont le livre n'est
        # plus dans le résumé n'y est pas rendu, il ne bouche donc rien
        lignes = self.service._livres_du_resume(episode_oid)
        noms = self.service._noms_des_livres(episode_oid, lignes)
        citations = self.service._citations(episode_oid, noms, lignes)
        rendus = [
            p
            for p in self._visibles(episode_oid)
            if self.service._cle_citation(p, noms) in citations
        ]
        trou = next(
            (t for t in self._trous(episode_oid, rendus) if t[0] <= debut_ms < t[1]),
            None,
        )
        debuts, _ = self._phrases(episode_oid)
        if trou is None or fin_ms != trou[1]:
            raise CorrectionRefuseeError(
                "Un livre se dépose sur un trou, jusqu'à sa fin"
            )
        if debut_ms != trou[0] and debut_ms not in debuts:
            raise CorrectionRefuseeError(
                "Un livre commence au début d'une phrase du trou"
            )
        # une citation autre que la première d'un livre se reconnaît à son critique
        citation_seconde = any(
            citation[1]
            and lv.titre == livre["titre_resume"]
            and lv.critique == livre["critique"]
            for citation, lv in citations.items()
        )
        # le Passage qu'on avait remis à placer est remplacé par celui-ci
        anciens: list[dict[str, Any]] = [{"titre": livre["titre_resume"]}]
        if livre.get("livre_id"):
            anciens.append({"livre_oid": livre["livre_id"]})
        self._collection("passages").delete_many(
            {
                "episode_oid": episode_oid,
                "a_placer": True,
                "$or": anciens,
                "critique": livre["critique"]
                if citation_seconde
                else {"$exists": False},
            }
        )
        nouveau_passage = {
            "episode_oid": episode_oid,
            "titre": livre["titre_resume"],
            "livre_oid": livre.get("livre_id"),
            "debut_ms": debut_ms,
            "fin_ms": fin_ms,
            "origine": ORIGINE_CORRIGE,
            "supprime": False,
            "place_main": True,
            "updated_at": datetime.now(UTC),
        }
        if citation_seconde:
            nouveau_passage["critique"] = livre["critique"]
        self._collection("passages").insert_one(nouveau_passage)
        # un signalement resté ouvert (Passage disparu sans correction) est
        # traité par ce placement à la main
        self._clore_signalements(nouveau_passage)
        return self._devalider_et_relire(episode_oid)

    def _place_main(self, passage_id: str) -> dict[str, Any]:
        passage = self._passage(passage_id)
        if not passage.get("place_main"):
            raise CorrectionRefuseeError("Seul un livre placé à la main se reprend")
        return passage

    def _milieu(self, episode_oid: str, debut_ms: int, fin_ms: int) -> int:
        """Milieu d'une zone, calé sur le début de la phrase la plus proche."""
        milieu = (debut_ms + fin_ms) / 2
        debuts = [d for d in self._phrases(episode_oid)[0] if debut_ms < d < fin_ms]
        return min(debuts, key=lambda d: abs(d - milieu)) if debuts else round(milieu)

    def occuper(self, passage_id: str, mode: str) -> dict[str, Any]:
        """Un livre placé prend tout l'espace libre autour de lui (`tout`), ou
        sa première (`tete`) ou sa dernière (`fin`) partie, coupée à une phrase."""
        passage = self._non_fige(self._reference(self._place_main(passage_id)))
        autres = [
            p
            for p in self._visibles(passage["episode_oid"])
            if p["_id"] != passage["_id"]
        ]
        precedent = next(
            (p for p in reversed(autres) if p["debut_ms"] < passage["debut_ms"]), None
        )
        suivant = next(
            (p for p in autres if p["debut_ms"] >= passage["debut_ms"]), None
        )
        # sans voisin, l'espace libre va jusqu'au début ou à la fin de l'émission
        segments = self.service.segments_de(passage["episode_oid"])
        fin_emission = segments[-1]["fin_ms"] if segments else passage["fin_ms"]
        debut = min(precedent["fin_ms"] if precedent else 0, passage["debut_ms"])
        fin = max(suivant["debut_ms"] if suivant else fin_emission, passage["fin_ms"])
        if mode == "tete":
            fin = self._milieu(passage["episode_oid"], debut, fin)
        elif mode == "fin":
            debut = self._milieu(passage["episode_oid"], debut, fin)
        self._corriger(passage, debut_ms=debut, fin_ms=fin)
        return self._devalider_et_relire(passage["episode_oid"])

    def _retirer_a_placer(self, passage: dict[str, Any]) -> None:
        """Le livre redevient à placer. Un livre placé à la main est retiré ; un
        Passage repéré est gardé comme supprimé, marqué `a_placer` : un
        recalcul ne le refait pas et l'export mobile l'ignore, jusqu'à ce que
        le livre soit redéposé. Il ne partage plus aucun Passage."""
        if passage.get("place_main"):
            self._collection("passages").delete_one({"_id": passage["_id"]})
            self._clore_signalements(passage)
            return
        self._marquer(passage, supprime=True, a_placer=True, fige=False)
        if passage.get("partage_avec"):
            self._collection("passages").update_one(
                {"_id": passage["_id"]}, {"$unset": {"partage_avec": ""}}
            )

    def remettre(self, passage_id: str) -> dict[str, Any]:
        """Retire un Passage pour le déposer ailleurs : un trou s'ouvre et son
        livre redevient à placer. Sert aussi à corriger l'ordre de l'émission,
        qu'une borne ne peut pas changer. Un Passage partagé remet à placer
        tous ses livres."""
        passage = self._non_fige(self._reference(self._passage(passage_id)))
        if passage.get("supprime"):
            raise CorrectionRefuseeError("Un Passage supprimé se restaure d'abord")
        for livre in [*self._suiveurs(passage), passage]:
            self._retirer_a_placer(livre)
        return self._devalider_et_relire(passage["episode_oid"])

    # ------------------------------------------------------- lier, délier
    def lier(self, passage_id: str) -> dict[str, Any]:
        """Le livre de ce Passage est présenté d'un seul tenant avec le suivant :
        les deux livres partagent un Passage, qui va du début de celui-ci à la
        fin du suivant. Les livres qui partageaient déjà ce Passage suivent."""
        passage = self._non_fige(self._passage(passage_id))
        if passage.get("supprime"):
            raise CorrectionRefuseeError("Un Passage supprimé se restaure d'abord")
        if passage.get("partage_avec"):
            raise CorrectionRefuseeError(
                f"« {passage['titre']} » partage déjà un Passage : le délier d'abord"
            )
        visibles = self._visibles(passage["episode_oid"])
        index = next(i for i, p in enumerate(visibles) if p["_id"] == passage["_id"])
        if index + 1 >= len(visibles):
            raise CorrectionRefuseeError(
                f"« {passage['titre']} » est le dernier Passage : aucun suivant"
            )
        reference = self._non_fige(visibles[index + 1])
        if reference["debut_ms"] - passage["fin_ms"] >= TOLERANCE_CONTACT_MS:
            raise CorrectionRefuseeError(
                f"Un trou sépare « {passage['titre']} » de « {reference['titre']} » : "
                "le combler d'abord"
            )
        # ordre de l'émission : livres déjà liés à celui-ci, celui-ci, puis ceux
        # déjà liés à la référence
        ordre = [*self._suiveurs(passage), passage, *self._suiveurs(reference)]
        self._corriger(reference, debut_ms=passage["debut_ms"])
        for rang, lie in enumerate(ordre):
            self._marquer(
                lie,
                partage_avec=reference["titre"],
                partage_critique=reference.get("critique") or "",
                partage_rang=rang,
                origine=ORIGINE_CORRIGE,
            )
        return self._devalider_et_relire(passage["episode_oid"])

    def delier(self, passage_id: str) -> dict[str, Any]:
        """Coupe le Passage partagé entre ce livre et le suivant du groupe : à
        la phrase la plus proche du milieu, les deux parties se répartissent
        le temps. Les livres au-dessus de la coupe (celui-ci compris) gardent
        le début, ceux en dessous la fin ; le dernier de chaque côté porte son
        Passage."""
        passage = self._passage(passage_id)
        referent = (
            self._reference(passage)
            if passage.get("partage_avec") and not passage.get("supprime")
            else passage
        )
        if referent["_id"] == passage["_id"]:
            raise CorrectionRefuseeError(
                f"« {passage['titre']} » ne partage le Passage d'aucun livre"
            )
        reference = self._non_fige(referent)
        episode_oid = passage["episode_oid"]
        suiveurs = self._suiveurs(reference)
        rang = next(i for i, s in enumerate(suiveurs) if s["_id"] == passage["_id"])
        au_dessus = suiveurs[: rang + 1]
        debut, fin = reference["debut_ms"], reference["fin_ms"]
        coupe = self._milieu(episode_oid, debut, fin)
        if coupe not in self._phrases(episode_oid)[0] or not debut < coupe < fin:
            raise CorrectionRefuseeError(
                "Passage trop court pour être coupé à une phrase : "
                "le raccourcir d'abord"
            )
        # la référence garde la fin ; tous les livres sont encore liés : leurs
        # signalements sont clos
        self._corriger(reference, debut_ms=coupe)
        nouvelle_reference = au_dessus[-1]
        self._collection("passages").update_one(
            {"_id": nouvelle_reference["_id"]},
            {"$unset": {"partage_avec": "", "partage_rang": ""}},
        )
        self._corriger(nouvelle_reference, debut_ms=debut, fin_ms=coupe)
        for livre in au_dessus[:-1]:
            self._marquer(
                livre,
                partage_avec=nouvelle_reference["titre"],
                partage_critique=nouvelle_reference.get("critique") or "",
                origine=ORIGINE_CORRIGE,
            )
        return self._devalider_et_relire(episode_oid)

    # ----------------------------------------------------------------- figer
    def figer(self, passage_id: str) -> dict[str, Any]:
        """Confirme les deux bornes d'un Passage : elles ne bougent plus, ni à la
        main ni quand un voisin est corrigé. Le Passage passe en `corrige` (un
        recalcul ne le refait plus) ; la validation de l'émission est gardée,
        aucune borne ne changeant."""
        return self._fixer(passage_id, fige=True)

    def defiger(self, passage_id: str) -> dict[str, Any]:
        """Rend un Passage figé de nouveau corrigeable."""
        return self._fixer(passage_id, fige=False)

    def _fixer(self, passage_id: str, fige: bool) -> dict[str, Any]:
        passage = self._reference(self._passage(passage_id))
        if passage.get("supprime"):
            raise CorrectionRefuseeError("Un Passage supprimé se restaure d'abord")
        champs: dict[str, Any] = {"fige": fige}
        if fige:
            self._exiger_livres_traites(passage)
            # figer confirme les bornes : le Passage est corrigé, ses
            # signalements sont traités ; défiger ne corrige rien
            champs["origine"] = ORIGINE_CORRIGE
            self._marquer(passage, **champs)
        else:
            self._collection("passages").update_one(
                {"_id": passage["_id"]},
                {"$set": {**champs, "updated_at": datetime.now(UTC)}},
            )
        self.service.synchroniser_partages(passage["episode_oid"])
        self.service.poser_livres(passage["episode_oid"])
        return self.service.passages_de(passage["episode_oid"], avec_segments=False)

    def _exiger_livres_traites(self, passage: dict[str, Any]) -> None:
        """Un Passage ne se fige que sur des livres traités avec Babelio, donc
        reliés à `livres` ; un Passage partagé les exige pour tous ses livres."""
        etat = self.service.passages_de(passage["episode_oid"], avec_segments=False)
        identifiant = str(passage["_id"])
        groupe = [
            p
            for p in etat["passages"]
            if p["id"] == identifiant or p.get("partage_avec") == identifiant
        ]
        sans_livre = [p["titre"] for p in groupe if not p["livre_id"]]
        if sans_livre:
            noms = " ; ".join(f"« {t} »" for t in sans_livre)
            raise CorrectionRefuseeError(
                f"{noms} : livre non traité avec Babelio, le Passage ne peut pas "
                "être figé"
            )

    def _exiger_passages_figes(self, episode_oid: str) -> None:
        """Une émission ne se valide que si tous ses Passages sont figés et reliés
        à un livre traité. Chaque livre compte pour un Passage ; un livre qui
        partage les bornes d'un autre est figé quand sa référence l'est."""
        passages = self.service.passages_de(episode_oid, avec_segments=False)[
            "passages"
        ]
        figes_par_id = {p["id"]: p["fige"] for p in passages}
        sans_livre = [p["titre"] for p in passages if not p["livre_id"]]
        if sans_livre:
            noms = " ; ".join(f"« {t} »" for t in sans_livre)
            raise CorrectionRefuseeError(
                f"{noms} : livre non traité avec Babelio, l'émission ne peut pas "
                "être validée"
            )
        nb_figes = sum(
            1 for p in passages if figes_par_id.get(p.get("partage_avec") or p["id"])
        )
        if nb_figes < len(passages):
            raise CorrectionRefuseeError(
                f"{nb_figes} Passage{'s' if nb_figes > 1 else ''} "
                f"figé{'s' if nb_figes > 1 else ''} sur {len(passages)} : "
                "figer les autres avant de valider l'émission"
            )

    # ------------------------------------------------------------ validation
    def valider(self, episode_oid: str) -> dict[str, Any]:
        """Les Passages de l'émission sont vérifiés (pastille 🟢) : ses
        signalements ouverts sont clos."""
        self._verifier_episode(episode_oid)
        self._exiger_passages_figes(episode_oid)
        self._collection("episodes").update_one(
            {"_id": ObjectId(episode_oid)},
            {"$set": {"passages_valides_le": datetime.now(UTC)}},
        )
        self._clore_signalements_de_l_emission(episode_oid)
        self.service.poser_livres(episode_oid)
        return self.service.passages_de(episode_oid, avec_segments=False)

    def rejouer(self, episode_oid: str) -> dict[str, Any]:
        """Rejoue l'auto-repérage sur les Segments actuels, en lui rendant les
        Passages supprimés ou remis à placer."""
        self._verifier_episode(episode_oid)
        if not self.service._a_des_segments(episode_oid):
            raise CorrectionRefuseeError(
                "Pas de Segments horodatés : l'auto-repérage est impossible"
            )
        self._collection("passages").delete_many(
            {"episode_oid": episode_oid, "supprime": True}
        )
        self.service.recalculer(episode_oid)
        return self._devalider_et_relire(episode_oid)

    def retirer_validation(self, episode_oid: str) -> dict[str, Any]:
        """Les Passages de l'émission redeviennent à vérifier (pastille 🟠)."""
        self._verifier_episode(episode_oid)
        return self._devalider_et_relire(episode_oid)


passages_service = PassagesService()
correction_passages = CorrectionPassages(passages_service)

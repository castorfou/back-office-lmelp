"""Service de matching entre les livres MongoDB et la bibliothèque Calibre.

Ce service implémente un algorithme de matching à 3 niveaux :
1. Exact : titre normalisé identique (accents, ligatures, tirets, apostrophes)
2. Containment : un titre contient l'autre (gère sous-titres, tomes, prix)
3. Validation auteur : pour les cas ambigus, comparaison tolérante des noms

Fonctionnalités :
- Matching complet MongoDB ↔ Calibre
- Enrichissement du palmarès avec données Calibre
- Détection des écarts Calibre (auteur, titre, tags lmelp manquants)

Issue #199
"""

import copy
import logging
import re
import time
from collections.abc import Callable
from typing import Any

from ..utils.pannes import DonneesIndisponiblesError
from ..utils.text_utils import normalize_for_matching


logger = logging.getLogger(__name__)

# Longueur minimale de titre normalisé pour le matching par containment
MIN_CONTAINMENT_LENGTH = 4

# Tags Calibre à préserver dans la copie s'ils sont déjà présents
NOTABLE_TAGS = ("babelio", "lu", "onkindle")

# Règles d'incohérence Calibre : nom -> (condition(lu, tags), libellé).
# `lu` est la colonne personnalisée Read ; `tags` les tags du livre.
REGLES_INCOHERENCE: dict[str, tuple[Callable[[bool, set[str]], bool], str]] = {
    "lu_sans_tag_lu": (lambda lu, tags: lu and "lu" not in tags, "lu sans tag lu"),
    "lu_sans_babelio": (
        lambda lu, tags: "lu" in tags and "babelio" not in tags,
        "lu sans tag babelio",
    ),
    "lu_avec_onkindle": (
        lambda lu, tags: "lu" in tags and "onkindle" in tags,
        "lu avec encore le tag onkindle",
    ),
}


class CalibreMatchingService:
    """Service de matching entre les livres MongoDB et Calibre."""

    def __init__(
        self,
        calibre_service: Any,
        mongodb_service: Any,
        virtual_library_tag: str | None = None,
    ):
        self._calibre_service = calibre_service
        self._mongodb_service = mongodb_service
        self._virtual_library_tag = virtual_library_tag
        self._cache: dict[str, Any] | None = None
        self._cache_timestamp: float = 0
        # TTL : filet pour les changements côté MongoDB. Côté Calibre, le cache est
        # rechargé dès que metadata.db change (Issue #327).
        self._cache_ttl: float = 300  # 5 minutes
        self._cache_calibre_mtime: float | None = None

    def invalidate_cache(self) -> None:
        """Invalide le cache des données de matching."""
        self._cache = None
        self._cache_timestamp = 0

    def _normalize_author_parts(self, name: str) -> set[str]:
        """Extrait et normalise les parties d'un nom d'auteur.

        Gère les formats :
        - Naturel : "Mohamed Mbougar Sarr"
        - Calibre pipe : "Appanah| Nathacha"
        - Calibre virgule : "Sarr, Mohamed Mbougar"
        - Avec ligatures : "Kœnig| Gaspard"
        - Avec tirets : "Mbougar-Sarr"

        Returns:
            Ensemble de tokens normalisés (minuscules, sans accents).
        """
        # Normaliser accents et ligatures
        normalized = normalize_for_matching(name)

        # Séparer sur pipe, virgule, espace et tiret
        parts = re.split(r"[|,\s\-]+", normalized)

        # Filtrer les parties vides et les initiales seules (1-2 chars avec points)
        return {p.rstrip(".") for p in parts if p and len(p.rstrip(".")) > 1}

    def _authors_match(self, mongo_author: str, calibre_authors: list[str]) -> bool:
        """Compare un auteur MongoDB avec les auteurs Calibre de manière tolérante.

        Le matching est basé sur l'intersection des tokens de noms :
        au moins 1 token significatif en commun (nom de famille typiquement).

        Returns:
            True si au moins un auteur Calibre matche l'auteur MongoDB.
        """
        mongo_parts = self._normalize_author_parts(mongo_author)

        for calibre_author in calibre_authors:
            calibre_parts = self._normalize_author_parts(calibre_author)
            # Intersection des parties normalisées
            common = mongo_parts & calibre_parts
            # Au moins un token significatif en commun (nom de famille)
            if common:
                return True

        return False

    def _author_strings_differ(
        self, mongo_author: str, calibre_authors: list[str]
    ) -> bool:
        """Vérifie si les noms d'auteurs diffèrent au niveau chaîne.

        Compare le nom MongoDB normalisé avec chaque nom Calibre normalisé.
        Retourne True si aucun nom Calibre ne correspond exactement
        (après normalisation accents/ligatures/casse).
        """
        norm_mongo = normalize_for_matching(mongo_author)
        for cal_author in calibre_authors:
            norm_cal = normalize_for_matching(cal_author)
            if norm_mongo == norm_cal:
                return False
        return True

    def _get_data(
        self,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, str]]:
        """Récupère les données des deux sources avec cache.

        Returns:
            Tuple (calibre_books, mongo_livres, authors_by_id)
        """
        now = time.time()
        calibre_mtime = self._calibre_service.get_metadata_mtime()
        if (
            self._cache
            and (now - self._cache_timestamp) < self._cache_ttl
            and calibre_mtime == self._cache_calibre_mtime
        ):
            return (
                self._cache["calibre_books"],
                self._cache["mongo_livres"],
                self._cache["authors_by_id"],
            )

        calibre_books = self._calibre_service.get_all_books_with_tags()

        mongo_livres = self._mongodb_service.get_all_books()
        mongo_authors = self._mongodb_service.get_all_authors()

        # Index auteurs par id
        authors_by_id = {a["_id"]: a["nom"] for a in mongo_authors}

        self._cache = {
            "calibre_books": calibre_books,
            "mongo_livres": mongo_livres,
            "authors_by_id": authors_by_id,
        }
        self._cache_timestamp = now
        self._cache_calibre_mtime = calibre_mtime

        return calibre_books, mongo_livres, authors_by_id

    def match_all(self) -> list[dict[str, Any]]:
        """Exécute le matching complet entre MongoDB et Calibre.

        Algorithme à 3 niveaux :
        1. Exact : titre normalisé identique
        2. Containment : un titre contient l'autre (min 4 chars)
        3. Validation auteur : pour les ambiguïtés

        Returns:
            Liste de résultats de matching.
        """
        if not self._calibre_service._available:
            return []

        try:
            calibre_books, mongo_livres, authors_by_id = self._get_data()
        except Exception as e:
            logger.error(f"Erreur lors de la récupération des données: {e}")
            return []

        # Résultat déjà calculé sur ces mêmes données : le refus d'une association
        # (qui change le résultat) invalide tout le cache.
        if self._cache and "matches" in self._cache:
            return copy.deepcopy(self._cache["matches"])

        matches = self._associer(
            calibre_books, mongo_livres, authors_by_id, self._refused_pairs()
        )

        if self._cache:
            self._cache["matches"] = copy.deepcopy(matches)
        return matches

    def associations(self) -> list[dict[str, Any]]:
        """Associations lues à neuf, chacune avec l'`url_babelio` du livre.

        Contrairement à `match_all()`, ni cache ni liste vide en cas de panne.

        Raises:
            DonneesIndisponiblesError: si Calibre ou MongoDB n'a pas pu être lu
        """
        if not self._calibre_service.is_available():
            raise DonneesIndisponiblesError("Calibre n'est pas disponible")
        try:
            calibre_books = self._calibre_service.get_all_books_with_tags()
            mongo_livres = self._mongodb_service.lire_livres()
            authors_by_id = {
                a["_id"]: a["nom"] for a in self._mongodb_service.lire_auteurs()
            }
            refused = self._lire_refus()
        except Exception as e:
            raise DonneesIndisponiblesError(f"Lecture impossible: {e}") from e

        urls = {livre["_id"]: livre.get("url_babelio") for livre in mongo_livres}
        return [
            {**match, "url_babelio": urls[match["mongo_livre_id"]]}
            for match in self._associer(
                calibre_books, mongo_livres, authors_by_id, refused
            )
        ]

    def _associer(
        self,
        calibre_books: list[dict[str, Any]],
        mongo_livres: list[dict[str, Any]],
        authors_by_id: dict[str, str],
        refused: set[tuple[int, str]],
    ) -> list[dict[str, Any]]:
        """Algorithme à 3 niveaux décrit dans `match_all()`, sur des données lues."""
        # Index Calibre par titre normalisé
        # (normalisé une seule fois : la boucle par inclusion compare chaque livre de
        # la base à chaque livre Calibre, soit des centaines de milliers de paires)
        calibre_by_norm_title: dict[str, list[dict[str, Any]]] = {}
        norm_title_by_calibre_id: dict[int, str] = {}
        for book in calibre_books:
            norm = normalize_for_matching(book["title"])
            norm_title_by_calibre_id[book["id"]] = norm
            calibre_by_norm_title.setdefault(norm, []).append(book)

        matches: list[dict[str, Any]] = []
        matched_calibre_ids: set[int] = set()
        matched_mongo_ids: set[str] = set()

        # Tier 1: Exact title match
        for livre in mongo_livres:
            norm_mongo = normalize_for_matching(livre.get("titre", ""))
            if not norm_mongo:
                continue

            # Premier livre Calibre de même titre, ni déjà pris ni refusé
            calibre_book = next(
                (
                    b
                    for b in calibre_by_norm_title.get(norm_mongo, [])
                    if b["id"] not in matched_calibre_ids
                    and (b["id"], livre["_id"]) not in refused
                ),
                None,
            )
            if calibre_book:
                mongo_author = authors_by_id.get(livre.get("auteur_id", ""), "")
                matches.append(
                    self._build_match_result(livre, mongo_author, calibre_book, "exact")
                )
                matched_calibre_ids.add(calibre_book["id"])
                matched_mongo_ids.add(livre["_id"])

        # Tier 2+3: Containment match (with optional author validation)
        for livre in mongo_livres:
            if livre["_id"] in matched_mongo_ids:
                continue

            norm_mongo = normalize_for_matching(livre.get("titre", ""))
            if not norm_mongo:
                continue

            mongo_author = authors_by_id.get(livre.get("auteur_id", ""), "")
            candidates: list[dict[str, Any]] = []

            for calibre_book in calibre_books:
                if calibre_book["id"] in matched_calibre_ids:
                    continue
                if (calibre_book["id"], livre["_id"]) in refused:
                    continue

                norm_calibre = norm_title_by_calibre_id[calibre_book["id"]]
                if not norm_calibre:
                    continue

                # Check containment (both directions)
                # Equal-length strings: containment is only possible if equal,
                # but equal titles are already matched in Tier 1
                if len(norm_mongo) == len(norm_calibre):
                    continue

                shorter = min(norm_mongo, norm_calibre, key=len)
                longer = max(norm_mongo, norm_calibre, key=len)

                if len(shorter) < MIN_CONTAINMENT_LENGTH:
                    continue

                if shorter in longer:
                    candidates.append(calibre_book)

            if len(candidates) == 1:
                # Single containment match: validate by author
                match_book = candidates[0]
                if self._authors_match(mongo_author, match_book.get("authors", [])):
                    matches.append(
                        self._build_match_result(
                            livre, mongo_author, match_book, "containment"
                        )
                    )
                    matched_calibre_ids.add(match_book["id"])
                    matched_mongo_ids.add(livre["_id"])
            elif len(candidates) > 1:
                # Multiple candidates: validate by author
                for candidate in candidates:
                    if self._authors_match(mongo_author, candidate.get("authors", [])):
                        matches.append(
                            self._build_match_result(
                                livre,
                                mongo_author,
                                candidate,
                                "author_validated",
                            )
                        )
                        matched_calibre_ids.add(candidate["id"])
                        matched_mongo_ids.add(livre["_id"])
                        break

        return matches

    def _build_match_result(
        self,
        livre: dict[str, Any],
        mongo_author: str,
        calibre_book: dict[str, Any],
        match_type: str,
    ) -> dict[str, Any]:
        """Construit un résultat de matching."""
        mongo_titre = livre.get("titre", "")
        calibre_title = calibre_book.get("title", "")
        calibre_authors = calibre_book.get("authors", [])

        return {
            "mongo_livre_id": livre["_id"],
            "mongo_titre": mongo_titre,
            "mongo_auteur": mongo_author,
            "calibre_id": calibre_book["id"],
            "calibre_title": calibre_title,
            "calibre_authors": calibre_authors,
            "calibre_tags": calibre_book.get("tags", []),
            "calibre_read": calibre_book.get("read"),
            "calibre_rating": calibre_book.get("rating"),
            "match_type": match_type,
            "title_differs": (
                normalize_for_matching(mongo_titre)
                != normalize_for_matching(calibre_title)
            ),
            "author_differs": self._author_strings_differ(
                mongo_author, calibre_authors
            ),
        }

    def get_calibre_index(self) -> dict[str, dict[str, Any]]:
        """Construit un index Calibre pour l'enrichissement du palmarès.

        Index basé sur le titre normalisé → données du livre Calibre.
        Utilisé pour un lookup O(1) lors de l'enrichissement.

        Returns:
            Dict {titre_normalisé: calibre_book_data}
        """
        if not self._calibre_service._available:
            return {}

        try:
            calibre_books = self._calibre_service.get_all_books_with_tags()
            return {normalize_for_matching(b["title"]): b for b in calibre_books}
        except Exception:
            return {}

    def enrich_palmares_item(
        self, item: dict[str, Any], calibre_index: dict[str, dict[str, Any]]
    ) -> None:
        """Enrichit un item du palmarès avec les données Calibre.

        Ajoute calibre_in_library, calibre_read, calibre_rating, calibre_current_tags.
        """
        norm_title = normalize_for_matching(item.get("titre", ""))
        calibre_book = calibre_index.get(norm_title)

        if calibre_book:
            item["calibre_in_library"] = True
            item["calibre_read"] = calibre_book.get("read")
            item["calibre_rating"] = (
                calibre_book.get("rating") if calibre_book.get("read") else None
            )
            item["calibre_current_tags"] = calibre_book.get("tags")
        else:
            item["calibre_in_library"] = False
            item["calibre_read"] = None
            item["calibre_rating"] = None
            item["calibre_current_tags"] = None

    @staticmethod
    def _cle_ecart(type_: str, calibre_id: int, livre_id: str, contenu: str) -> str:
        """Clé stable d'un écart : type, livre Calibre, livre de la base, contenu."""
        return f"{type_}|{calibre_id}|{livre_id}|{contenu}"

    def _ecarts_association(
        self, match: dict[str, Any], expected_lmelp: list[str]
    ) -> list[dict[str, Any]]:
        """Écarts typés d'une association Calibre / livre de la base.

        Chaque écart porte son type (`auteur`, `titre`, `tag_manquant`, `tag_en_trop`), une clé
        stable construite sur son contenu, et de quoi l'afficher. Un nouveau type
        d'écart s'ajoute ici.
        """
        calibre_id = match["calibre_id"]
        livre_id = match["mongo_livre_id"]
        commun = {
            "calibre_id": calibre_id,
            "mongo_livre_id": livre_id,
            "calibre_title": match["calibre_title"],
            "author": match["mongo_auteur"],
            "match_type": match["match_type"],
        }
        ecarts: list[dict[str, Any]] = []

        if match["author_differs"]:
            contenu = (
                f"{' ; '.join(match['calibre_authors'])} >> {match['mongo_auteur']}"
            )
            ecarts.append(
                {
                    **commun,
                    "type": "auteur",
                    "cle": self._cle_ecart("auteur", calibre_id, livre_id, contenu),
                    "calibre_authors": match["calibre_authors"],
                    "mongodb_author": match["mongo_auteur"],
                }
            )

        if match["title_differs"]:
            contenu = f"{match['calibre_title']} >> {match['mongo_titre']}"
            ecarts.append(
                {
                    **commun,
                    "type": "titre",
                    "cle": self._cle_ecart("titre", calibre_id, livre_id, contenu),
                    "mongodb_title": match["mongo_titre"],
                }
            )

        calibre_tags = match.get("calibre_tags", [])
        existing_lmelp = {t for t in calibre_tags if t.startswith("lmelp_")}
        for tag in expected_lmelp:
            if tag not in existing_lmelp:
                ecarts.append(
                    {
                        **commun,
                        "type": "tag_manquant",
                        "cle": self._cle_ecart(
                            "tag_manquant", calibre_id, livre_id, tag
                        ),
                        "tag": tag,
                    }
                )
        ecarts += self._ecarts_tags_en_trop(commun, expected_lmelp, calibre_tags)
        return ecarts

    def _ecarts_tags_en_trop(
        self,
        commun: dict[str, Any],
        expected_lmelp: list[str],
        calibre_tags: list[str],
    ) -> list[dict[str, Any]]:
        """Écarts `tag_en_trop` : tags `lmelp_` de Calibre non attendus.

        Seuls les tags commençant par `lmelp_` sont jugés (date non citée,
        critique sans coup de cœur, tag mal formé) : les autres tags
        appartiennent au lecteur.
        """
        attendus = set(expected_lmelp)
        return [
            {
                **commun,
                "type": "tag_en_trop",
                "cle": self._cle_ecart(
                    "tag_en_trop",
                    commun["calibre_id"],
                    commun["mongo_livre_id"],
                    tag,
                ),
                "tag": tag,
            }
            for tag in calibre_tags
            if tag.startswith("lmelp_") and tag not in attendus
        ]

    # --- Incohérences Calibre (Issue #516) --------------------------------

    def _incoherences_calibre(self) -> list[dict[str, Any]]:
        """Contradictions internes à la bibliothèque virtuelle.

        Porte sur tous les livres servis, associés ou non à un livre de la base.
        Une incohérence porte sur un livre et une règle ; sa clé est
        (identifiant Calibre, règle). Une nouvelle règle s'ajoute dans
        `REGLES_INCOHERENCE`.
        """
        calibre_books = self._get_data()[0]
        incoherences: list[dict[str, Any]] = []
        for book in calibre_books:
            tags = set(book.get("tags") or [])
            for regle, (condition, libelle) in REGLES_INCOHERENCE.items():
                if condition(bool(book.get("read")), tags):
                    incoherences.append(
                        {
                            "type": "incoherence",
                            "regle": regle,
                            "regle_libelle": libelle,
                            "cle": self._cle_ecart(
                                "incoherence", book["id"], "", regle
                            ),
                            "calibre_id": book["id"],
                            "mongo_livre_id": None,
                            "calibre_title": book["title"],
                            "calibre_authors": book.get("authors") or [],
                            "current_tags": sorted(tags),
                        }
                    )
        return incoherences

    def _associations_with_ecarts(
        self,
    ) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], list[str], list]]]:
        """Associations et leurs écarts : (matches, [(match, attendus, écarts)])."""
        matches = self.match_all()
        expected_tags_map = self._mongodb_service.get_expected_calibre_tags(
            [m["mongo_livre_id"] for m in matches]
        )
        rows = []
        for match in matches:
            expected = expected_tags_map.get(match["mongo_livre_id"], [])
            rows.append((match, expected, self._ecarts_association(match, expected)))
        return matches, rows

    def list_ecarts(self) -> list[dict[str, Any]]:
        """Tous les écarts typés, à plat.

        Synchrone et sans état de requête : réutilisable depuis un thread
        (statistiques du tableau de bord).
        """
        _, rows = self._associations_with_ecarts()
        ignores = self._mongodb_service.get_calibre_ecarts_ignores()
        ecarts = [e for _, _, ecarts in rows for e in ecarts]
        ecarts += self._incoherences_calibre()
        return self._separer_ignores(ecarts, ignores)[0]

    def get_ecarts(self) -> dict[str, Any]:
        """Écarts à reporter dans Calibre, groupés pour l'affichage.

        Returns:
            - auteurs: écarts de type `auteur`
            - titres: écarts de type `titre`
            - tags: une entrée par livre ayant des écarts de tags
              (`ecarts` typés, `tags_manquants`, `all_tags_to_copy`)
            - statistics: compteurs
        """
        matches, rows = self._associations_with_ecarts()
        ignores = self._mongodb_service.get_calibre_ecarts_ignores()

        auteurs: list[dict[str, Any]] = []
        titres: list[dict[str, Any]] = []
        tags: list[dict[str, Any]] = []
        ecarts_ignores: list[dict[str, Any]] = []
        for match, expected, ecarts in rows:
            ecarts, ignores_ici = self._separer_ignores(ecarts, ignores)
            ecarts_ignores += ignores_ici
            auteurs += [e for e in ecarts if e["type"] == "auteur"]
            titres += [e for e in ecarts if e["type"] == "titre"]
            ecarts_tags = [
                e for e in ecarts if e["type"] in ("tag_manquant", "tag_en_trop")
            ]
            if not ecarts_tags:
                continue

            calibre_tags = match.get("calibre_tags", [])
            # Copier : [tag de bibliothèque virtuelle] + [notables] + [lmelp_ attendus]
            all_tags_to_copy = list(expected)
            notable = [t for t in NOTABLE_TAGS if t in calibre_tags]
            for i, tag in enumerate(notable):
                all_tags_to_copy.insert(i, tag)
            if self._virtual_library_tag:
                all_tags_to_copy.insert(0, self._virtual_library_tag)

            tags_manquants = [
                e["tag"] for e in ecarts_tags if e["type"] == "tag_manquant"
            ]
            tags_en_trop = [e["tag"] for e in ecarts_tags if e["type"] == "tag_en_trop"]
            # Liste complète à coller dans le champ Tags de Calibre, à la place de son
            # contenu : tous les tags actuels sauf ceux en trop, plus les manquants.
            tags_a_remplacer = [t for t in calibre_tags if t not in tags_en_trop]
            tags_a_remplacer += [t for t in tags_manquants if t not in tags_a_remplacer]

            tags.append(
                {
                    "calibre_id": match["calibre_id"],
                    "calibre_title": match["calibre_title"],
                    "current_tags": calibre_tags,
                    "mongo_livre_id": match["mongo_livre_id"],
                    "author": match["mongo_auteur"],
                    "ecarts": ecarts_tags,
                    "tags_manquants": tags_manquants,
                    "tags_en_trop": tags_en_trop,
                    "all_tags_to_copy": all_tags_to_copy,
                    "tags_a_remplacer": tags_a_remplacer,
                }
            )

        incoherences, incoherences_ignorees = self._separer_ignores(
            self._incoherences_calibre(), ignores
        )
        ecarts_ignores += incoherences_ignorees

        total_tags_manquants = sum(len(t["tags_manquants"]) for t in tags)
        total_tags_en_trop = sum(len(t["tags_en_trop"]) for t in tags)
        return {
            "auteurs": auteurs,
            "titres": titres,
            "tags": tags,
            "incoherences": incoherences,
            "ignores": ecarts_ignores,
            "associations_refusees": self.list_associations_refusees(),
            "statistics": {
                "total_matches": len(matches),
                "total_auteurs": len(auteurs),
                "total_titres": len(titres),
                "total_tags_manquants": total_tags_manquants,
                "total_tags_en_trop": total_tags_en_trop,
                "total_incoherences": len(incoherences),
                "total_ecarts": len(auteurs)
                + len(titres)
                + total_tags_manquants
                + total_tags_en_trop
                + len(incoherences),
                "total_ignores": len(ecarts_ignores),
            },
        }

    @staticmethod
    def _libelle_ecart(ecart: dict[str, Any]) -> str:
        """Contenu lisible d'un écart, pour la liste des écarts ignorés."""
        type_ = ecart["type"]
        if type_ == "auteur":
            return (
                f"Auteur : {' ; '.join(ecart['calibre_authors'])}"
                f" → {ecart['mongodb_author']}"
            )
        if type_ == "titre":
            return f"Titre : {ecart['calibre_title']} → {ecart['mongodb_title']}"
        if type_ == "tag_manquant":
            return f"Tag manquant : {ecart['tag']}"
        if type_ == "tag_en_trop":
            return f"Tag en trop : {ecart['tag']}"
        if type_ == "incoherence":
            return f"Incohérence : {REGLES_INCOHERENCE[ecart['regle']][1]}"
        return f"{type_} : {ecart['cle']}"

    @staticmethod
    def _separer_ignores(
        ecarts: list[dict[str, Any]], ignores: dict[str, dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Sépare les écarts visibles des écarts ignorés (clé exacte).

        Les écarts ignorés renvoyés sont ceux qui existent encore : un ignore dont
        l'écart a disparu n'y figure pas (il reste en base, sans être purgé).
        """
        visibles = [e for e in ecarts if e["cle"] not in ignores]
        ignores_ici = [
            {
                **e,
                "libelle": CalibreMatchingService._libelle_ecart(e),
                "ignore_le": ignores[e["cle"]].get("ignore_le"),
            }
            for e in ecarts
            if e["cle"] in ignores
        ]
        return visibles, ignores_ici

    def ignorer_ecart(self, cle: str) -> bool:
        """Ignore l'écart de clé `cle` (idempotent). False si cet écart n'existe pas."""
        _, rows = self._associations_with_ecarts()
        candidats = [e for _, _, ecarts in rows for e in ecarts]
        candidats += self._incoherences_calibre()
        for ecart in candidats:
            if ecart["cle"] == cle:
                self._mongodb_service.ignorer_calibre_ecart(
                    cle=cle,
                    type_=ecart["type"],
                    calibre_id=ecart["calibre_id"],
                    mongo_livre_id=ecart["mongo_livre_id"],
                    contenu=self._libelle_ecart(ecart),
                )
                return True
        return False

    def ne_plus_ignorer_ecart(self, cle: str) -> None:
        """Annule l'ignore de la clé `cle` (idempotent)."""
        self._mongodb_service.ne_plus_ignorer_calibre_ecart(cle)

    # --- Associations refusées (Issue #513) -------------------------------

    def _lire_refus(self) -> set[tuple[int, str]]:
        """Paires (identifiant Calibre, identifiant du livre) refusées."""
        return {
            (r["calibre_id"], str(r["mongo_livre_id"]))
            for r in self._mongodb_service.get_associations_refusees()
        }

    def _refused_pairs(self) -> set[tuple[int, str]]:
        """Paires refusées, ou aucune si leur lecture échoue."""
        try:
            return self._lire_refus()
        except Exception as e:
            logger.error(
                "Lecture des associations refusées impossible: les refus ne sont "
                f"pas appliqués, le matching peut les reproposer ({e})"
            )
            return set()

    def refuser_association(self, calibre_id: int, mongo_livre_id: str) -> None:
        """Refuse l'association (idempotent) et invalide le cache du matching."""
        self._mongodb_service.refuser_association(calibre_id, mongo_livre_id)
        self.invalidate_cache()

    def annuler_refus_association(self, calibre_id: int, mongo_livre_id: str) -> None:
        """Annule le refus (idempotent) et invalide le cache du matching."""
        self._mongodb_service.annuler_refus_association(calibre_id, mongo_livre_id)
        self.invalidate_cache()

    def list_associations_refusees(self) -> list[dict[str, Any]]:
        """Refus encore applicables : les deux livres existent encore.

        Le livre Calibre doit appartenir à la bibliothèque virtuelle (déjà filtrée
        par la lecture Calibre) et le livre de la base doit exister.
        """
        if not self._calibre_service._available:
            return []
        try:
            refus = list(self._mongodb_service.get_associations_refusees())
            if not refus:
                return []
            calibre_books, mongo_livres, authors_by_id = self._get_data()
        except Exception as e:
            logger.error(
                "Lecture des associations refusées impossible: la liste des refus "
                f"est vide ({e})"
            )
            return []

        calibre_by_id = {b["id"]: b for b in calibre_books}
        livres_by_id = {str(livre["_id"]): livre for livre in mongo_livres}
        result: list[dict[str, Any]] = []
        for r in refus:
            calibre_book = calibre_by_id.get(r["calibre_id"])
            livre = livres_by_id.get(str(r["mongo_livre_id"]))
            if calibre_book is None or livre is None:
                continue
            result.append(
                {
                    "calibre_id": calibre_book["id"],
                    "calibre_title": calibre_book["title"],
                    "calibre_authors": calibre_book.get("authors", []),
                    "mongo_livre_id": str(livre["_id"]),
                    "mongo_titre": livre.get("titre", ""),
                    "mongo_auteur": authors_by_id.get(livre.get("auteur_id", ""), ""),
                    "refuse_le": (
                        r["refuse_le"].isoformat() if r.get("refuse_le") else None
                    ),
                }
            )
        return result

    def _build_mongo_by_norm_title(
        self, mongo_livres: list[dict[str, Any]]
    ) -> dict[str, dict[str, Any]]:
        """Index les livres MongoDB par titre normalisé (exact match, tier 1)."""
        mongo_by_norm: dict[str, dict[str, Any]] = {}
        for livre in mongo_livres:
            norm = normalize_for_matching(livre.get("titre", ""))
            if norm:
                mongo_by_norm[norm] = livre
        return mongo_by_norm

    def get_calibre_id_to_mongo_livre_id_map(self) -> dict[int, str]:
        """Associe chaque livre Calibre matché à son mongo_livre_id.

        Matching par titre normalisé exact (tier 1), sur l'ensemble de la
        bibliothèque Calibre. Utilisé pour rendre les tuiles cliquables
        vers la fiche livre LMELP correspondante (Issue #277).

        Returns:
            Dict {calibre_id: mongo_livre_id} uniquement pour les paires matchées.
        """
        if not self._calibre_service._available:
            return {}

        try:
            calibre_books, mongo_livres, _authors_by_id = self._get_data()
        except Exception as e:
            logger.error(f"Erreur récupération données pour mapping calibre-mongo: {e}")
            return {}

        mongo_by_norm = self._build_mongo_by_norm_title(mongo_livres)

        result: dict[int, str] = {}
        for book in calibre_books:
            norm = normalize_for_matching(book["title"])
            mongo_livre = mongo_by_norm.get(norm)
            if mongo_livre:
                result[book["id"]] = str(mongo_livre["_id"])

        return result

    def get_onkindle_books(self) -> list[dict[str, Any]]:
        """Retourne les livres Calibre tagués 'onkindle', enrichis avec les données MongoDB.

        Pour chaque livre Calibre avec le tag 'onkindle', cherche le livre correspondant
        dans MongoDB (matching par titre normalisé) et enrichit avec :
        - mongo_livre_id, auteur_id, url_babelio (depuis livres collection)
        - note_moyenne (calculée depuis avis_critiques)

        Returns:
            Liste de dicts triés par titre, avec données Calibre + enrichissement MongoDB.
        """
        if not self._calibre_service._available:
            return []

        try:
            calibre_books, mongo_livres, authors_by_id = self._get_data()
        except Exception as e:
            logger.error(f"Erreur récupération données onkindle: {e}")
            return []

        # Filter calibre books with onkindle tag
        onkindle_books = [b for b in calibre_books if "onkindle" in b.get("tags", [])]

        if not onkindle_books:
            return []

        # Build MongoDB lookup: norm_title → mongo livre
        mongo_by_norm = self._build_mongo_by_norm_title(mongo_livres)

        # Build result with MongoDB enrichment
        matched_livre_ids = []
        pre_result = []
        for book in sorted(onkindle_books, key=lambda b: b["title"]):
            norm = normalize_for_matching(book["title"])
            mongo_livre = mongo_by_norm.get(norm)

            mongo_livre_id = None
            auteur_id = None
            url_babelio = None

            if mongo_livre:
                mongo_livre_id = str(mongo_livre["_id"])
                auteur_id_raw = mongo_livre.get("auteur_id")
                auteur_id = str(auteur_id_raw) if auteur_id_raw else None
                url_babelio = mongo_livre.get("url_babelio")
                matched_livre_ids.append(mongo_livre_id)

            pre_result.append(
                {
                    "calibre_id": book["id"],
                    "titre": book["title"],
                    "auteurs": book["authors"],
                    "calibre_rating": book.get("rating"),
                    "calibre_read": book.get("read"),
                    "mongo_livre_id": mongo_livre_id,
                    "auteur_id": auteur_id,
                    "url_babelio": url_babelio,
                    "note_moyenne": None,  # Will be filled below
                    "ko_progress": book.get("ko_progress"),
                    "ko_status": book.get("ko_status"),
                    "ko_date_started": book.get("ko_date_started"),
                    "ko_date_finished": book.get("ko_date_finished"),
                }
            )

        # Enrich with notes from avis_critiques
        notes_by_id = self._mongodb_service.get_notes_for_livres(matched_livre_ids)
        for item in pre_result:
            if item["mongo_livre_id"]:
                item["note_moyenne"] = notes_by_id.get(item["mongo_livre_id"])

        return pre_result

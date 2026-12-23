"""Service autonome pour la consultation des statistiques du cache livres/auteurs."""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from .avis_extraction_service import cle_titre_cite
from .livres_auteurs_cache_service import livres_auteurs_cache_service
from .mongodb_service import mongodb_service


logger = logging.getLogger(__name__)

T = TypeVar("T")


class StatsService:
    """Service pour consulter les statistiques du système cache-first."""

    def __init__(self):
        """Initialise le service de statistiques."""
        self.cache_service = livres_auteurs_cache_service
        self.mongodb_service = mongodb_service

    def _safe(self, metric_name: str, fn: Callable[[], T]) -> T | None:
        """Exécute une fonction de calcul de métrique en isolant son échec.

        Issue #310: avant ce garde-fou, une exception dans un seul compteur
        (ex: collection MongoDB temporairement inaccessible) faisait échouer
        tout `get_cache_statistics()`, donc tout `/api/dashboard/stats` —
        cassant les 14 tuiles du dashboard pour une seule métrique en panne.
        """
        try:
            return fn()
        except Exception as e:
            logger.error(f"Erreur lors du calcul de la métrique '{metric_name}': {e}")
            return None

    def get_cache_statistics(self) -> dict[str, Any]:
        """
        Récupère les statistiques optimisées depuis le cache.

        Returns:
            Dictionnaire avec les statistiques complètes (incluant métriques Issue #124 et #128)
        """
        result = self.cache_service.get_statistics_from_cache()
        stats = dict(result) if result else {}

        # Issue #124: Ajouter métriques de complétude URL Babelio
        stats["books_without_url_babelio"] = self._safe(
            "books_without_url_babelio", self._count_books_without_url_babelio
        )
        stats["authors_without_url_babelio"] = self._safe(
            "authors_without_url_babelio", self._count_authors_without_url_babelio
        )

        # Issue #128: Ajouter nouvelles métriques
        stats["last_episode_date"] = self._safe(
            "last_episode_date", self._get_last_episode_date
        )
        stats["episodes_without_avis_critiques"] = self._safe(
            "episodes_without_avis_critiques",
            self._count_episodes_without_avis_critiques,
        )
        stats["avis_critiques_without_analysis"] = self._safe(
            "avis_critiques_without_analysis",
            self._count_avis_critiques_without_analysis,
        )

        # Issue #185: Ajouter métriques des badges d'émissions
        stats["emissions_sans_avis"] = self._safe(
            "emissions_sans_avis", self._count_emissions_sans_avis
        )
        stats["emissions_with_problems"] = self._safe(
            "emissions_with_problems", self._count_emissions_with_problems
        )

        # Issue #238: Livres avec url_babelio mais sans url_cover
        stats["books_without_cover"] = self._safe(
            "books_without_cover", self._count_books_without_cover
        )

        # Issue #302: Épisodes sans transcription, réintégré au payload caché
        # standard (auparavant endpoint dédié non-caché, nécessaire tant que
        # la transcription se lançait depuis lmelp — une appli externe dont ce
        # backend ne pouvait pas observer les écritures pour invalider le
        # cache dashboard). Le pipeline PGX écrit désormais `transcription`
        # via ce même MongoClient, donc DashboardStatsInvalidationListener
        # invalide nativement ce cache sur toute écriture `episodes`.
        stats["episodes_without_transcription_count"] = self._safe(
            "episodes_without_transcription_count",
            self._count_episodes_without_transcription,
        )

        # Issue #466: émissions à traiter dans la correction des Passages
        passages = self._safe("emissions_passages", self._count_emissions_passages)
        stats["passages_a_traiter_count"] = passages["a_traiter"] if passages else None
        stats["emissions_sans_segment_count"] = (
            passages["sans_segment"] if passages else None
        )

        return stats

    def _count_emissions_passages(self) -> dict[str, int]:
        """Émissions 🔵 + 🟠 (à traiter) et 🔴 (sans Segments), Issue #466.

        `statuts()` est indexé par `episode_oid` (String) ; `emissions.episode_id`
        est un ObjectId : conversion explicite.
        """
        from .passages_service import passages_service

        statuts = passages_service.statuts()
        a_traiter = sans_segment = 0
        for e in self.mongodb_service.get_collection("emissions").find(
            {}, {"episode_id": 1}
        ):
            statut = statuts.get(str(e.get("episode_id")))
            if statut is None:
                sans_segment += 1
            elif statut != "valide":
                a_traiter += 1
        return {"a_traiter": a_traiter, "sans_segment": sans_segment}

    def _count_books_without_url_babelio(self) -> int:
        """
        Compte les livres sans URL Babelio (Issue #124, #128).

        Compte uniquement les livres à traiter manuellement (sans url_babelio).
        Exclut les livres avec babelio_not_found: true car confirmés comme absents de Babelio.

        Returns:
            Nombre de livres sans lien Babelio (à traiter manuellement)
        """
        livres_collection = self.mongodb_service.get_collection("livres")
        count: int = livres_collection.count_documents(
            {
                "$and": [
                    {
                        "$or": [
                            {"url_babelio": None},
                            {"url_babelio": {"$exists": False}},
                        ]
                    },
                    {
                        "$or": [
                            {"babelio_not_found": {"$ne": True}},
                            {"babelio_not_found": {"$exists": False}},
                        ]
                    },
                ]
            }
        )
        return count

    def _count_authors_without_url_babelio(self) -> int:
        """
        Compte les auteurs sans URL Babelio (Issue #124, #128).

        Compte uniquement les auteurs à traiter manuellement (sans url_babelio).
        Exclut les auteurs avec babelio_not_found: true car confirmés comme absents de Babelio.

        Returns:
            Nombre d'auteurs sans lien Babelio (à traiter manuellement)
        """
        auteurs_collection = self.mongodb_service.get_collection("auteurs")
        count: int = auteurs_collection.count_documents(
            {
                "$and": [
                    {
                        "$or": [
                            {"url_babelio": None},
                            {"url_babelio": {"$exists": False}},
                        ]
                    },
                    {
                        "$or": [
                            {"babelio_not_found": {"$ne": True}},
                            {"babelio_not_found": {"$exists": False}},
                        ]
                    },
                ]
            }
        )
        return count

    def _get_last_episode_date(self) -> str | None:
        """
        Récupère la date du dernier épisode en base (Issue #128).

        Returns:
            Date de diffusion du dernier épisode (format ISO), ou None si aucun épisode
        """
        episodes_collection = self.mongodb_service.get_collection("episodes")
        last_episode = episodes_collection.find_one(
            sort=[("diffusion", -1)], projection={"diffusion": 1}
        )
        if last_episode and "diffusion" in last_episode:
            # Retourner la date au format ISO string
            diffusion = last_episode["diffusion"]
            if hasattr(diffusion, "isoformat"):
                return str(diffusion.isoformat())
            return str(diffusion)
        return None

    def _count_episodes_without_avis_critiques(self) -> int:
        """
        Compte les épisodes non masqués, avec transcription, sans avis critiques
        extraits (Issue #128, exclusion sans-transcription: Issue #298).

        Un épisode sans transcription ne peut pas encore avoir d'avis critiques
        (générés à partir de la transcription) : il est exclu pour ne pas gonfler
        artificiellement le compte d'épisodes réellement à traiter.

        Returns:
            Nombre d'épisodes où masked=False, transcription présente,
            et sans avis critiques
        """
        episodes_collection = self.mongodb_service.get_collection("episodes")
        avis_critiques_collection = self.mongodb_service.get_collection(
            "avis_critiques"
        )

        # Compter les épisodes non masqués avec transcription (Issue #298)
        non_masked_count = episodes_collection.count_documents(
            {
                "$and": [
                    {"$or": [{"masked": False}, {"masked": {"$exists": False}}]},
                    {"transcription": {"$nin": [None, ""]}},
                ]
            }
        )

        # FIX: Utiliser aggregation pour filtrer les avis dont l'épisode est masqué
        # Seuls les avis_critiques avec épisode non masqué doivent être comptés
        pipeline = [
            {
                "$lookup": {
                    "from": "episodes",
                    "let": {"episode_oid_str": "$episode_oid"},
                    "pipeline": [
                        {
                            "$match": {
                                "$expr": {
                                    "$eq": [{"$toString": "$_id"}, "$$episode_oid_str"]
                                }
                            }
                        }
                    ],
                    "as": "episode",
                }
            },
            {"$unwind": "$episode"},
            {
                "$match": {
                    "$or": [
                        {"episode.masked": {"$ne": True}},
                        {"episode.masked": {"$exists": False}},
                    ]
                }
            },
            {"$group": {"_id": "$episode_oid"}},
        ]

        episodes_with_avis_non_masques = list(
            avis_critiques_collection.aggregate(pipeline)
        )
        episodes_with_avis_count = len(episodes_with_avis_non_masques)

        # Retourner la différence
        return int(max(0, non_masked_count - episodes_with_avis_count))

    def _episodes_avec_livres_hors_cache(self) -> set[str]:
        """Épisodes analysés dont un livre du résumé n'a pas d'entrée de cache.

        Livres et Auteurs affiche ces livres non traités (pastille rouge) : leur
        épisode n'est pas entièrement passé par Livres et Auteurs. Même calcul que
        la page (`books_missing_from_partial_cache`), titres écartés exclus.
        Retourne des episode_oid (String).
        """
        from .books_extraction_service import books_extraction_service

        cache_par_episode: dict[str, list[dict[str, Any]]] = {}
        for entree in self.mongodb_service.get_collection("livresauteurs_cache").find(
            {},
            {"episode_oid": 1, "titre": 1, "suggested_title": 1, "validated_title": 1},
        ):
            if entree.get("episode_oid"):
                cache_par_episode.setdefault(str(entree["episode_oid"]), []).append(
                    entree
                )

        episodes: set[str] = set()
        for avis in self.mongodb_service.get_collection("avis_critiques").find(
            {}, {"episode_oid": 1, "summary": 1, "livres_ecartes": 1}
        ):
            cache = cache_par_episode.get(str(avis.get("episode_oid")))
            if not cache:
                continue
            try:
                if books_extraction_service.books_missing_from_partial_cache(
                    [avis], cache
                ):
                    episodes.add(str(avis["episode_oid"]))
            except Exception as e:
                logger.warning(f"Livres hors cache ({avis.get('episode_oid')}): {e}")
        return episodes

    def _count_avis_critiques_without_analysis(self) -> int:
        """
        Compte les épisodes non masqués avec avis critiques mais sans analyse (Issue #128, #143, #148).

        Un épisode est considéré comme "avec avis critique" s'il existe au moins un document
        dans avis_critiques qui référence cet épisode.

        Un épisode est considéré comme "analysé" s'il existe au moins un document
        dans livresauteurs_cache qui référence cet épisode.

        Exclut les épisodes masqués (Issue #143).

        Returns:
            Nombre d'épisodes avec avis critiques mais sans analyse (épisodes non masqués uniquement)
        """
        episodes_collection = self.mongodb_service.get_collection("episodes")
        avis_critiques_collection = self.mongodb_service.get_collection(
            "avis_critiques"
        )
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        # Récupérer les IDs des épisodes NON masqués
        non_masked_episodes = episodes_collection.find(
            {"$or": [{"masked": False}, {"masked": {"$exists": False}}]}, {"_id": 1}
        )
        non_masked_episode_ids = {ep["_id"] for ep in non_masked_episodes}

        # Récupérer les épisodes distincts qui ont des avis critiques
        # IMPORTANT (Issue #148): episode_oid est stocké comme STRING dans la base,
        # on doit le convertir en ObjectId pour matcher avec les IDs de episodes.find()
        from bson import ObjectId

        episodes_with_avis = {
            ObjectId(ep_id) if isinstance(ep_id, str) else ep_id
            for ep_id in avis_critiques_collection.distinct("episode_oid")
            if ep_id is not None
        }

        # Filtrer pour ne garder que les épisodes NON masqués
        episodes_with_avis_non_masked = episodes_with_avis & non_masked_episode_ids

        # Récupérer les épisodes distincts qui ont été analysés
        # IMPORTANT (Issue #148): episode_oid est stocké comme STRING dans la base,
        # on doit le convertir en ObjectId pour matcher avec les IDs de episodes.find()
        episodes_analyzed = {
            ObjectId(ep_id) if isinstance(ep_id, str) else ep_id
            for ep_id in cache_collection.distinct("episode_oid")
            if ep_id is not None
        }

        # Filtrer pour ne garder que les épisodes NON masqués
        episodes_analyzed_non_masked = episodes_analyzed & non_masked_episode_ids

        # Un épisode dont un livre du résumé n'a pas d'entrée de cache n'est
        # que partiellement analysé (Issue #451)
        episodes_analyzed_non_masked -= {
            ObjectId(ep_id) for ep_id in self._episodes_avec_livres_hors_cache()
        }

        # Épisodes avec avis mais non (entièrement) analysés
        return len(episodes_with_avis_non_masked - episodes_analyzed_non_masked)

    def get_detailed_breakdown(self) -> list[dict[str, Any]]:
        """
        Récupère une répartition détaillée par biblio_verification_status.

        Returns:
            Liste des groupes avec comptes et exemples de livres
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        pipeline = [
            {
                "$group": {
                    "_id": "$biblio_verification_status",
                    "count": {"$sum": 1},
                    "books": {"$push": {"auteur": "$auteur", "titre": "$titre"}},
                }
            }
        ]

        return list(cache_collection.aggregate(pipeline))

    def get_validation_status_breakdown(self) -> list[dict[str, Any]]:
        """
        Récupère la répartition par validation_status.

        Returns:
            Liste des statuts de validation avec comptes
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        pipeline = [{"$group": {"_id": "$validation_status", "count": {"$sum": 1}}}]

        return list(cache_collection.aggregate(pipeline))

    def get_recent_processed_books(self, limit: int = 5) -> list[dict[str, Any]]:
        """
        Récupère les livres récemment auto-traités.

        Args:
            limit: Nombre maximum de livres à retourner

        Returns:
            Liste des livres récemment traités
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        return list(
            cache_collection.find({"validation_status": "mongo"})
            .sort("processed_at", -1)
            .limit(limit)
        )

    def get_human_readable_summary(self) -> str:
        """
        Formate un résumé lisible des statistiques.

        Returns:
            Résumé formaté pour affichage console
        """
        stats = self.get_cache_statistics()

        total_en_attente = (
            stats.get("couples_suggested_pas_en_base", 0)
            + stats.get("couples_not_found_pas_en_base", 0)
            + stats.get("couples_pending", 0)
        )

        total_traites = (
            stats.get("couples_en_base", 0)
            + total_en_attente
            + stats.get("couples_rejected", 0)
        )

        summary = f"""📊 STATISTIQUES CACHE LIVRES/AUTEURS

🚀 Auto-traités (en base) : {stats.get("couples_en_base", 0)} (couples)
📚 Livres uniques         : {stats.get("livres_uniques", 0)}
⏳ En attente validation  : {total_en_attente}
   ├─ 💡 Suggestions      : {stats.get("couples_suggested_pas_en_base", 0)}
   ├─ ❌ Non trouvés      : {stats.get("couples_not_found_pas_en_base", 0)}
   └─ ⏸️  Pending         : {stats.get("couples_pending", 0)}
🗑️  Rejetés             : {stats.get("couples_rejected", 0)}
📺 Avis critiques analysés : {stats.get("avis_critiques_analyses", 0)}
📝 Épisodes non traités : {stats.get("episodes_non_traites", 0)}

Total livres traités : {total_traites}"""

        return summary

    def display_console_stats(self) -> None:
        """Affiche les statistiques complètes dans la console."""
        print(self.get_human_readable_summary())
        print()

        # Afficher la répartition détaillée
        print("🔍 RÉPARTITION DÉTAILLÉE PAR STATUT:")
        breakdown = self.get_detailed_breakdown()

        for group in breakdown:
            status = group["_id"] or "null"
            count = group["count"]
            books = group.get("books", [])

            status_emoji = {
                "verified": "✅",
                "suggested": "💡",
                "not_found": "❌",
                "pending": "⏸️",
                "null": "❓",
            }.get(status, "📄")

            print(f"  {status_emoji} {status}: {count} livre(s)")

            # Afficher quelques exemples
            for book in books[:3]:  # Max 3 exemples
                print(f"    - {book['auteur']} - {book['titre']}")

            if len(books) > 3:
                print(f"    ... et {len(books) - 3} autres")
            print()

        # Afficher les livres récemment traités
        print("🕒 RÉCEMMENT AUTO-TRAITÉS:")
        recent = self.get_recent_processed_books()

        if recent:
            for book in recent:
                processed_date = book.get("processed_at", "Date inconnue")
                print(f"  📚 {book['auteur']} - {book['titre']} ({processed_date})")
        else:
            print("  Aucun livre récemment traité")

    def _count_emissions_sans_avis(self) -> int:
        """
        Compte les émissions sans avis (⚪) passées par Livres et Auteurs (Issue #445).

        Une émission est comptée si elle n'a aucun avis extrait et si son épisode a au
        moins une entrée livresauteurs_cache, toutes au statut "mongo" (« ✅ Traité »).
        Une émission pas encore traitée dans Livres et Auteurs figure déjà dans
        « Avis critiques sans analyse » : elle n'est pas comptée ici.

        IMPORTANT: emissions._id et emissions.episode_id sont des ObjectId, mais
        avis.emission_oid et livresauteurs_cache.episode_oid sont des String.

        Returns:
            Nombre d'émissions sans avis dont tous les livres sont traités
        """
        emissions_collection = self.mongodb_service.get_collection("emissions")

        # Aggregation pipeline: compter les émissions avec 0 avis
        pipeline = [
            # Step 1: Convertir _id (ObjectId) en String pour le lookup
            {"$addFields": {"emission_id_str": {"$toString": "$_id"}}},
            # Step 2: Joindre les avis pour chaque émission
            # Note: avis.emission_oid est String, emissions._id est ObjectId
            {
                "$lookup": {
                    "from": "avis",
                    "localField": "emission_id_str",
                    "foreignField": "emission_oid",
                    "as": "avis_list",
                }
            },
            # Step 3: Ajouter un champ avis_count
            {"$addFields": {"avis_count": {"$size": "$avis_list"}}},
            # Step 4: Filtrer les émissions avec avis_count == 0 (condition no_avis)
            {"$match": {"avis_count": 0}},
            {"$project": {"episode_id": 1}},
        ]
        emissions_sans_avis = list(emissions_collection.aggregate(pipeline))
        if not emissions_sans_avis:
            return 0

        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        # un livre du résumé sans entrée de cache n'est pas traité (Issue #451) :
        # l'émission compte alors dans « Avis critiques sans analyse »
        episodes_traites = (
            set(cache_collection.distinct("episode_oid"))
            - set(
                cache_collection.distinct("episode_oid", {"status": {"$ne": "mongo"}})
            )
            - self._episodes_avec_livres_hors_cache()
        )
        return sum(
            1
            for emission in emissions_sans_avis
            if str(emission.get("episode_id")) in episodes_traites
        )

    def _count_emissions_with_problems(self) -> int:
        """
        Compte les émissions avec problèmes = badge rouge (🔴) + badge jaune (🟡).

        Rouge (count_mismatch): Écart de comptage OU note manquante
        Jaune (unmatched): Livres non matchés

        Lectures groupées : 3 requêtes (émissions, avis, livres), quel que soit
        le nombre d'émissions.

        La logique de badge est préservée depuis _calculate_emission_badge_status
        (app.py:1058-1133) pour garantir la cohérence.

        Returns:
            Nombre total d'émissions avec problèmes (rouge + jaune)
        """
        emissions_collection = self.mongodb_service.get_collection("emissions")
        avis_collection = self.mongodb_service.get_collection("avis")
        livres_collection = self.mongodb_service.get_collection("livres")

        # Step 1: Récupérer toutes les émissions (requête unique)
        emissions = list(emissions_collection.find({}, {"_id": 1, "episode_id": 1}))

        # Step 2: Récupérer tous les avis d'un coup (requête unique)
        all_avis = list(
            avis_collection.find(
                {},
                {
                    "emission_oid": 1,
                    "livre_titre_extrait": 1,
                    "livre_oid": 1,
                    "note": 1,
                },
            )
        )

        # Step 3: Grouper les avis par emission_id en mémoire (O(N))
        avis_by_emission: dict[str, list[dict[str, Any]]] = {}
        for avis in all_avis:
            emission_id = avis.get("emission_oid")
            if emission_id:
                if emission_id not in avis_by_emission:
                    avis_by_emission[emission_id] = []
                avis_by_emission[emission_id].append(avis)

        # Step 3b: Nombre de livres MongoDB par épisode, en une seule requête
        # (un livre compte une fois par épisode, comme `count_documents`)
        episode_ids = {str(e["episode_id"]) for e in emissions}
        livres_per_episode: dict[str, int] = {}
        if episode_ids:
            for livre in livres_collection.find(
                {"episodes": {"$in": list(episode_ids)}}, {"episodes": 1}
            ):
                for episode_id in set(livre.get("episodes") or []) & episode_ids:
                    livres_per_episode[episode_id] = (
                        livres_per_episode.get(episode_id, 0) + 1
                    )

        # Step 4: Pour chaque émission, calculer le badge status (en mémoire, rapide)
        count = 0
        for emission in emissions:
            emission_id_str = str(emission["_id"])
            episode_id_str = str(emission["episode_id"])

            # Récupérer les avis pour cette émission
            emission_avis = avis_by_emission.get(emission_id_str, [])

            # Ignorer si pas d'avis (badge no_avis, pas un problème)
            if not emission_avis:
                continue

            # Calculer le badge status (même logique que _calculate_emission_badge_status)
            unique_titles: set[str] = set()
            unmatched_count = 0
            missing_notes_count = 0

            for avis in emission_avis:
                titre = avis.get("livre_titre_extrait", "")
                if titre:
                    unique_titles.add(cle_titre_cite(titre))
                    if avis.get("livre_oid") is None:
                        unmatched_count += 1
                    if avis.get("note") is None:
                        missing_notes_count += 1

            livres_summary = len(unique_titles)

            livres_mongo_count = livres_per_episode.get(episode_id_str, 0)

            # Déterminer le badge status
            # 🔴 count_mismatch: écart de comptage OU note manquante
            # 🟡 unmatched: comptes égaux mais livre(s) non matché(s)
            if (
                livres_summary != livres_mongo_count
                or missing_notes_count > 0
                or unmatched_count > 0
            ):
                count += 1

        return count

    _EPISODES_WITHOUT_TRANSCRIPTION_FILTER = {
        "$and": [
            {
                "$or": [
                    {"masked": {"$ne": True}},
                    {"masked": {"$exists": False}},
                ]
            },
            {
                "$or": [
                    {"transcription": None},
                    {"transcription": ""},
                    {"transcription": {"$exists": False}},
                ]
            },
        ]
    }

    def _count_episodes_without_transcription(self) -> int:
        """
        Compte les épisodes non masqués sans transcription (Issue #298).

        Reprend la logique de `Episodes.get_missing_transcriptions()` de lmelp
        (transcription vide ou null/absente), avec l'exclusion des épisodes
        masqués déjà appliquée aux autres compteurs de ce service.

        Returns:
            Nombre d'épisodes non masqués sans transcription
        """
        episodes_collection = self.mongodb_service.get_collection("episodes")
        return int(
            episodes_collection.count_documents(
                self._EPISODES_WITHOUT_TRANSCRIPTION_FILTER
            )
        )

    def get_episodes_without_transcription(self) -> list[dict[str, Any]]:
        """
        Liste les épisodes non masqués sans transcription (Issue #302).

        Même filtre que _count_episodes_without_transcription(), mais retourne
        les documents (id/titre/date) pour peupler la sélection de la file de
        transcription PGX, plutôt qu'un simple compte.

        Returns:
            Liste de dicts {id, titre, date}
        """
        episodes_collection = self.mongodb_service.get_collection("episodes")
        episodes = episodes_collection.find(
            self._EPISODES_WITHOUT_TRANSCRIPTION_FILTER, {"titre": 1, "date": 1}
        )
        result = []
        for episode in episodes:
            date_value = episode.get("date")
            result.append(
                {
                    "id": str(episode["_id"]),
                    "titre": episode.get("titre"),
                    "date": date_value.isoformat()
                    if isinstance(date_value, datetime)
                    else date_value,
                }
            )
        return result

    def _count_books_without_cover(self) -> int:
        """Compte les livres avec url_babelio mais sans url_cover (Issue #238)."""
        livres_collection = self.mongodb_service.get_collection("livres")
        return int(
            livres_collection.count_documents(
                {
                    "url_babelio": {"$exists": True, "$ne": None},
                    "$or": [
                        {"url_cover": {"$exists": False}},
                        {"url_cover": None},
                    ],
                }
            )
        )


# Instance globale pour utilisation directe
stats_service = StatsService()

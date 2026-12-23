"""Service de cache pour les couples auteurs/livres (Issue #66 - Phase 1)."""

from datetime import datetime
from typing import Any

from bson import ObjectId

from .mongodb_service import mongodb_service


class LivresAuteursCacheService:
    """Service pour gérer le cache des couples auteurs/livres."""

    def __init__(self):
        """Initialise le service de cache."""
        self.mongodb_service = mongodb_service

    def create_cache_entry(
        self, avis_critique_id: ObjectId, book_data: dict[str, Any]
    ) -> ObjectId:
        """
        Crée une nouvelle entrée dans le cache livres-auteurs.

        Args:
            avis_critique_id: ID de l'avis critique source
            book_data: Données du livre extraites et vérifiées

        Returns:
            ObjectId de l'entrée créée

        Raises:
            ValueError: Si des champs obligatoires manquent
        """
        # Validation des champs obligatoires (système simplifié)
        required_fields = ["auteur", "titre", "episode_oid", "status"]
        for field in required_fields:
            if field not in book_data:
                raise ValueError(f"Champ obligatoire manquant: {field}")

        # Validation des statuts autorisés (4 statuts corrects selon spécification)
        allowed_statuses = ["not_found", "suggested", "verified", "mongo"]
        if book_data["status"] not in allowed_statuses:
            raise ValueError(
                f"Statut invalide: {book_data['status']}. Statuts autorisés: {allowed_statuses}"
            )

        # Préparer les données pour l'insertion
        now = datetime.now()

        # Système simplifié : champs essentiels seulement
        cache_entry = {
            "avis_critique_id": avis_critique_id,
            "episode_oid": book_data["episode_oid"],
            "auteur": book_data["auteur"],
            "titre": book_data["titre"],
            # titre de la ligne du résumé : écrit une fois, jamais modifié (#482)
            "titre_resume": book_data.get("titre_resume") or book_data["titre"],
            "editeur": book_data.get("editeur", ""),
            "programme": book_data.get("programme", False),
            "status": book_data["status"],  # UN SEUL statut unifié
            "created_at": now,
            "updated_at": now,
        }

        # Ajouter les suggestions SEULEMENT si fournies (avantage NoSQL)
        if "suggested_author" in book_data and book_data["suggested_author"]:
            cache_entry["suggested_author"] = book_data["suggested_author"]
        if "suggested_title" in book_data and book_data["suggested_title"]:
            cache_entry["suggested_title"] = book_data["suggested_title"]

        # Ajouter les enrichissements Babelio SEULEMENT si fournis (Issue #85)
        if "babelio_url" in book_data and book_data["babelio_url"]:
            cache_entry["babelio_url"] = book_data["babelio_url"]
        if "babelio_publisher" in book_data and book_data["babelio_publisher"]:
            cache_entry["babelio_publisher"] = book_data["babelio_publisher"]

        # Upsert dans la collection cache pour éviter les doublons
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        # Filtre d'unicité : combinaison (avis_critique_id, auteur, titre)
        uniqueness_filter = {
            "avis_critique_id": avis_critique_id,
            "auteur": book_data["auteur"],
            "titre": book_data["titre"],
        }

        # Vérifier si une entrée existe déjà
        existing_entry = cache_collection.find_one(uniqueness_filter)

        if existing_entry:
            # Préserver seulement les champs de traitement (NoSQL simplifié)
            cache_entry.update(
                {
                    "created_at": existing_entry.get(
                        "created_at", cache_entry["created_at"]
                    ),
                }
            )

            # Le titre du résumé ne change plus une fois écrit
            if existing_entry.get("titre_resume"):
                cache_entry["titre_resume"] = existing_entry["titre_resume"]

            # Préserver les champs de traitement s'ils existent
            if "author_id" in existing_entry:
                cache_entry["author_id"] = existing_entry["author_id"]
            if "book_id" in existing_entry:
                cache_entry["book_id"] = existing_entry["book_id"]
            if "processed_at" in existing_entry:
                cache_entry["processed_at"] = existing_entry["processed_at"]

            # Préserver le statut de traitement si déjà en base
            if existing_entry.get("status") == "mongo":
                cache_entry["status"] = "mongo"

            # Mettre à jour l'entrée existante
            result = cache_collection.replace_one(uniqueness_filter, cache_entry)
            return ObjectId(existing_entry["_id"])
        # Créer une nouvelle entrée
        result = cache_collection.replace_one(
            uniqueness_filter, cache_entry, upsert=True
        )
        if result.upserted_id is None:
            raise RuntimeError("Failed to create cache entry: no upserted_id returned")
        return ObjectId(result.upserted_id)

    def get_books_by_avis_critique_id(
        self,
        avis_critique_id: ObjectId,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Récupère les livres du cache pour un avis critique donné.

        Args:
            avis_critique_id: ID de l'avis critique
            status: Filtre optionnel par statut unifié ('verified', 'suggested', 'not_found', 'processed')

        Returns:
            Liste des livres trouvés dans le cache
        """
        # Construire le filtre de base (convertir ObjectId en string pour compatibilité)
        avis_critique_id_str = str(avis_critique_id)
        query_filter = {"avis_critique_id": avis_critique_id_str}

        # Ajouter le filtre optionnel (système simplifié)
        if status is not None:
            query_filter["status"] = status

        # Exécuter la requête
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        cursor = cache_collection.find(query_filter)

        # Convertir en liste et retourner
        return list(cursor)

    def get_books_by_episode_oid(
        self,
        episode_oid: str,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Récupère tous les livres en cache pour un episode_oid donné.

        Args:
            episode_oid: OID de l'épisode
            status: Filtre optionnel par statut

        Returns:
            Liste des livres trouvés en cache pour cet épisode
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        # Construire le filtre de base
        query_filter = {"episode_oid": episode_oid}

        # Ajouter filtre de statut si spécifié
        allowed_statuses = ["not_found", "suggested", "verified", "mongo"]
        if status and status in allowed_statuses:
            query_filter["status"] = status

        # Exécuter la requête
        cursor = cache_collection.find(query_filter)

        # Convertir en liste et retourner
        return list(cursor)

    def get_books_by_episode_oids(
        self, episode_oids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        """
        Récupère en une seule requête les livres en cache de plusieurs épisodes.

        Équivalent groupé de `get_books_by_episode_oid()` : chaque `episode_oid`
        demandé est présent dans le résultat, avec une liste vide s'il n'a aucun
        livre en cache.
        """
        books_by_episode: dict[str, list[dict[str, Any]]] = {
            oid: [] for oid in episode_oids
        }
        if not episode_oids:
            return books_by_episode

        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        for book in cache_collection.find({"episode_oid": {"$in": list(episode_oids)}}):
            books_by_episode.setdefault(book["episode_oid"], []).append(book)
        return books_by_episode

    def get_books_by_status(self, status: str) -> list[dict[str, Any]]:
        """
        Récupère tous les livres en cache pour un statut donné, tous épisodes confondus.

        Interroge le champ `status` (système simplifié réellement écrit par
        `create_cache_entry`/`update_validation_status`), contrairement à
        `mongodb_service.get_books_by_validation_status()` qui interroge le
        champ legacy `validation_status`/`biblio_verification_status`,
        jamais peuplé par le flux d'écriture actif (Issue #282).

        Args:
            status: Statut à filtrer ('verified', 'suggested', 'not_found', 'mongo')

        Returns:
            Liste des documents cache correspondants
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        return list(cache_collection.find({"status": status}))

    def get_cache_entry_by_id(self, cache_id: ObjectId) -> dict[str, Any] | None:
        """
        Récupère une entrée de cache par son `_id`.

        Utilisé pour cibler précisément un livre (Issue #282), au lieu de
        traiter en masse tous les livres d'un statut donné.

        Args:
            cache_id: ObjectId de l'entrée de cache

        Returns:
            Le document trouvé, ou None si aucune entrée ne correspond.
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        result: dict[str, Any] | None = cache_collection.find_one({"_id": cache_id})
        return result

    def update_validation_status(
        self, cache_id: ObjectId, status: str, metadata: dict[str, Any]
    ) -> bool:
        """
        Met à jour le statut d'une entrée de cache (système simplifié).

        Args:
            cache_id: ID de l'entrée de cache
            status: Nouveau statut simplifié ('verified', 'suggested', 'not_found', 'processed')
            metadata: Métadonnées associées (IDs, etc.)

        Returns:
            True si mise à jour réussie, False sinon
        """
        now = datetime.now()

        # Préparer les champs à mettre à jour (système simplifié)
        update_fields = {
            "status": status,  # UN SEUL champ de statut
            "updated_at": now,
        }

        # Ajouter processed_at si le statut passe à 'mongo' (livre ajouté en base)
        if status == "mongo":
            update_fields["processed_at"] = now

        # Ajouter les métadonnées du dictionnaire metadata
        for key, value in metadata.items():
            update_fields[key] = value

        # Effectuer la mise à jour
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        result = cache_collection.update_one({"_id": cache_id}, {"$set": update_fields})

        return bool(result.modified_count > 0)

    def mark_as_processed(
        self,
        cache_id: ObjectId,
        author_id: ObjectId,
        book_id: ObjectId,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """
        Marque une entrée comme traitée avec les références vers les collections finales.

        Args:
            cache_id: ID de l'entrée de cache
            author_id: ID de l'auteur créé dans la collection auteurs
            book_id: ID du livre créé dans la collection livres
            metadata: Métadonnées supplémentaires à persister (ex: babelio_publisher)

        Returns:
            True si mise à jour réussie, False sinon
        """
        update_metadata = {
            "author_id": author_id,
            "book_id": book_id,
        }

        # Ajouter les métadonnées supplémentaires si fournies (Issue #85: babelio_publisher)
        if metadata:
            update_metadata.update(metadata)
            # Issue #85: babelio_publisher reste SÉPARÉ de editeur
            # Les deux champs coexistent:
            # - editeur: valeur du markdown (ex: "POL")
            # - babelio_publisher: enrichissement Babelio (ex: "P.O.L.")
            # Le frontend affiche babelio_publisher s'il existe, sinon editeur

        return self.update_validation_status(cache_id, "mongo", update_metadata)

    def mark_summary_corrected(self, cache_id: ObjectId) -> bool:
        """
        Marque qu'une entrée a eu son summary corrigé dans avis_critiques (Issue #67).

        Args:
            cache_id: ID de l'entrée de cache

        Returns:
            True si mise à jour réussie, False sinon
        """
        try:
            cache_collection = self.mongodb_service.get_collection(
                "livresauteurs_cache"
            )
            result = cache_collection.update_one(
                {"_id": cache_id}, {"$set": {"summary_corrected": True}}
            )
            return bool(result.modified_count > 0 or result.matched_count > 0)
        except Exception as e:
            print(f"Erreur lors du marquage summary_corrected pour {cache_id}: {e}")
            return False

    def clear_babelio_suggestion(self, cache_id: ObjectId) -> bool:
        """Retire l'URL et l'éditeur Babelio proposés pour une entrée (Issue #447).

        Appelé quand l'utilisateur valide un livre après avoir vidé le champ URL :
        la page Babelio proposée désignait un autre livre.

        Returns:
            True si l'entrée existe, False sinon
        """
        try:
            cache_collection = self.mongodb_service.get_collection(
                "livresauteurs_cache"
            )
            result = cache_collection.update_one(
                {"_id": cache_id},
                {"$unset": {"babelio_url": "", "babelio_publisher": ""}},
            )
            return bool(result.matched_count > 0)
        except Exception as e:
            print(f"Erreur lors du retrait de l'URL Babelio pour {cache_id}: {e}")
            return False

    def is_summary_corrected(self, cache_id: ObjectId) -> bool:
        """
        Vérifie si le summary a déjà été corrigé pour cette entrée.

        Args:
            cache_id: ID de l'entrée de cache

        Returns:
            True si summary_corrected=True, False sinon
        """
        try:
            cache_collection = self.mongodb_service.get_collection(
                "livresauteurs_cache"
            )
            entry = cache_collection.find_one({"_id": cache_id})
            if entry:
                return bool(entry.get("summary_corrected", False))
            return False
        except Exception as e:
            print(
                f"Erreur lors de la vérification summary_corrected pour {cache_id}: {e}"
            )
            return False

    def get_statistics_from_cache(self) -> dict[str, int]:
        """
        Récupère les statistiques optimisées depuis le cache (système simplifié).

        Returns:
            Dictionnaire des statistiques basées sur le nouveau système unifié
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")

        # Agrégation simplifiée : Compter par statut unifié
        status_pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
        status_stats = list(cache_collection.aggregate(status_pipeline))

        # Construire les statistiques finales (nouveau système simplifié)
        stats = {
            "couples_en_base": 0,
            "couples_suggested_pas_en_base": 0,
            "couples_not_found_pas_en_base": 0,
            "livres_uniques": 0,
            "auteurs_uniques": 0,  # Issue #124
        }

        # Traiter les statistiques par statut unifié
        for item in status_stats:
            status = item["_id"]
            count = item["count"]

            if status == "mongo":
                stats["couples_en_base"] = count
            elif status == "suggested":
                stats["couples_suggested_pas_en_base"] = count
            elif status == "not_found":
                stats["couples_not_found_pas_en_base"] = count

        # Compter les livres uniques réellement en base (collection livres)
        try:
            livres_collection = self.mongodb_service.get_collection("livres")
            stats["livres_uniques"] = livres_collection.count_documents({})
        except Exception as e:
            print(f"Erreur lors du comptage des livres uniques: {e}")
            stats["livres_uniques"] = 0

        # Compter les auteurs uniques réellement en base (collection auteurs) - Issue #124
        try:
            auteurs_collection = self.mongodb_service.get_collection("auteurs")
            stats["auteurs_uniques"] = auteurs_collection.count_documents({})
        except Exception as e:
            print(f"Erreur lors du comptage des auteurs uniques: {e}")
            stats["auteurs_uniques"] = 0

        # Récupérer les IDs des épisodes masqués
        episodes_collection = self.mongodb_service.get_collection("episodes")
        masked_episodes = list(episodes_collection.find({"masked": True}, {"_id": 1}))
        masked_episode_oids = [str(ep["_id"]) for ep in masked_episodes]

        # Compter les avis critiques analysés (nombre d'avis_critique_id distincts dans le cache)
        # Exclure les épisodes masqués
        treated_avis_ids = cache_collection.distinct(
            "avis_critique_id", {"episode_oid": {"$nin": masked_episode_oids}}
        )
        stats["avis_critiques_analyses"] = len(treated_avis_ids)

        # Ajouter les épisodes non traités (réutilise le calcul ci-dessus)
        stats["episodes_non_traites"] = self._get_untreated_count_with_treated_ids(
            treated_avis_ids, masked_episode_oids
        )

        # Compter les épisodes sans émission
        # Logique : épisodes NON MASQUÉS déjà passés dans Livres et Auteurs
        # (entrées dans le cache, quel que soit leur statut) mais sans émission.
        # Un épisode absent du cache relève du seul compteur « non traités ».
        try:
            emissions_collection = self.mongodb_service.get_collection("emissions")

            # episode_oid est une String dans le cache
            episodes_traites = {
                oid
                for oid in cache_collection.distinct(
                    "episode_oid", {"episode_oid": {"$nin": masked_episode_oids}}
                )
                if oid
            }

            # emissions.episode_id est un ObjectId
            all_emissions = list(emissions_collection.find({}, {"episode_id": 1}))
            episodes_with_emission = {
                str(emission["episode_id"]) for emission in all_emissions
            }

            episodes_sans_emission = episodes_traites - episodes_with_emission
            stats["episodes_sans_emission"] = len(episodes_sans_emission)
        except Exception as e:
            print(f"Erreur lors du comptage des épisodes sans émission: {e}")
            stats["episodes_sans_emission"] = 0

        return stats

    def get_untreated_avis_critiques_count(self) -> int:
        """
        Compte les avis critiques non encore traités (pas dans le cache).

        Returns:
            Nombre d'avis critiques non traités
        """
        # Récupérer les IDs des épisodes masqués
        episodes_collection = self.mongodb_service.get_collection("episodes")
        masked_episodes = list(episodes_collection.find({"masked": True}, {"_id": 1}))
        masked_episode_oids = [str(ep["_id"]) for ep in masked_episodes]

        # Compter le total d'avis critiques (excluant les épisodes masqués)
        avis_collection = self.mongodb_service.get_collection("avis_critiques")
        total_avis = avis_collection.count_documents(
            {"episode_oid": {"$nin": masked_episode_oids}}
        )

        # Compter les avis critiques distincts dans le cache (excluant les épisodes masqués)
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        treated_avis_ids = cache_collection.distinct(
            "avis_critique_id", {"episode_oid": {"$nin": masked_episode_oids}}
        )
        treated_count = len(treated_avis_ids)

        return int(total_avis - treated_count)

    def _get_untreated_count_with_treated_ids(
        self, treated_avis_ids: list, masked_episode_oids: list | None = None
    ) -> int:
        """
        Compte les avis critiques non encore traités (optimisé avec IDs déjà calculés).

        Args:
            treated_avis_ids: Liste des avis_critique_id déjà traités
            masked_episode_oids: Liste des OIDs d'épisodes masqués (optionnel)

        Returns:
            Nombre d'avis critiques non traités
        """
        if masked_episode_oids is None:
            # Récupérer les IDs des épisodes masqués si non fournis
            episodes_collection = self.mongodb_service.get_collection("episodes")
            masked_episodes = list(
                episodes_collection.find({"masked": True}, {"_id": 1})
            )
            masked_episode_oids = [str(ep["_id"]) for ep in masked_episodes]

        # Compter le total d'avis critiques (excluant les épisodes masqués)
        avis_collection = self.mongodb_service.get_collection("avis_critiques")
        total_avis = avis_collection.count_documents(
            {"episode_oid": {"$nin": masked_episode_oids}}
        )

        # Utiliser la liste déjà calculée
        treated_count = len(treated_avis_ids)

        return int(total_avis - treated_count)

    def delete_cache_by_episode(self, episode_oid: str) -> int:
        """
        Supprime toutes les entrées de cache pour un épisode donné.

        Args:
            episode_oid: ID de l'épisode dont on veut supprimer le cache

        Returns:
            Nombre de documents supprimés
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        result = cache_collection.delete_many({"episode_oid": episode_oid})
        return int(result.deleted_count)

    def delete_unvalidated_cache_by_episode(self, episode_oid: str) -> int:
        """
        Supprime les entrées de cache d'un épisode, sauf les livres déjà en base.

        Les entrées `status: "mongo"` sont conservées : rafraîchir le cache ne
        défait jamais un livre en base. Seule la génération du résumé peut
        remettre en cause les livres d'un épisode (`delete_cache_by_episode`).

        Returns:
            Nombre de documents supprimés
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        result = cache_collection.delete_many(
            {"episode_oid": episode_oid, "status": {"$ne": "mongo"}}
        )
        return int(result.deleted_count)

    def delete_unvalidated_entries_by_title(self, episode_oid: str, titre: str) -> int:
        """
        Supprime les entrées non validées (status != "mongo") d'un titre écarté.

        La comparaison des titres passe par `normalize_for_matching`. Une
        entrée déjà en base (status "mongo") est conservée.

        Returns:
            Nombre d'entrées supprimées
        """
        from ..utils.livres_ecartes import is_titre_ecarte

        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        ecarte = [{"titre": titre}]
        ids = [
            entry["_id"]
            for entry in cache_collection.find(
                {"episode_oid": episode_oid, "status": {"$ne": "mongo"}}
            )
            if is_titre_ecarte(entry.get("titre", ""), ecarte)
        ]
        if not ids:
            return 0
        result = cache_collection.delete_many({"_id": {"$in": ids}})
        return int(result.deleted_count)

    def reopen_entry(self, cache_id: ObjectId) -> bool:
        """Remet une entrée `mongo` à traiter, sans aucune trace de sa validation.

        L'entrée garde le livre tel que le résumé le cite (`auteur`, `titre`,
        `titre_resume`, `editeur`) et passe à `not_found` : la ligne propose
        « Ajouter » avec ces valeurs, sans suggestion Babelio à reprendre.

        Returns:
            True si l'entrée existe, False sinon
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        result = cache_collection.update_one(
            {"_id": cache_id},
            {
                "$set": {"status": "not_found", "updated_at": datetime.now()},
                "$unset": dict.fromkeys(
                    (
                        "book_id",
                        "author_id",
                        "processed_at",
                        "validated_author",
                        "validated_title",
                        "validation_status",
                        "suggested_author",
                        "suggested_title",
                        "babelio_url",
                        "babelio_publisher",
                        "summary_corrected",
                    ),
                    "",
                ),
            },
        )
        return bool(result.matched_count > 0)

    def delete_cache_entry(self, cache_id: ObjectId) -> dict[str, Any] | None:
        """
        Supprime une entrée de cache précise par son `_id`.

        Permet de retirer un livre détecté par erreur (mentionné en passant,
        pas au programme) avant qu'il ne soit validé/créé en base.

        Args:
            cache_id: ObjectId de l'entrée de cache à supprimer

        Returns:
            Le document supprimé (pour écarter son titre), ou None si aucune
            entrée ne correspondait
        """
        cache_collection = self.mongodb_service.get_collection("livresauteurs_cache")
        deleted: dict[str, Any] | None = cache_collection.find_one_and_delete(
            {"_id": cache_id}
        )
        return deleted


# Instance globale du service
livres_auteurs_cache_service = LivresAuteursCacheService()

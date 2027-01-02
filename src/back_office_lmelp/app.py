"""Application FastAPI principale."""

# CRITIQUE (Issue #171): Charger .env AVANT tous les imports de services
# Les singletons lisent os.getenv() dans __init__() au moment de l'import
# Si load_dotenv() n'est pas appelé avant, toutes les variables sont vides
from dotenv import load_dotenv  # noqa: I001

load_dotenv()

# ruff: noqa: E402
# Justification: load_dotenv() DOIT être appelé avant tous les imports de services
# car les singletons lisent les variables d'environnement dans __init__()
import logging  # noqa: I001

# Configure logging AVANT les imports pour voir les logs d'initialisation des services
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

import asyncio
import json
import os
import re
import socket
from collections.abc import AsyncGenerator, Callable, Iterable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal


if TYPE_CHECKING:
    import uvicorn

from bson import ObjectId
from fastapi import Body, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from thefuzz import process

from .middleware import EnrichedLoggingMiddleware
from .models.critique import Critique
from .models.emission import Emission
from .models.episode import Episode
from .services import pgx_service
from .services.annas_archive_url_service import AnnasArchiveUrlService
from .services.avis_critiques_generation_service import (
    avis_critiques_generation_service,
)
from .services.avis_extraction_service import cle_titre_cite
from .services.babelio_cache_service import BabelioCacheService
from .services.babelio_migration_service import BabelioMigrationService
from .services.babelio_service import (
    BABELIO_ANONYMOUS_COOKIE_WARNING,
    BABELIO_NON_FIREFOX_WARNING,
    CIRCUIT_REASON_CAPTCHA,
    PRECHECK_PROBE_TIMEOUT_SEC,
    PROBE_TIMEOUT_SEC,
    babelio_service,
    is_anonymous_cookie,
    normalize_cookie_header,
)
from .services.books_extraction_service import books_extraction_service
from .services.calibre_matching_service import CalibreMatchingService
from .services.calibre_service import calibre_service
from .services.collections_management_service import collections_management_service
from .services.critiques_extraction_service import critiques_extraction_service
from .services.dashboard_stats_cache_service import dashboard_stats_cache_service
from .services.duplicate_books_service import DuplicateBooksService
from .services.fixture_updater import FixtureUpdaterService
from .services.livres_auteurs_cache_service import livres_auteurs_cache_service
from .services.manual_episode_service import manual_episode_service
from .services.mongodb_service import mongodb_service
from .services.orphaned_avis_service import OrphanedAvisService
from .services.pap_remises_service import pap_remises_service
from .services.passages_service import correction_passages, passages_service
from .services.radiofrance_service import RadioFranceService
from .services.recommendation_service import RecommendationService
from .services.rss_sync_service import rss_sync_service
from .settings import settings


# Service de matching MongoDB-Calibre (Issue #199)
calibre_matching_service = CalibreMatchingService(
    calibre_service,
    mongodb_service,
    virtual_library_tag=settings.calibre_virtual_library_tag,
)

# Service de recommandations par collaborative filtering (Issue #222)
recommendation_service = RecommendationService(
    calibre_service,
    mongodb_service,
)
from .services.stats_service import stats_service
from .utils.build_info import get_build_info, get_changelog
from .utils.livres_ecartes import is_titre_ecarte
from .utils.memory_guard import memory_guard
from .utils.pannes import DonneesIndisponiblesError
from .utils.port_discovery import PortDiscovery
from .utils.text_utils import normalize_for_matching


# Build info cached au démarrage (Issue #205)
_build_info = get_build_info()
_changelog = get_changelog()

logger = logging.getLogger(__name__)


class BabelioVerificationRequest(BaseModel):
    """Modèle pour les requêtes de vérification Babelio."""

    type: str  # "author", "book", ou "publisher"
    name: str | None = None  # Pour author ou publisher
    title: str | None = None  # Pour book
    author: str | None = None  # Auteur du livre (optionnel pour book)


class FuzzySearchRequest(BaseModel):
    """Modèle pour les requêtes de recherche fuzzy dans les épisodes."""

    episode_id: str
    query_title: str
    query_author: str | None = None


class CapturedCall(BaseModel):
    """Modèle pour un appel API capturé."""

    service: str  # 'babelioService' | 'fuzzySearchService'
    method: str  # 'verifyAuthor' | 'verifyBook' | 'searchEpisode'
    input: dict[str, Any]
    output: dict[str, Any]
    timestamp: int


class BookValidationResult(BaseModel):
    """Modèle pour un livre avec résultat de validation du frontend."""

    auteur: str
    titre: str
    editeur: str
    programme: bool
    validation_status: (
        str  # 'verified' | 'suggestion' | 'not_found' | 'error' | 'blocked_403'
    )
    suggested_author: str | None = None
    suggested_title: str | None = None
    # Issue #85: Champs d'enrichissement Babelio automatique
    babelio_url: str | None = None
    babelio_publisher: str | None = None


class ValidationResultsRequest(BaseModel):
    """Modèle pour recevoir les résultats de validation du frontend."""

    episode_oid: str
    avis_critique_id: str
    books: list[BookValidationResult]


class FixtureUpdateRequest(BaseModel):
    """Modèle pour les requêtes de mise à jour de fixtures."""

    calls: list[CapturedCall]


# Nouveaux modèles pour l'Issue #66 - Gestion des collections auteurs/livres
class ValidateSuggestionRequest(BaseModel):
    """Modèle pour la validation d'une suggestion."""

    cache_id: str | None = None
    episode_oid: str
    avis_critique_id: str
    auteur: str
    titre: str
    editeur: str | None = None
    user_validated_author: str
    user_validated_title: str
    user_validated_publisher: str | None = None
    babelio_publisher: str | None = None  # Issue #85: Enrichissement Babelio
    babelio_url: str | None = None  # Issue #85: URL Babelio du livre
    # Livre tel qu'il est dans le résumé : titre de l'entrée de cache créée pour
    # un livre qui n'en a pas encore (Issue #451)
    titre_resume: str | None = None
    auteur_resume: str | None = None
    programme: bool | None = None


class RouvrirLivreRequest(BaseModel):
    """Livre déjà traité à rouvrir pour le corriger."""

    cache_id: str


class AutoProcessVerifiedRequest(BaseModel):
    """Modèle pour cibler un livre précis lors de l'auto-processing (Issue #282)."""

    cache_id: str | None = None


class AddManualBookRequest(BaseModel):
    """Modèle pour l'ajout manuel d'un livre."""

    id: str
    user_entered_author: str
    user_entered_title: str
    user_entered_publisher: str | None = None


# Modèles pour la génération d'avis critiques (Issue #171)
class GenerateAvisCritiquesRequest(BaseModel):
    """Modèle pour la génération d'avis critiques."""

    episode_id: str


class GenerateAvisCritiquesResponse(BaseModel):
    """Modèle pour la réponse de génération d'avis critiques."""

    success: bool
    summary: str
    summary_phase1: str
    metadata: dict[str, Any]
    corrections_applied: list[dict[str, Any]]
    warnings: list[str]


class SaveAvisCritiquesRequest(BaseModel):
    """Modèle pour la sauvegarde d'avis critiques."""

    episode_id: str
    summary: str
    summary_phase1: str
    metadata: dict[str, Any]


# Nouveaux modèles pour la migration Babelio (Issue #124)
class AcceptSuggestionRequest(BaseModel):
    """Modèle pour accepter une suggestion Babelio."""

    livre_id: str
    babelio_url: str
    babelio_author_url: str | None = None
    corrected_title: str | None = None


class MarkNotFoundRequest(BaseModel):
    """Modèle pour marquer un livre ou auteur comme non trouvé sur Babelio."""

    item_id: str
    reason: str
    item_type: str = "livre"  # "livre" ou "auteur"


class CorrectTitleRequest(BaseModel):
    """Modèle pour corriger le titre d'un livre."""

    livre_id: str
    new_title: str


class RetryWithTitleRequest(BaseModel):
    """Modèle pour réessayer une recherche avec un nouveau titre."""

    livre_id: str
    new_title: str
    author: str | None = None


class UpdateFromBabelioUrlRequest(BaseModel):
    """Modèle pour mettre à jour depuis une URL Babelio manuelle."""

    item_id: str
    babelio_url: str
    item_type: str = "livre"  # "livre" ou "auteur"


class ExtractFromBabelioUrlRequest(BaseModel):
    """Modèle pour extraire les données depuis une URL Babelio (Issue #159)."""

    babelio_url: str


class SaveCoverUrlRequest(BaseModel):
    """Modèle pour sauvegarder l'URL de couverture d'un livre (Issue #238)."""

    livre_id: str
    url_cover: str


class TriggerRssSyncRequest(BaseModel):
    """Modèle pour déclencher une synchronisation RSS (Issue #295)."""

    trigger: str = "api"  # "manual" (bouton UI) | "api" (appel externe n8n)


class AddEpisodeFromRadiofrancePageRequest(BaseModel):
    """Ajout manuel d'une émission depuis sa page radiofrance.fr (Issue #334)."""

    url: str


class IntegrerRemisePapRequest(BaseModel):
    """Intégration d'une remise pap : son identifiant est une URL, d'où le corps."""

    remise_id: str


class TriggerPgxTranscriptionRequest(BaseModel):
    """Modèle pour déclencher la transcription PGX (Issue #309)."""

    trigger: str = "manual"  # "manual" (bouton UI) | "api" (n8n/Automatisch)


# Instance par défaut réutilisée comme valeur par défaut du paramètre body de
# start_pgx_transcription() — évite l'appel de fonction dans les arguments
# par défaut (ruff B008), tout en gardant le body FastAPI optionnel (piège
# décrit dans la docstring de la route : Issue #309).
_default_trigger_pgx_transcription_request = TriggerPgxTranscriptionRequest()


class ExtractCoverUrlRequest(BaseModel):
    """Modèle pour extraire l'URL de couverture depuis une page Babelio (Issue #238)."""

    babelio_url: str
    expected_title: str | None = None


def _babelio_blocked_response(error: Exception) -> JSONResponse | None:
    """Réponse 403 si l'erreur est un blocage Babelio, sinon None.

    Un blocage (403 Babelio, cookie périmé, circuit breaker ouvert) n'est pas une
    panne serveur : le frontend doit inviter à coller un cookie frais. Comparaison
    par nom de classe : le module babelio_service peut être chargé en deux copies
    (imports `src.` legacy dans les tests), cf. CLAUDE.md. Le MRO couvre les
    sous-classes (BabelioCookieExpiredError).
    """
    if not any(cls.__name__ == "BabelioBlockedError" for cls in type(error).__mro__):
        return None
    return JSONResponse(
        status_code=403, content={"status": "blocked", "message": str(error)}
    )


class SaveCoverMismatchRequest(BaseModel):
    """Modèle pour sauvegarder ou effacer un cas mismatch de couverture (Issue #238)."""

    livre_id: str
    page_title: str = ""  # Titre affiché sur la mauvaise page Babelio (vide pour clear)
    cover_url_found: str | None = (
        None  # URL cover trouvée sur la page (proposée à l'utilisateur)
    )


class MergeDuplicateGroupRequest(BaseModel):
    """Modèle pour fusionner un groupe de doublons (Issue #178)."""

    url_babelio: str
    book_ids: list[str]


class MergeBatchRequest(BaseModel):
    """Modèle pour fusionner en batch avec skip list (Issue #178)."""

    skip_list: list[str] = []


class MergeDuplicateAuthorsRequest(BaseModel):
    """Modèle pour fusionner un groupe d'auteurs en doublon (Issue #178)."""

    url_babelio: str
    auteur_ids: list[str]


class EcarterLivreRequest(BaseModel):
    """Titre du résumé à écarter : il ne produira ni avis ni livre (Issue #380)."""

    titre: str
    auteur: str = ""


class EcarterLivreEpisodeRequest(EcarterLivreRequest):
    """Titre à écarter depuis la validation Babelio, désigné par son épisode."""

    episode_oid: str


class MergeCritiquesRequest(BaseModel):
    """Modèle pour fusionner deux critiques en doublon (Issue #227)."""

    source_id: str
    target_id: str
    target_nom: str


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Gestion du cycle de vie de l'application."""
    try:
        # Afficher les informations de démarrage (Issue #136)
        from .utils.startup_logging import log_startup_info

        log_startup_info()

        # Démarrage
        if not mongodb_service.connect():
            raise Exception("Impossible de se connecter à MongoDB")
        print("Connexion MongoDB établie")

        # `livres` : MongoDB refuse un ObjectId dans ses listes de chaînes (#535)
        try:
            mongodb_service.poser_validateur_livres()
        except Exception as e:
            print(f"Validateur de schéma de livres non posé : {e}")

        # Clé d'écoute de lmelp-mobile : créée au premier démarrage (ADR 0003)
        try:
            from .services.cle_ecoute_service import cle_ecoute_service

            cle_ecoute_service.assurer()
        except Exception as e:
            print(f"Clé d'écoute non créée au démarrage : {e}")

        # Attach a persistent disk cache for Babelio lookups so restarts benefit
        try:
            cache_enabled = os.environ.get("BABELIO_CACHE_ENABLED", "1").lower() in (
                "1",
                "true",
                "yes",
            )

            if cache_enabled:
                from .settings import settings as app_settings

                cache_dir = app_settings.babelio_cache_dir
                ttl_days = app_settings.babelio_cache_day
                babelio_service.cache_service = BabelioCacheService(
                    cache_dir=cache_dir, ttl_hours=ttl_days * 24
                )
                print(f"Babelio disk cache attached at {cache_dir} (TTL={ttl_days}d)")
            else:
                print("Babelio disk cache disabled via BABELIO_CACHE_ENABLED")
        except Exception as e:
            print(f"Unable to attach Babelio disk cache: {e}")

        yield

    except Exception as e:
        print(f"Erreur dans le cycle de vie: {e}")
        raise
    finally:
        # Arrêt garanti même en cas d'erreur
        try:
            mongodb_service.disconnect()
            print("Connexion MongoDB fermée")
        except Exception as e:
            print(f"Erreur lors de la fermeture: {e}")


app = FastAPI(
    title="lmelp",
    description="Interface de gestion pour la base de données du Masque et la Plume",
    version=_build_info.get("commit_short", "0.1.0"),
    lifespan=lifespan,
)

# Initialize migration service (Issue #124)
babelio_migration_service = BabelioMigrationService(
    mongodb_service=mongodb_service,
    babelio_service=babelio_service,
)

# Initialize duplicate books service (Issue #178)
duplicate_books_service = DuplicateBooksService(
    mongodb_service=mongodb_service,
    babelio_service=babelio_service,
)

# Initialize orphaned avis service (Issue #271)
orphaned_avis_service = OrphanedAvisService(mongodb_service=mongodb_service)

# Initialize Anna's Archive URL service (Issue #188)
annas_archive_url_service = AnnasArchiveUrlService(
    settings=settings,
    cache_service=BabelioCacheService(),  # Reuse existing cache pattern
)
logger.info("✅ Anna's Archive URL service initialized")

# Configure logging for enriched access logs (Issue #115)
access_logger = logging.getLogger("back_office_lmelp.access")
access_logger.setLevel(logging.INFO)
# Add console handler if not already present
if not access_logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    access_logger.addHandler(console_handler)
    access_logger.propagate = False  # Éviter la duplication avec le logger root


# Configuration CORS pour le frontend
def get_cors_configuration():
    """Retourne la configuration CORS selon l'environnement."""
    env = os.getenv("ENVIRONMENT", "development")

    if env == "development":
        # En développement, autoriser toutes les origines pour faciliter l'accès mobile
        return {
            "allow_origins": ["*"],
            "allow_credentials": False,  # Must be False when allow_origins is "*"
            "allow_methods": ["*"],
            "allow_headers": ["*"],
        }
    # En production, être restrictif
    return {
        "allow_origins": [
            "http://localhost:3000",
            "http://localhost:5173",
        ],
        "allow_credentials": True,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
    }


cors_config = get_cors_configuration()
app.add_middleware(CORSMiddleware, **cors_config)

# Add enriched logging middleware (Issue #115)
app.add_middleware(EnrichedLoggingMiddleware)


@app.get("/")
async def root() -> dict[str, str]:
    """Point d'entrée de l'API."""
    return {
        "message": "lmelp API",
        "version": _build_info.get("commit_short", "unknown"),
    }


@app.get("/api/version")
async def version() -> dict[str, Any]:
    """Information de version et de build (Issue #205)."""
    return _build_info


@app.get("/api/changelog")
async def changelog() -> list[dict[str, str]]:
    """Changelog des commits référençant des issues/PRs (Issue #205)."""
    return _changelog


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint for Docker healthchecks (Issue #115).

    This endpoint is designed for automated monitoring and Docker healthchecks.
    It returns a simple status without database connectivity check to keep
    response time minimal and avoid polluting logs.
    """
    return {"status": "ok"}


@app.get("/debug/azure-config")
async def debug_azure_config() -> dict[str, Any]:
    """Debug endpoint pour vérifier la configuration Azure OpenAI (Issue #171).

    TEMPORAIRE - À supprimer après résolution du problème.
    """
    return {
        "env_vars": {
            "AZURE_ENDPOINT": os.getenv("AZURE_ENDPOINT", "NOT_SET"),
            "AZURE_API_KEY": (
                "***" + os.getenv("AZURE_API_KEY", "NOT_SET")[-4:]
                if os.getenv("AZURE_API_KEY")
                else "NOT_SET"
            ),
            "AZURE_API_VERSION": os.getenv("AZURE_API_VERSION", "NOT_SET"),
            "AZURE_DEPLOYMENT_NAME": os.getenv("AZURE_DEPLOYMENT_NAME", "NOT_SET"),
        },
        "service_instance": {
            "azure_endpoint": avis_critiques_generation_service.azure_endpoint
            or "None",
            "api_key_set": bool(avis_critiques_generation_service.api_key),
            "api_version": avis_critiques_generation_service.api_version or "None",
            "deployment_name": avis_critiques_generation_service.deployment_name
            or "None",
            "client_initialized": avis_critiques_generation_service.client is not None,
        },
    }


@app.get("/api/episodes", response_model=list[dict[str, Any]])
async def get_episodes() -> list[dict[str, Any]]:
    """Récupère la liste de tous les épisodes."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        episodes_data = mongodb_service.get_all_episodes()
        episodes = [Episode(data).to_summary_dict() for data in episodes_data]
        return episodes
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/episodes/all", response_model=list[dict[str, Any]])
async def get_all_episodes_including_masked() -> list[dict[str, Any]]:
    """Récupère tous les épisodes y compris les masqués (Issue #107).

    Cette route est utilisée par la page de gestion des épisodes masqués.
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        episodes_data = mongodb_service.get_all_episodes(include_masked=True)
        episodes = [Episode(data).to_summary_dict() for data in episodes_data]
        return episodes
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/episodes/{episode_id}", response_model=dict[str, Any])
async def get_episode(episode_id: str) -> dict[str, Any]:
    """Récupère un épisode par son ID."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        episode_data = mongodb_service.get_episode_by_id(episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        episode = Episode(episode_data)
        return episode.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.delete("/api/episodes/{episode_id}", response_model=dict[str, Any])
async def delete_episode(episode_id: str) -> dict[str, Any]:
    """Supprime un épisode et toutes ses données associées.

    Effectue une suppression en cascade :
    - Supprime les avis critiques liés
    - Retire les références de l'épisode des livres
    - Supprime l'épisode lui-même
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Tenter de supprimer l'épisode
        success = mongodb_service.delete_episode(episode_id)

        if not success:
            raise HTTPException(status_code=404, detail="Episode not found")

        return {
            "success": True,
            "episode_id": episode_id,
            "message": f"Episode {episode_id} deleted successfully",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.put("/api/episodes/{episode_id}")
async def update_episode_description(
    episode_id: str, request: Request
) -> dict[str, str]:
    """Met à jour la description corrigée d'un épisode."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Lire le body de la requête (text/plain)
        description_corrigee = (await request.body()).decode("utf-8")

        # Vérifier que l'épisode existe
        episode_data = mongodb_service.get_episode_by_id(episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        # Mettre à jour la description avec la nouvelle logique
        success = mongodb_service.update_episode_description_new(
            episode_id, description_corrigee
        )
        if not success:
            raise HTTPException(status_code=400, detail="Échec de la mise à jour")

        return {"message": "Description mise à jour avec succès"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.put("/api/episodes/{episode_id}/title")
async def update_episode_title(episode_id: str, request: Request) -> dict[str, str]:
    """Met à jour le titre corrigé d'un épisode."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Lire le body de la requête (text/plain)
        titre_corrige = (await request.body()).decode("utf-8")

        # Vérifier que l'épisode existe
        episode_data = mongodb_service.get_episode_by_id(episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        # Mettre à jour le titre avec la nouvelle logique
        success = mongodb_service.update_episode_title_new(episode_id, titre_corrige)
        if not success:
            raise HTTPException(status_code=400, detail="Échec de la mise à jour")

        return {"message": "Titre mis à jour avec succès"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/episodes/{episode_id}/fetch-page-url")
async def fetch_episode_page_url(episode_id: str) -> dict[str, Any]:
    """Fetch l'URL de la page RadioFrance pour un épisode et la persiste en DB.

    Utilise RadioFranceService pour scraper RadioFrance et trouver l'URL de la page
    de l'épisode à partir de son titre. L'URL trouvée est ensuite persistée dans le
    champ episode_page_url de l'épisode.

    Args:
        episode_id: ID de l'épisode

    Returns:
        Dict avec episode_id, episode_page_url, et success

    Raises:
        404: Si l'épisode n'existe pas en DB ou si l'URL n'est pas trouvée sur RadioFrance
        500: En cas d'erreur serveur
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Vérifier que l'épisode existe
        episode_data = mongodb_service.get_episode_by_id(episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        # Récupérer le titre de l'épisode
        episode_title = episode_data.get("titre", "")
        if not episode_title:
            raise HTTPException(status_code=400, detail="L'épisode n'a pas de titre")

        # Récupérer la date de l'épisode
        # CRITIQUE: MongoDB retourne datetime.datetime, PAS une chaîne ISO
        # Convertir en YYYY-MM-DD pour RadioFranceService
        episode_date_raw = episode_data.get("date", None)
        episode_date = None
        if episode_date_raw:
            # MongoDB retourne datetime.datetime → convertir en "YYYY-MM-DD"
            if isinstance(episode_date_raw, datetime):
                episode_date = episode_date_raw.strftime("%Y-%m-%d")
            else:
                # Fallback si string (ne devrait pas arriver avec vraie DB)
                date_str = str(episode_date_raw)
                episode_date = date_str.split("T")[0].split(" ")[0]

        # Récupérer la durée de l'épisode pour filtrer les clips courts de RadioFrance
        # (ex: clip 9 min "Aqua de Gaspard Koenig" vs émission complète 47 min)
        episode_duree = episode_data.get("duree")  # en secondes
        min_duration_seconds = None
        if episode_duree and isinstance(episode_duree, int) and episode_duree > 0:
            # Utiliser 50% de la durée connue comme seuil minimum
            # Les clips de livres sont toujours < 15 min, les émissions complètes > 40 min
            min_duration_seconds = episode_duree // 2

        # Chercher l'URL de la page sur RadioFrance
        radiofrance_service = RadioFranceService()
        episode_page_url = await radiofrance_service.search_episode_page_url(
            episode_title, episode_date, min_duration_seconds=min_duration_seconds
        )

        if not episode_page_url:
            raise HTTPException(
                status_code=404,
                detail=f"URL de la page non trouvée sur RadioFrance pour: {episode_title[:50]}...",
            )

        # Persister l'URL en base de données
        success = mongodb_service.update_episode(
            episode_id, {"episode_page_url": episode_page_url}
        )

        if not success:
            raise HTTPException(
                status_code=500, detail="Échec de la mise à jour de l'épisode en base"
            )

        return {
            "episode_id": episode_id,
            "episode_page_url": episode_page_url,
            "success": True,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.patch("/api/episodes/{episode_id}/masked")
async def update_episode_masked(episode_id: str, request: Request) -> dict[str, Any]:
    """Met à jour le statut masked d'un épisode (Issue #107).

    Args:
        episode_id: ID de l'épisode
        request: Corps de la requête contenant {"masked": true/false}

    Returns:
        Dict avec message de succès
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Lire le body de la requête
        body = await request.json()
        masked = body.get("masked")

        if masked is None:
            raise HTTPException(status_code=400, detail="Le champ 'masked' est requis")

        if not isinstance(masked, bool):
            raise HTTPException(
                status_code=400, detail="Le champ 'masked' doit être un booléen"
            )

        # Vérifier que l'épisode existe
        episode_data = mongodb_service.get_episode_by_id(episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        # Mettre à jour le statut
        success = mongodb_service.update_episode_masked_status(episode_id, masked)
        if not success:
            raise HTTPException(status_code=400, detail="Échec de la mise à jour")

        action = "masqué" if masked else "rendu visible"
        return {"message": f"Épisode {action} avec succès"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/statistics", response_model=dict[str, Any])
async def get_statistics() -> dict[str, Any]:
    """Récupère les statistiques de l'application."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        stats_data = mongodb_service.get_statistics()

        # Transformer les clés pour correspondre au format frontend
        return {
            "totalEpisodes": stats_data["total_episodes"],
            "maskedEpisodes": stats_data["masked_episodes_count"],
            "episodesWithCorrectedTitles": stats_data["episodes_with_corrected_titles"],
            "episodesWithCorrectedDescriptions": stats_data[
                "episodes_with_corrected_descriptions"
            ],
            "criticalReviews": stats_data["critical_reviews_count"],
            "lastUpdateDate": stats_data["last_update_date"],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# ========== ENDPOINTS CALIBRE ==========


@app.get("/api/calibre/status")
async def get_calibre_status() -> dict[str, Any]:
    """Récupère le statut de l'intégration Calibre."""
    try:
        status = calibre_service.get_status()
        return status.model_dump()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/calibre/books")
def get_calibre_books(
    limit: int = 50,
    offset: int = 0,
    read_filter: bool | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    """Récupère la liste des livres Calibre.

    Synchrone : FastAPI l'exécute dans son threadpool, la lecture SQLite et le
    matching MongoDB ne bloquent pas la boucle asyncio (Issue #328).
    """
    try:
        books_list = calibre_service.get_books(
            limit=limit, offset=offset, read_filter=read_filter, search=search
        )
        mongo_ids_by_calibre_id = (
            calibre_matching_service.get_calibre_id_to_mongo_livre_id_map()
        )
        for book in books_list.books:
            book.mongo_livre_id = mongo_ids_by_calibre_id.get(book.id)
        return books_list.model_dump()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/calibre/matching", response_model=None)
async def get_calibre_matching() -> dict[str, Any] | JSONResponse:
    """Retourne les résultats du matching MongoDB-Calibre.

    Matching à 3 niveaux : exact, containment, author_validated.
    Issue #199.
    """
    try:
        matches = calibre_matching_service.match_all()
        # Compute statistics
        exact = sum(1 for m in matches if m["match_type"] == "exact")
        containment = sum(1 for m in matches if m["match_type"] == "containment")
        author_validated = sum(
            1 for m in matches if m["match_type"] == "author_validated"
        )
        return {
            "matches": matches,
            "statistics": {
                "total_matches": len(matches),
                "exact_matches": exact,
                "containment_matches": containment,
                "author_validated_matches": author_validated,
            },
        }
    except Exception as e:
        logger.error(f"Error getting calibre matching: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/calibre/ecarts", response_model=None)
def get_calibre_ecarts() -> dict[str, Any] | JSONResponse:
    """Retourne les écarts Calibre : auteurs, titres, tags lmelp_ manquants.

    Chaque écart est typé et porte une clé stable. Synchrone : exécuté dans le
    threadpool (lecture SQLite + MongoDB). Issues #199, #511.
    """
    try:
        return calibre_matching_service.get_ecarts()
    except Exception as e:
        logger.error(f"Error getting calibre ecarts: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


class CalibreEcartCle(BaseModel):
    """Clé stable d'un écart Calibre (voir `get_ecarts`)."""

    cle: str


@app.post("/api/calibre/ecarts/ignorer", response_model=None)
def ignorer_calibre_ecart(body: CalibreEcartCle) -> dict[str, str] | JSONResponse:
    """Ignore un écart Calibre précis (idempotent). 404 si cet écart n'existe pas."""
    try:
        if not calibre_matching_service.ignorer_ecart(body.cle):
            return JSONResponse(status_code=404, content={"error": "Écart inconnu"})
        # Pas d'invalidation du cache du matching : les ignores sont relus à chaque
        # appel de get_ecarts() et ne changent pas les associations.
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error ignoring calibre ecart: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/calibre/ecarts/ne-plus-ignorer", response_model=None)
def ne_plus_ignorer_calibre_ecart(
    body: CalibreEcartCle,
) -> dict[str, str] | JSONResponse:
    """Annule l'ignore d'un écart Calibre (idempotent)."""
    try:
        calibre_matching_service.ne_plus_ignorer_ecart(body.cle)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error un-ignoring calibre ecart: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


class AssociationRefuseeRequest(BaseModel):
    """Paire (livre Calibre, livre de la base) dont l'association est refusée."""

    calibre_id: int
    mongo_livre_id: str


def _valider_livre_id(mongo_livre_id: str) -> None:
    if not ObjectId.is_valid(mongo_livre_id):
        raise HTTPException(status_code=400, detail="Identifiant de livre invalide")


@app.post("/api/calibre/associations-refusees", response_model=None)
def refuser_association_calibre(
    request: AssociationRefuseeRequest,
) -> dict[str, str] | JSONResponse:
    """Refuse une association Calibre (idempotent). Issue #513."""
    _valider_livre_id(request.mongo_livre_id)
    try:
        calibre_matching_service.refuser_association(
            request.calibre_id, request.mongo_livre_id
        )
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error refusing calibre association: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.delete("/api/calibre/associations-refusees", response_model=None)
def annuler_refus_association_calibre(
    calibre_id: int, mongo_livre_id: str
) -> dict[str, str] | JSONResponse:
    """Annule le refus d'une association Calibre (idempotent). Issue #513."""
    _valider_livre_id(mongo_livre_id)
    try:
        calibre_matching_service.annuler_refus_association(calibre_id, mongo_livre_id)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error cancelling calibre association refusal: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/calibre/cache/invalidate", response_model=None)
async def invalidate_calibre_cache() -> dict[str, str] | JSONResponse:
    """Invalide le cache du matching Calibre.

    Appelé après une correction dans Calibre pour forcer le rechargement.
    Issue #199.
    """
    try:
        calibre_matching_service.invalidate_cache()
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error invalidating calibre cache: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/calibre/books/{book_id}")
async def get_calibre_book(book_id: int) -> dict[str, Any]:
    """Récupère les détails d'un livre Calibre."""
    try:
        book = calibre_service.get_book(book_id)
        if book is None:
            raise HTTPException(status_code=404, detail=f"Livre {book_id} non trouvé")
        return book.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/calibre/authors")
async def get_calibre_authors(
    limit: int = 100, offset: int = 0
) -> list[dict[str, Any]]:
    """Récupère la liste des auteurs Calibre."""
    try:
        authors = calibre_service.get_authors(limit=limit, offset=offset)
        return [author.model_dump() for author in authors]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/calibre/statistics")
async def get_calibre_statistics() -> dict[str, Any]:
    """Récupère les statistiques de la bibliothèque Calibre."""
    try:
        stats = calibre_service.get_statistics()
        return stats.model_dump()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/calibre/onkindle", response_model=None)
async def get_onkindle_books() -> dict[str, Any] | JSONResponse:
    """Retourne les livres Calibre tagués 'onkindle', enrichis avec les données MongoDB.

    Returns:
        Dict avec 'books' (liste) et 'total' (int)

    Raises:
        503: Si Calibre n'est pas disponible
    """
    if not calibre_service.is_available():
        return JSONResponse(
            status_code=503,
            content={"error": "Calibre non disponible"},
        )

    try:
        books = calibre_matching_service.get_onkindle_books()
        return {"books": books, "total": len(books)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/livres-auteurs", response_model=list[dict[str, Any]])
async def get_livres_auteurs(
    episode_oid: str, limit: int | None = None
) -> list[dict[str, Any]]:
    """Récupère la liste des livres/auteurs extraits des avis critiques via parsing des tableaux markdown (format simplifié : auteur/titre/éditeur).

    Sans cache pour l'épisode, les livres sont extraits du résumé, sans jamais
    interroger Babelio : seule la validation Babelio, livre par livre depuis la
    page (« Valider avec Babelio »), le fait.
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Validation de episode_oid
    if not episode_oid or not episode_oid.strip():
        raise HTTPException(
            status_code=422, detail="episode_oid is required and cannot be empty"
        )

    # Validation du format episode_oid (ObjectId MongoDB : 24 caractères hexadécimaux)
    if len(episode_oid) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in episode_oid
    ):
        raise HTTPException(
            status_code=422,
            detail="episode_oid must be a valid MongoDB ObjectId (24 hex characters)",
        )

    try:
        # Récupérer seulement les avis critiques de cet épisode (episode_oid obligatoire)
        avis_critiques = mongodb_service.get_critical_reviews_by_episode_oid(
            episode_oid
        )

        if not avis_critiques:
            return []

        # Phase 1: Vérifier le cache global pour cet episode_oid
        cached_books = livres_auteurs_cache_service.get_books_by_episode_oid(
            episode_oid
        )

        # Utiliser les données du cache ou initialiser une liste vide
        all_books = cached_books or []

        # Phase 1.5: Ramasse-miettes automatique pour livres mongo non corrigés (Issue #67 - Phase 2)
        try:
            cleanup_stats = collections_management_service.cleanup_uncorrected_summaries_for_episode(
                episode_oid
            )
            # Logger les stats pour suivre la progression du cleanup global
            if cleanup_stats["corrected"] > 0:
                print(
                    f"🧹 Cleanup épisode {episode_oid}: {cleanup_stats['corrected']} summaries corrigés"
                )
        except Exception as cleanup_error:
            # Ne pas bloquer l'affichage en cas d'erreur de cleanup
            print(f"⚠️ Erreur cleanup épisode {episode_oid}: {cleanup_error}")

        # Phase 2: Extraction si cache miss global
        if not cached_books:
            try:
                extracted_books = (
                    await books_extraction_service.extract_books_from_reviews(
                        avis_critiques
                    )
                )
                all_books.extend(extracted_books)

            except Exception as extraction_error:
                print(f"⚠️ Erreur extraction: {extraction_error}")
                # En cas d'erreur d'extraction, continuer avec les données du cache uniquement
        else:
            # Cache partiel (ex: rafraîchissement qui garde les livres en base) :
            # les livres du résumé sans entrée de cache reviennent sans statut.
            try:
                all_books.extend(
                    books_extraction_service.books_missing_from_partial_cache(
                        avis_critiques, cached_books
                    )
                )
            except Exception as completion_error:
                print(f"⚠️ Erreur complétion du cache: {completion_error}")

        # Pas de filtrage - afficher tous les livres (système unifié)
        books_for_frontend = all_books

        # Formater pour l'affichage simplifié
        formatted_books = books_extraction_service.format_books_for_simplified_display(
            books_for_frontend
        )

        return formatted_books

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


async def get_livres_from_collections(episode_oid: str) -> list[dict[str, Any]]:
    """Get books for episode from authoritative livres/auteurs collections.

    Uses livresauteurs_cache as intermediary to find which books have been
    validated and moved to livres/auteurs collections (status="mongo").
    Then fetches actual data from those authoritative collections.

    Args:
        episode_oid: Episode identifier (String type, 24 hex characters)

    Returns:
        List of books with author info from livres/auteurs collections

    Raises:
        HTTPException: If episode_oid format is invalid
    """
    from bson import ObjectId

    # Validation de episode_oid
    if not episode_oid or not episode_oid.strip():
        raise HTTPException(
            status_code=422, detail="episode_oid is required and cannot be empty"
        )

    # Validation du format episode_oid (ObjectId MongoDB : 24 caractères hexadécimaux)
    if len(episode_oid) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in episode_oid
    ):
        raise HTTPException(
            status_code=422,
            detail="episode_oid must be a valid MongoDB ObjectId (24 hex characters)",
        )

    # Step 1: Get validated cache entries that link to livres/auteurs
    # Only get entries with status="mongo" (already moved to collections)
    cache_collection = mongodb_service.get_collection("livresauteurs_cache")
    validated_cache = list(
        cache_collection.find(
            {
                "episode_oid": episode_oid,
                "status": "mongo",
                "book_id": {"$exists": True},
                "author_id": {"$exists": True},
            }
        )
    )

    if not validated_cache:
        return []

    # Step 2: Extract unique book_ids
    livre_ids = [ObjectId(cache["book_id"]) for cache in validated_cache]

    # Step 3: Query livres collection for actual book data
    livres_dict = {}
    if mongodb_service.livres_collection is not None:
        for livre in mongodb_service.livres_collection.find(
            {"_id": {"$in": livre_ids}}
        ):
            livres_dict[livre["_id"]] = livre
        mongodb_service.fill_editeur_names(livres_dict.values())

    # Step 4: Query auteurs collection for author data
    auteur_ids = [
        livre.get("auteur_id")
        for livre in livres_dict.values()
        if livre.get("auteur_id")
    ]
    auteurs_dict = {}
    if mongodb_service.auteurs_collection is not None:
        for auteur in mongodb_service.auteurs_collection.find(
            {"_id": {"$in": auteur_ids}}
        ):
            auteurs_dict[auteur["_id"]] = auteur

    # Step 5: Build response using data from livres/auteurs (not cache!)
    books = []
    for livre_id in livre_ids:
        if livre_id not in livres_dict:
            continue  # Skip if livre not found

        livre = livres_dict[livre_id]
        auteur = auteurs_dict.get(livre.get("auteur_id"))

        books.append(
            {
                "_id": str(livre["_id"]),
                "livre_id": str(livre["_id"]),
                "titre": livre.get("titre", ""),  # From livres collection
                "auteur": auteur.get("nom", "")
                if auteur
                else "",  # From auteurs collection
                "auteur_id": str(livre.get("auteur_id", "")),
                "editeur": livre.get("editeur", ""),  # From livres collection
                "url_babelio": livre.get("url_babelio", ""),  # From livres collection
            }
        )

    return books


@app.get("/api/episodes-with-reviews", response_model=list[dict[str, Any]])
async def get_episodes_with_reviews() -> list[dict[str, Any]]:
    """Récupère la liste des épisodes qui ont des avis critiques associés."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Récupérer tous les avis critiques pour obtenir les episode_oid uniques
        avis_critiques = mongodb_service.get_all_critical_reviews()

        # Extraire les episode_oid uniques
        unique_episode_oids = list(
            {avis["episode_oid"] for avis in avis_critiques if avis.get("episode_oid")}
        )

        # Lectures groupées : une requête par collection, pas une par épisode
        # (le N+1 cumulait des centaines d'allers-retours réseau vers MongoDB)
        episodes_by_id = mongodb_service.get_episodes_by_ids(unique_episode_oids)
        cached_books_by_episode = (
            livres_auteurs_cache_service.get_books_by_episode_oids(unique_episode_oids)
        )

        # Récupérer les détails des épisodes correspondants avec avis_critique_id
        episodes_with_reviews = []
        for episode_oid in unique_episode_oids:
            episode_data = episodes_by_id.get(episode_oid)
            if episode_data:
                episode = Episode(episode_data)

                # Issue #107: Filtrer les épisodes masqués
                if episode.masked:
                    continue

                episode_dict = episode.to_summary_dict()

                # Ajouter l'avis_critique_id correspondant à cet épisode
                avis_critique = next(
                    (
                        avis
                        for avis in avis_critiques
                        if avis["episode_oid"] == episode_oid
                    ),
                    None,
                )
                if avis_critique:
                    episode_dict["avis_critique_id"] = str(avis_critique["_id"])

                # Ajouter le flag has_cached_books pour indiquer si l'épisode a déjà été affiché
                # (présence de livres dans livresauteurs_cache)
                cached_books = cached_books_by_episode.get(episode_oid, [])
                episode_dict["has_cached_books"] = len(cached_books) > 0

                # Ajouter le flag has_incomplete_books pour identifier les épisodes avec livres non validés
                # (au moins un livre avec status != 'mongo', ou un livre du résumé
                # sans entrée de cache, que Livres et Auteurs affiche non traité)
                has_incomplete = any(
                    book.get("status") != "mongo" for book in cached_books
                )
                if cached_books and not has_incomplete and avis_critique:
                    try:
                        has_incomplete = bool(
                            books_extraction_service.books_missing_from_partial_cache(
                                [avis_critique], cached_books
                            )
                        )
                    except Exception as completion_error:
                        print(
                            f"⚠️ Livres du résumé hors cache ({episode_oid}): "
                            f"{completion_error}"
                        )
                episode_dict["has_incomplete_books"] = has_incomplete

                episodes_with_reviews.append(episode_dict)

        # Trier par date décroissante
        episodes_with_reviews.sort(key=lambda x: x.get("date", ""), reverse=True)

        return episodes_with_reviews

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# ========== EMISSIONS ENDPOINTS (Issue #154) ==========


def _calculate_emission_badge_status(
    emission_id: str, episode_id: str, mongodb_service: Any
) -> str:
    """
    Calcule le statut du badge (pastille) d'une émission.

    Logique :
    - "perfect" (🟢) : avis extraits, # livres mongo == # livres summary,
                       tous matchés, toutes notes présentes
    - "count_mismatch" (🔴) : avis extraits, # livres mongo != # livres summary
                              OU au moins une note manquante
    - "unmatched" (🟡) : avis extraits, comptes égaux, toutes notes présentes,
                         mais ≥ 1 livre non matché
    - "no_avis" (⚪) : avis pas encore extraits

    Args:
        emission_id: ID de l'émission
        episode_id: ID de l'épisode
        mongodb_service: Service MongoDB

    Returns:
        Statut du badge ("perfect", "count_mismatch", "unmatched", "no_avis")
    """
    if mongodb_service.avis_collection is None:
        return "no_avis"

    # Récupérer les stats de matching (comme dans /api/avis/by-emission)
    avis_list = list(
        mongodb_service.avis_collection.find({"emission_oid": emission_id})
    )
    if not avis_list:
        return "no_avis"

    # Compter livres MongoDB pour cet épisode
    livres_mongo_count = 0
    if mongodb_service.livres_collection is not None:
        livres_mongo_count = mongodb_service.livres_collection.count_documents(
            {"episodes": str(episode_id)}
        )

    return _badge_status_from_avis(avis_list, livres_mongo_count)


def _badge_status_from_avis(
    avis_list: list[dict[str, Any]], livres_mongo_count: int
) -> str:
    """Statut du badge d'une émission à partir de ses avis et du nombre de livres
    MongoDB de son épisode (calcul pur, sans requête : voir
    `_calculate_emission_badge_status` pour la version qui lit la base).
    """
    # Si pas d'avis extraits
    if not avis_list:
        return "no_avis"

    # Compter livres uniques par titre (dans le summary)
    unique_titles: set[str] = set()
    unmatched_count = 0
    missing_notes_count = 0

    for avis in avis_list:
        titre = avis.get("livre_titre_extrait", "")
        if titre:
            unique_titles.add(cle_titre_cite(titre))
            # Compter les non matchés
            if avis.get("livre_oid") is None:
                unmatched_count += 1
            # Compter les notes manquantes
            if avis.get("note") is None:
                missing_notes_count += 1

    livres_summary = len(unique_titles)

    # Déterminer le statut
    # 🔴 Écart de comptage OU au moins une note manquante
    if livres_summary != livres_mongo_count or missing_notes_count > 0:
        return "count_mismatch"

    # 🟡 Comptes égaux mais au moins un livre non matché (et toutes notes présentes)
    if unmatched_count > 0:
        return "unmatched"

    # 🟢 Parfait : comptes égaux, tous matchés, toutes notes présentes
    return "perfect"


def _badge_inputs_for_emissions(
    emissions: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    """Lit en deux requêtes ce que `_calculate_emission_badge_status` lit émission
    par émission : les avis de chaque émission et le nombre de livres MongoDB de
    chaque épisode.
    """
    emission_ids = [str(e["_id"]) for e in emissions]
    episode_ids = [str(e["episode_id"]) for e in emissions]

    avis_by_emission: dict[str, list[dict[str, Any]]] = {}
    if mongodb_service.avis_collection is not None and emission_ids:
        for avis in mongodb_service.avis_collection.find(
            {"emission_oid": {"$in": emission_ids}}
        ):
            avis_by_emission.setdefault(avis["emission_oid"], []).append(avis)

    livres_per_episode: dict[str, int] = {}
    if mongodb_service.livres_collection is not None and episode_ids:
        wanted = set(episode_ids)
        for livre in mongodb_service.livres_collection.find(
            {"episodes": {"$in": episode_ids}}, {"episodes": 1}
        ):
            # Un livre compte une fois par épisode, comme count_documents()
            for episode_id in set(livre.get("episodes") or []) & wanted:
                livres_per_episode[episode_id] = (
                    livres_per_episode.get(episode_id, 0) + 1
                )
    return avis_by_emission, livres_per_episode


@app.get("/api/emissions", response_model=list[dict[str, Any]])
async def get_all_emissions() -> list[dict[str, Any]]:
    """
    Récupère toutes les émissions.
    Déclenche l'auto-conversion à chaque chargement pour convertir
    les nouveaux épisodes avec avis critiques.

    Returns:
        Liste des émissions avec données enrichies (episode, avis_critique)
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Auto-conversion systématique à chaque chargement
        logger.info("Déclenchement auto-conversion des nouveaux épisodes")
        await auto_convert_episodes_to_emissions()

        # Récupérer toutes les émissions (y compris nouvellement créées)
        emissions = mongodb_service.get_all_emissions()

        # Enrichir avec données episode, avis_critique et statut badge
        # Lectures groupées : une requête par collection, pas une par émission
        episodes_by_id = mongodb_service.get_episodes_by_ids(
            [str(e["episode_id"]) for e in emissions]
        )
        avis_by_id = mongodb_service.get_avis_critiques_by_ids(
            [str(e["avis_critique_id"]) for e in emissions]
        )
        avis_by_emission, livres_per_episode = _badge_inputs_for_emissions(emissions)

        enriched_emissions = []
        for emission in emissions:
            episode_data = episodes_by_id.get(str(emission["episode_id"]))
            avis_data = avis_by_id.get(str(emission["avis_critique_id"]))

            emission_dict = Emission(emission).to_dict()
            emission_dict["episode"] = (
                Episode(episode_data).to_summary_dict() if episode_data else None
            )
            emission_dict["has_avis_critique"] = avis_data is not None

            # Calculer le statut du badge (pastille) pour l'émission
            # Basé sur l'extraction et le matching des avis
            emission_dict["badge_status"] = _badge_status_from_avis(
                avis_by_emission.get(str(emission["_id"]), []),
                livres_per_episode.get(str(emission["episode_id"]), 0),
            )

            enriched_emissions.append(emission_dict)

        return enriched_emissions

    except Exception as e:
        logger.error(f"Erreur get_all_emissions: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/emissions/auto-convert", response_model=dict[str, Any])
async def auto_convert_episodes_to_emissions() -> dict[str, Any]:
    """
    Convertit automatiquement tous les épisodes (avec avis critiques) en émissions.

    Logique :
    1. Récupérer tous les avis_critiques
    2. Pour chaque avis, créer une émission si elle n'existe pas déjà
    3. Détecter animateur_id en cherchant les critiques avec animateur=true

    Returns:
        Statistiques de conversion (created, skipped, errors)
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        created_count = 0
        skipped_count = 0
        errors = []

        # 1. Récupérer tous les avis_critiques
        all_avis = mongodb_service.get_all_critical_reviews()

        # Épisodes qui ont déjà une émission : une requête, pas une par avis
        episodes_with_emission = mongodb_service.get_emission_episode_ids()

        for avis in all_avis:
            try:
                episode_oid = avis.get("episode_oid")
                if not episode_oid:
                    continue

                # 2. Vérifier si émission existe déjà
                if str(episode_oid) in episodes_with_emission:
                    skipped_count += 1
                    continue

                # 3. Récupérer données épisode
                episode_data = mongodb_service.get_episode_by_id(episode_oid)
                if not episode_data:
                    errors.append(f"Épisode {episode_oid} non trouvé")
                    continue

                episode = Episode(episode_data)

                # 3b. Skip épisodes masqués
                if episode.masked:
                    skipped_count += 1
                    continue

                # 4. Détecter animateur_id
                critiques = mongodb_service.get_critiques_by_episode(episode_oid)
                animateur_id = None
                for critique in critiques:
                    if critique.get("animateur", False):
                        animateur_id = critique["id"]
                        break  # Prendre le premier animateur trouvé

                # 5. Créer émission
                emission_data = Emission.for_mongodb_insert(
                    {
                        "episode_id": episode_oid,
                        "avis_critique_id": str(avis["_id"]),
                        "date": episode.date,
                        "duree": episode.duree,
                        "animateur_id": animateur_id,
                        "avis_ids": [],  # Vide pour l'instant (future issue)
                    }
                )

                mongodb_service.create_emission(emission_data)
                created_count += 1

            except Exception as e:
                errors.append(f"Erreur pour avis {avis.get('_id')}: {e!s}")

        return {
            "success": True,
            "created": created_count,
            "skipped": skipped_count,
            "total_processed": len(all_avis),
            "errors": errors,
        }

    except Exception as e:
        logger.error(f"Erreur auto_convert_episodes_to_emissions: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/emissions/by-date/{date_str}", response_model=dict[str, Any])
async def get_emission_by_date(date_str: str) -> dict[str, Any]:
    """
    Récupère une émission par sa date (format YYYYMMDD).

    Args:
        date_str: Date au format YYYYMMDD (ex: "20251212")

    Returns:
        Mêmes données que /api/emissions/{emission_id}/details
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Valider format date YYYYMMDD
    if not re.match(r"^\d{8}$", date_str):
        raise HTTPException(
            status_code=400, detail="Format de date invalide. Attendu: YYYYMMDD"
        )

    try:
        # Convertir string YYYYMMDD en datetime
        year = int(date_str[:4])
        month = int(date_str[4:6])
        day = int(date_str[6:8])
        target_date_start = datetime(year, month, day)
        target_date_end = datetime(year, month, day, 23, 59, 59)

        # Chercher émission avec cette date (range query pour matcher le jour complet)
        if mongodb_service.emissions_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )
        emission_data = mongodb_service.emissions_collection.find_one(
            {"date": {"$gte": target_date_start, "$lte": target_date_end}}
        )

        if not emission_data:
            raise HTTPException(
                status_code=404,
                detail=f"Aucune émission trouvée pour la date {date_str}",
            )

        emission_id_str = str(emission_data["_id"])

        # Réutiliser la logique de get_emission_details
        result = await get_emission_details(emission_id_str)
        return dict(result) if isinstance(result, dict) else result

    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=400, detail="Date invalide") from None
    except Exception as e:
        logger.error(f"Erreur get_emission_by_date: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


def _serialize_livres_ecartes(
    livres_ecartes: list[dict[str, Any]] | None,
    summary: str | None = None,
) -> list[dict[str, Any]]:
    """Registre `livres_ecartes` au format JSON (dates en ISO).

    Avec `summary`, chaque entrée indique `absent_du_resume` : le titre ne
    figure plus dans le résumé actuel (résumé régénéré), donc il n'écarte
    plus rien.
    """
    titres_du_resume = _titres_du_resume(summary) if summary is not None else None
    serialized = []
    for entry in livres_ecartes or []:
        item: dict[str, Any] = {
            "titre": entry.get("titre", ""),
            "auteur": entry.get("auteur", ""),
            "ecarte_le": entry["ecarte_le"].isoformat()
            if hasattr(entry.get("ecarte_le"), "isoformat")
            else entry.get("ecarte_le"),
        }
        if titres_du_resume is not None:
            item["absent_du_resume"] = not any(
                is_titre_ecarte(titre, [entry]) for titre in titres_du_resume
            )
        serialized.append(item)
    return serialized


def _titres_du_resume(summary: str) -> set[str]:
    """Titres du résumé, tels que les lisent les deux extractions.

    Réunion des titres des avis et de ceux des tableaux : une ligne sans
    avis exploitable reste un titre du résumé.
    """
    from back_office_lmelp.services.avis_extraction_service import (
        AvisExtractionService,
    )

    titres = {
        avis["livre_titre_extrait"]
        for avis in AvisExtractionService().extract_avis_from_summary(summary, "")
    }
    titres.update(
        book.get("titre", "")
        for book in books_extraction_service._parse_summary_tables(summary, "", "", "")
    )
    return titres


def _get_emission_for_livres_ecartes(emission_id: str) -> dict[str, Any]:
    """Émission avec son avis critique, sinon 404."""
    if not ObjectId.is_valid(emission_id):
        raise HTTPException(status_code=404, detail="Émission non trouvée")
    emission = (
        mongodb_service.emissions_collection.find_one({"_id": ObjectId(emission_id)})
        if mongodb_service.emissions_collection is not None
        else None
    )
    if not emission:
        raise HTTPException(status_code=404, detail="Émission non trouvée")
    if not emission.get("avis_critique_id"):
        raise HTTPException(
            status_code=404, detail="Émission sans avis critique associé"
        )
    return dict(emission)


@app.post("/api/emissions/{emission_id}/livres-ecartes")
def ecarter_livre(emission_id: str, request: EcarterLivreRequest) -> dict[str, Any]:
    """Écarte un titre du résumé qui n'est pas un livre (Issue #380).

    Le titre rejoint `avis_critiques.livres_ecartes` : la ré-extraction des
    avis n'en crée plus, et l'extraction des livres du cache non plus. Les
    entrées du cache encore non validées pour ce titre sont supprimées.
    """
    titre = request.titre.strip()
    if not titre:
        raise HTTPException(status_code=422, detail="Le titre est requis")
    emission = _get_emission_for_livres_ecartes(emission_id)
    livres_ecartes = mongodb_service.add_livre_ecarte(
        str(emission["avis_critique_id"]), titre, request.auteur.strip()
    )
    if livres_ecartes is None:
        raise HTTPException(status_code=404, detail="Avis critique non trouvé")
    if emission.get("episode_id"):
        livres_auteurs_cache_service.delete_unvalidated_entries_by_title(
            str(emission["episode_id"]), titre
        )
    return {"livres_ecartes": _serialize_livres_ecartes(livres_ecartes)}


@app.delete("/api/emissions/{emission_id}/livres-ecartes")
def retablir_livre(emission_id: str, titre: str) -> dict[str, Any]:
    """Rétablit un titre écarté : la ré-extraction suivante recrée ses avis."""
    emission = _get_emission_for_livres_ecartes(emission_id)
    livres_ecartes = mongodb_service.remove_livre_ecarte(
        str(emission["avis_critique_id"]), titre
    )
    if livres_ecartes is None:
        raise HTTPException(status_code=404, detail="Avis critique non trouvé")
    return {"livres_ecartes": _serialize_livres_ecartes(livres_ecartes)}


class RetirerLivresOrphelinsRequest(BaseModel):
    """Livres de l'émission que la bannière dit absents de l'avis critique."""

    livre_oids: list[str]


@app.post("/api/emissions/{emission_id}/livres-orphelins/retirer")
def retirer_livres_orphelins(
    emission_id: str, request: RetirerLivresOrphelinsRequest
) -> dict[str, Any]:
    """Retire de l'émission des livres que son résumé ne cite pas (Issue #508).

    Même purge qu'à la fin de la validation : Passages et signalements de
    l'émission, livre sans autre épisode, auteur sans autre livre. La bannière
    a pu vieillir : un livre qu'un avis cite maintenant, ou qui n'est plus lié
    à l'épisode, est ignoré.
    """
    emission = _get_emission_for_livres_ecartes(emission_id)
    episode_oid = str(emission.get("episode_id") or "")
    if not episode_oid:
        raise HTTPException(status_code=404, detail="Émission sans épisode associé")
    assert mongodb_service.livres_collection is not None

    cites = {
        avis.get("livre_oid")
        for avis in mongodb_service.get_avis_by_emission(emission_id)
    }
    demandes = [ObjectId(oid) for oid in request.livre_oids if ObjectId.is_valid(oid)]
    rattaches = {
        livre["_id"]
        for livre in mongodb_service.livres_collection.find(
            {"_id": {"$in": demandes}, "episodes": episode_oid}, {"_id": 1}
        )
    }
    a_retirer = [oid for oid in demandes if oid in rattaches and str(oid) not in cites]
    rapport = mongodb_service.retirer_livres_de_episode(
        episode_oid, str(emission["avis_critique_id"]), a_retirer
    )
    return {**rapport, "ignores": len(request.livre_oids) - len(a_retirer)}


@app.get("/api/emissions/{emission_id}/details", response_model=dict[str, Any])
async def get_emission_details(emission_id: str) -> dict[str, Any]:
    """
    Récupère les détails complets d'une émission.

    Args:
        emission_id: ID de l'émission (ObjectId string)

    Returns:
        Dictionnaire avec toutes les données (emission, episode, books, critiques, summary)
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Valider format ObjectId
    if not re.match(r"^[0-9a-fA-F]{24}$", emission_id):
        raise HTTPException(status_code=400, detail="Format d'ID invalide")

    try:
        # 1. Récupérer émission
        if mongodb_service.emissions_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )
        emission_data = mongodb_service.emissions_collection.find_one(
            {"_id": ObjectId(emission_id)}
        )
        if not emission_data:
            raise HTTPException(status_code=404, detail="Émission non trouvée")

        emission = Emission(emission_data)

        # 2. Récupérer épisode
        episode_data = mongodb_service.get_episode_by_id(emission.episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode associé non trouvé")

        episode = Episode(episode_data)

        # 3. Récupérer avis_critique (avec fallback si orphelin - Issue #188)
        avis_data = mongodb_service.get_avis_critique_by_id(emission.avis_critique_id)
        if not avis_data:
            # Fallback: chercher par episode_oid si avis_critique_id est orphelin
            logger.warning(
                f"avis_critique_id orphelin {emission.avis_critique_id}, "
                f"tentative fallback par episode_oid {emission.episode_id}"
            )
            avis_data = mongodb_service.get_avis_critique_by_episode_oid(
                str(emission.episode_id)
            )
            if avis_data:
                # Mettre à jour l'émission avec le bon avis_critique_id
                new_avis_id = str(avis_data["_id"])
                logger.info(
                    f"Fallback réussi: mise à jour emission.avis_critique_id "
                    f"de {emission.avis_critique_id} vers {new_avis_id}"
                )
                mongodb_service.emissions_collection.update_one(
                    {"_id": ObjectId(emission_id)},
                    {"$set": {"avis_critique_id": new_avis_id}},
                )
            else:
                raise HTTPException(
                    status_code=404, detail="Avis critique associé non trouvé"
                )

        # 4. Récupérer livres depuis collections livres/auteurs (Issue #177)
        books = await get_livres_from_collections(episode_oid=str(emission.episode_id))

        # 5. Récupérer critiques de cet épisode
        critiques = mongodb_service.get_critiques_by_episode(emission.episode_id)

        # 6. Construire réponse
        return {
            "emission": emission.to_dict(),
            "episode": {
                "id": episode.id,
                "titre": episode.titre,
                "date": episode.date.isoformat() if episode.date else None,
                "description": episode.description,
                "duree": episode.duree,
                "episode_page_url": episode.episode_page_url,
            },
            "summary": avis_data.get("summary", ""),
            "books": books,
            "critiques": critiques,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur get_emission_details: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/verify-babelio", response_model=dict[str, Any])
async def verify_babelio(request: BabelioVerificationRequest) -> dict[str, Any]:
    """Vérifie et corrige l'orthographe via le service Babelio."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        if request.type == "author":
            if not request.name:
                raise HTTPException(
                    status_code=400, detail="Le nom de l'auteur est requis"
                )
            result = await babelio_service.verify_author(request.name)

        elif request.type == "book":
            if not request.title:
                raise HTTPException(
                    status_code=400, detail="Le titre du livre est requis"
                )
            result = await babelio_service.verify_book(request.title, request.author)

        elif request.type == "publisher":
            if not request.name:
                raise HTTPException(
                    status_code=400, detail="Le nom de l'éditeur est requis"
                )
            result = await babelio_service.verify_publisher(request.name)

        else:
            raise HTTPException(
                status_code=400,
                detail="Type invalide. Doit être 'author', 'book' ou 'publisher'",
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


async def _enrich_livre_from_babelio_page(
    book_id: str,
    author_id: str,
    babelio_url: str,
    expected_title: str,
) -> None:
    """Récupère la couverture du livre et l'URL de l'auteur depuis la page Babelio.

    Utilisé quand un livre arrive en base avec son URL Babelio (livre verified,
    suggestion validée, ajout manuel avec URL). La page livre a déjà été lue
    (enrichissement ou extract-from-url) : elle est servie par le cache disque.

    Chaque étape est indépendante et ne lève jamais : le livre est déjà créé
    avec url_babelio, un échec ici ne doit pas faire échouer la validation.

    Si la page affiche un autre livre que expected_title, on s'arrête là : ni
    couverture, ni URL auteur. Sinon l'URL de l'auteur de l'autre livre serait
    posée sur le nôtre, et la fusion par URL absorberait notre auteur dans le sien.
    """
    try:
        cover_url = await babelio_service.fetch_cover_url_from_babelio_page(
            babelio_url, expected_title=expected_title
        )
        if cover_url and cover_url.startswith("TITLE_MISMATCH"):
            logger.warning(
                f"Page Babelio d'un autre livre pour « {expected_title} » "
                f"({babelio_url}) : ni couverture ni URL auteur"
            )
            return
        livre = mongodb_service.get_livre_with_episodes(book_id)
        if cover_url and livre and not livre.get("url_cover"):
            mongodb_service.update_livre_from_refresh(book_id, {"url_cover": cover_url})
            logger.info(f"🖼️ Couverture téléchargée pour {expected_title}: {cover_url}")
    except Exception as e:
        logger.warning(f"Couverture non récupérée pour {babelio_url}: {e}")

    try:
        author_url = await babelio_service.fetch_author_url_from_page(babelio_url)
        if author_url:
            mongodb_service.update_auteur_name_and_url(
                author_id, url_babelio=author_url
            )
            logger.info(f"👤 URL auteur mise à jour: {author_url}")
            await _merge_if_author_url_taken(author_id, author_url)
    except Exception as e:
        logger.warning(f"URL auteur non récupérée pour {babelio_url}: {e}")


async def _merge_if_author_url_taken(author_id: str, url_babelio: str) -> None:
    """Fusionne l'auteur avec celui qui porte déjà son URL Babelio.

    Appelé juste après avoir posé l'URL d'un auteur. Un auteur est créé par son
    nom, avant que son URL Babelio soit connue : si un autre auteur porte déjà
    cette URL (comparaison insensible à la casse, comme la détection des
    doublons), c'est le même auteur sous un autre nom. La fusion des doublons
    garde le plus ancien, lui donne le nom officiel Babelio et y rattache les
    livres.
    """
    if mongodb_service.auteurs_collection is None:
        return
    existing = mongodb_service.auteurs_collection.find_one(
        {
            "_id": {"$ne": ObjectId(author_id)},
            "url_babelio": {"$regex": f"^{re.escape(url_babelio)}$", "$options": "i"},
        },
        {"_id": 1},
    )
    if existing is None:
        return

    result = await duplicate_books_service.merge_duplicate_authors(
        url_babelio=url_babelio,
        auteur_ids=[str(existing["_id"]), author_id],
    )
    logger.info(
        f"👥 Auteur {author_id} fusionné avec {existing['_id']} "
        f"(même URL Babelio {url_babelio}) : {result.get('logs')}"
    )


@app.post("/api/set-validation-results", response_model=dict[str, Any])
async def set_validation_results(request: ValidationResultsRequest) -> dict[str, Any]:
    """Reçoit les résultats de validation biblio du frontend et les stocke."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        books_processed = 0

        for book_result in request.books:
            # Issue #282/#304: un échec technique (réseau, timeout) ou un
            # blocage anti-bot Babelio (403) ne doit PAS être persisté comme
            # un "not_found" définitif — le livre reste simplement non traité
            # et sera retenté (chargement suivant, ou retry ciblé par livre),
            # au lieu de rester bloqué en cache indéfiniment.
            if book_result.validation_status in ("error", "blocked_403"):
                continue

            # Convertir le statut de validation frontend vers statut cache unifié
            if book_result.validation_status == "verified":
                cache_status = "verified"
            elif book_result.validation_status == "suggestion":
                cache_status = "suggested"
            else:  # not_found
                cache_status = "not_found"

            # Préparer les données pour le cache
            book_data = {
                "episode_oid": request.episode_oid,
                "auteur": book_result.auteur,
                "titre": book_result.titre,
                "editeur": book_result.editeur,
                "programme": book_result.programme,
                "status": cache_status,
            }

            # Ajouter les suggestions si disponibles
            if book_result.suggested_author:
                book_data["suggested_author"] = book_result.suggested_author
            if book_result.suggested_title:
                book_data["suggested_title"] = book_result.suggested_title

            # Issue #85: Ajouter les enrichissements Babelio si disponibles
            if book_result.babelio_url:
                book_data["babelio_url"] = book_result.babelio_url
            if book_result.babelio_publisher:
                book_data["babelio_publisher"] = book_result.babelio_publisher

            # Créer l'entrée cache
            from bson import ObjectId

            avis_critique_id = ObjectId(request.avis_critique_id)
            cache_entry_id = livres_auteurs_cache_service.create_cache_entry(
                avis_critique_id, book_data
            )

            # Auto-processing pour les livres verified
            if cache_status == "verified":
                try:
                    # Utiliser le nom validé (suggested_author si disponible, sinon auteur original)
                    validated_author = (
                        book_result.suggested_author or book_result.auteur
                    )
                    validated_title = book_result.suggested_title or book_result.titre

                    # Créer auteur en base
                    author_id = mongodb_service.create_author_if_not_exists(
                        validated_author
                    )

                    # Créer livre en base
                    # Issue #85: Utiliser babelio_publisher si disponible (source plus fiable)
                    editeur_value = book_result.babelio_publisher or book_result.editeur
                    book_data_for_mongo = {
                        "titre": validated_title,
                        "auteur_id": author_id,
                        "editeur": editeur_value,
                        "url_babelio": book_result.babelio_url or None,
                        "episodes": [request.episode_oid],
                        "avis_critiques": [request.avis_critique_id],
                    }
                    book_id = mongodb_service.create_book_if_not_exists(
                        book_data_for_mongo
                    )

                    # Mettre à jour url_babelio et titre sur le livre (même s'il existait déjà)
                    update_fields: dict[str, Any] = {}
                    if book_result.babelio_url:
                        update_fields["url_babelio"] = book_result.babelio_url
                    if (
                        book_result.suggested_title
                        and book_result.suggested_title != book_result.titre
                    ):
                        update_fields["titre"] = validated_title
                    if update_fields:
                        mongodb_service.update_livre_from_refresh(
                            str(book_id), update_fields
                        )

                    # Couverture et URL auteur depuis la page livre (déjà en cache)
                    if book_result.babelio_url:
                        await _enrich_livre_from_babelio_page(
                            str(book_id),
                            str(author_id),
                            book_result.babelio_url,
                            expected_title=validated_title,
                        )

                    # Issue #85: Passer babelio_publisher en metadata pour écraser editeur dans le cache
                    # C'est la source la plus fiable (enrichissement Babelio)
                    cache_metadata = {}
                    if book_result.babelio_publisher:
                        cache_metadata["babelio_publisher"] = (
                            book_result.babelio_publisher
                        )

                    # Marquer comme traité (mongo) avec metadata pour override cache editeur
                    livres_auteurs_cache_service.mark_as_processed(
                        cache_entry_id, author_id, book_id, metadata=cache_metadata
                    )

                    # Issue #85: Mettre à jour l'avis_critique avec le nouvel éditeur enrichi par Babelio
                    # Mettre à jour le summary markdown pour remplacer l'ancien éditeur par le nouvel
                    if (
                        book_result.babelio_publisher
                        and book_result.babelio_publisher != book_result.editeur
                    ):
                        print(
                            f"📝 [Issue #85] Updating avis_critique {request.avis_critique_id} with Babelio publisher={book_result.babelio_publisher}"
                        )

                        # Récupérer l'avis critique actuel pour accéder au summary
                        avis_critique = mongodb_service.get_avis_critique_by_id(
                            request.avis_critique_id
                        )
                        if avis_critique:
                            # Importer la fonction pour mettre à jour le summary
                            from .utils.summary_updater import replace_book_in_summary

                            # Mettre à jour le summary markdown avec le nouvel éditeur
                            original_summary = avis_critique.get("summary", "")
                            updated_summary = replace_book_in_summary(
                                summary=original_summary,
                                original_author=book_result.auteur,
                                original_title=book_result.titre,
                                corrected_author=book_result.auteur,  # Pas de changement d'auteur
                                corrected_title=book_result.titre,  # Pas de changement de titre
                                original_publisher=book_result.editeur,
                                corrected_publisher=book_result.babelio_publisher,
                            )

                            # Mettre à jour l'avis_critique avec le summary mis à jour
                            mongodb_service.update_avis_critique(
                                request.avis_critique_id,
                                {
                                    "summary": updated_summary,
                                },
                            )
                            print("   ✅ Summary updated in avis_critique")

                except Exception as auto_processing_error:
                    # Ne pas faire échouer l'endpoint si l'auto-processing échoue
                    print(
                        f"⚠️ Erreur auto-processing pour {book_result.auteur}: {auto_processing_error}"
                    )

            books_processed += 1

        # Issue #508 : tous les livres peuvent être validés d'un coup (verified)
        collections_management_service.purger_si_emission_traitee(request.episode_oid)

        return {"success": True, "books_processed": books_processed}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


def extract_ngrams(text: str, n: int) -> list[str]:
    """
    Extrait des séquences de n mots consécutifs.

    Args:
        text: Le texte source
        n: Le nombre de mots par n-gram

    Returns:
        Liste des n-grams extraits

    Example:
        >>> extract_ngrams("L'invention de Tristan", 2)
        ["L'invention de", "de Tristan"]
    """
    words = text.split()
    if len(words) < n:
        return []
    return [" ".join(words[i : i + n]) for i in range(len(words) - n + 1)]


def smart_fuzzy_score(query: str, candidate: str) -> float:
    """
    Scorer intelligent qui pénalise les matches partiels trop courts.

    Problème avec ratio/WRatio : "Adrien" vs "Adrien Bosc" pour query "Adrien Bosque"
    - "Adrien" → score élevé (petit dénominateur)
    - "Adrien Bosc" → score plus bas (dénominateur plus grand)

    Solution : Utiliser token_sort_ratio ET pénaliser si le candidat est trop court
    par rapport à la query.
    """
    # Score de base avec token_sort_ratio (ignore l'ordre des mots)
    base_score: float = float(fuzz.token_sort_ratio(query, candidate))

    # Pénalité si le candidat est significativement plus court que la query
    query_len = len(query)
    candidate_len = len(candidate)

    # Si le candidat est < 60% de la longueur de la query, appliquer une pénalité
    if candidate_len < query_len * 0.6:
        # Pénalité proportionnelle à la différence de longueur
        length_ratio = candidate_len / query_len
        penalty = (1 - length_ratio) * 15  # Pénalité max 15 points
        return float(max(0, base_score - penalty))

    return float(base_score)


@app.post("/api/fuzzy-search-episode", response_model=dict[str, Any])
async def fuzzy_search_episode(request: FuzzySearchRequest) -> dict[str, Any]:
    """Recherche fuzzy dans le titre et description d'un épisode."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Récupérer l'épisode
        episode_data = mongodb_service.get_episode_by_id(request.episode_id)
        if not episode_data:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        episode = Episode(episode_data)

        # Combiner titre et description pour la recherche
        full_text = f"{episode.titre} {episode.description}"

        # Nettoyer et diviser le texte en mots/segments
        import re

        # Extraire segments entre guillemets (priorité haute - titres potentiels)
        quoted_segments_raw = re.findall(r'"([^"]+)"', full_text)
        # Issue #96: Nettoyer les sauts de ligne dans les segments extraits
        quoted_segments = [" ".join(seg.split()) for seg in quoted_segments_raw]

        # NOUVEAU : Extraire n-grams de différentes tailles (Issue #76)
        # Pour détecter les titres multi-mots comme "L'invention de Tristan"
        bigrams = extract_ngrams(full_text, 2)  # "L'invention de", "de Tristan"
        trigrams = extract_ngrams(full_text, 3)  # "L'invention de Tristan"
        quadrigrams = extract_ngrams(full_text, 4)  # "L'invention de Tristan Adrien"

        # Extraire mots individuels de plus de 3 caractères
        words = [word for word in full_text.split() if len(word) > 3]

        # Nettoyer les mots (enlever ponctuation)
        clean_words = [re.sub(r"[^\w\-\'àâäéèêëïîôöùûüÿç]", "", word) for word in words]
        clean_words = [word for word in clean_words if len(word) > 3]

        # Candidats par priorité : guillemets > 4-grams > 3-grams > 2-grams > mots
        # Filtrer n-grams trop courts pour éviter le bruit
        search_candidates = (
            quoted_segments
            + [ng for ng in quadrigrams if len(ng) > 10]  # Filtrer n-grams courts
            + [ng for ng in trigrams if len(ng) > 8]
            + [ng for ng in bigrams if len(ng) > 6]
            + clean_words
        )

        # Recherche fuzzy pour le titre
        # D'abord chercher dans les segments entre guillemets (priorité haute)
        quoted_matches = (
            process.extract(
                request.query_title, quoted_segments, scorer=smart_fuzzy_score, limit=5
            )
            if quoted_segments
            else []
        )

        # Puis chercher dans tous les candidats
        all_matches = process.extract(
            request.query_title, search_candidates, scorer=smart_fuzzy_score, limit=10
        )

        # Retourner TOUS les segments entre guillemets (potentiels titres) + bons matches généraux
        title_matches = []

        # Ajouter tous les segments entre guillemets avec marqueur 📖
        if quoted_matches:
            title_matches.extend(
                [("📖 " + match, score) for match, score in quoted_matches]
            )

        # Ajouter les autres bons matches généraux (seuil plus strict)
        title_matches.extend(
            [
                (match, score)
                for match, score in all_matches
                if score >= 60 and match not in [q[0] for q in quoted_matches]
            ]
        )

        # Recherche fuzzy pour l'auteur (si fourni)
        author_matches = []
        if request.query_author:
            author_matches_raw = process.extract(
                request.query_author,
                search_candidates,
                scorer=smart_fuzzy_score,
                limit=10,
            )
            # Filtrer manuellement par score
            author_matches = [
                (match, score) for match, score in author_matches_raw if score >= 75
            ]

        # Nettoyer la ponctuation en fin de chaîne pour tous les matches
        def clean_trailing_punctuation(text: str) -> str:
            """Nettoie la ponctuation en fin de chaîne (virgules, points, etc.)"""
            return text.rstrip(",.;:!? ")

        title_matches = [
            (clean_trailing_punctuation(match), score) for match, score in title_matches
        ]
        author_matches = [
            (clean_trailing_punctuation(match), score)
            for match, score in author_matches
        ]

        # Trier les résultats par score décroissant
        title_matches.sort(key=lambda x: x[1], reverse=True)
        author_matches.sort(key=lambda x: x[1], reverse=True)

        return {
            "episode_id": request.episode_id,
            "episode_title": episode.titre,
            "query_title": request.query_title,
            "query_author": request.query_author,
            "title_matches": title_matches,
            "author_matches": author_matches,
            "found_suggestions": len(title_matches) > 0 or len(author_matches) > 0,
            "debug_candidates": search_candidates[:10],  # Pour debug
            "debug_quoted_matches": quoted_matches[:3]
            if quoted_matches
            else [],  # Pour debug
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/search", response_model=dict[str, Any])
async def search_text(q: str, limit: int = 10) -> dict[str, Any]:
    """Recherche textuelle multi-entités avec support de recherche floue."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Validation des paramètres
    if len(q.strip()) < 3:
        raise HTTPException(
            status_code=400,
            detail="La recherche nécessite au moins 3 caractères minimum",
        )

    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400, detail="La limite doit être entre 1 et 100"
        )

    try:
        # Recherche dans les épisodes
        episodes_search_result = mongodb_service.search_episodes(q, limit)
        episodes_list = episodes_search_result.get("episodes", [])
        episodes_total_count = episodes_search_result.get("total_count", 0)

        # Recherche dans les collections dédiées auteurs et livres
        auteurs_search_result = mongodb_service.search_auteurs(q, limit)
        auteurs_list = auteurs_search_result.get("auteurs", [])
        auteurs_total_count = auteurs_search_result.get("total_count", 0)

        livres_search_result = mongodb_service.search_livres(q, limit)
        livres_list = livres_search_result.get("livres", [])
        livres_total_count = livres_search_result.get("total_count", 0)

        # Recherche dans les éditeurs
        editeurs_search_result = mongodb_service.search_editeurs(q, limit)
        editeurs_list = editeurs_search_result.get("editeurs", [])

        # Recherche dans les émissions (via collection avis - titres/auteurs/éditeurs)
        emissions_search_result = mongodb_service.search_emissions(q, limit)
        emissions_list = emissions_search_result.get("emissions", [])
        emissions_total_count = emissions_search_result.get("total_count", 0)

        # Structure de la réponse - utilise les collections dédiées en priorité
        response = {
            "query": q,
            "results": {
                "auteurs": auteurs_list,
                "auteurs_total_count": auteurs_total_count,
                "livres": livres_list,
                "livres_total_count": livres_total_count,
                "editeurs": editeurs_list,
                "episodes": [
                    {
                        "titre": episode.get("titre_corrige")
                        or episode.get("titre", ""),
                        "description": episode.get("description_corrigee")
                        or episode.get("description", ""),
                        "date": episode.get("date", ""),
                        "score": episode.get("score", 0),
                        "match_type": episode.get("match_type", "none"),
                        "search_context": episode.get("search_context", ""),
                        "_id": episode.get("_id", ""),
                        "emission_date": episode.get("emission_date"),
                    }
                    for episode in episodes_list
                ],
                "episodes_total_count": episodes_total_count,
                "emissions": [
                    {
                        "_id": emission.get("_id", ""),
                        "emission_date": emission.get("emission_date"),
                        "search_context": emission.get("search_context", ""),
                    }
                    for emission in emissions_list
                ],
                "emissions_total_count": emissions_total_count,
            },
        }

        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/advanced-search", response_model=dict[str, Any])
async def advanced_search(
    q: str,
    entities: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    """
    Recherche avancée avec filtres par entités et pagination.

    Args:
        q: Terme de recherche (minimum 3 caractères)
        entities: Entités à rechercher (auteurs,livres,editeurs,episodes) séparées par virgule
                 Si None, recherche dans toutes les entités
        page: Numéro de page (commence à 1)
        limit: Nombre de résultats par page (max 100)

    Returns:
        Résultats de recherche avec pagination et compteurs totaux
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Validation des paramètres
    if len(q.strip()) < 3:
        raise HTTPException(
            status_code=400,
            detail="La recherche nécessite au moins 3 caractères minimum",
        )

    if page < 1:
        raise HTTPException(status_code=400, detail="Le numéro de page doit être >= 1")

    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400, detail="La limite doit être entre 1 et 100"
        )

    # Parser les entités demandées
    valid_entities = {"auteurs", "livres", "editeurs", "episodes", "emissions"}
    requested_entities = valid_entities.copy()  # Par défaut, toutes les entités

    if entities:
        requested_entities = {
            entity.strip() for entity in entities.split(",") if entity.strip()
        }
        # Valider que les entités sont valides
        invalid_entities = requested_entities - valid_entities
        if invalid_entities:
            raise HTTPException(
                status_code=400,
                detail=f"Entité invalide: {', '.join(invalid_entities)}. "
                f"Entités valides: {', '.join(valid_entities)}",
            )

    try:
        # Calculer l'offset pour la pagination
        offset = (page - 1) * limit

        # Initialiser les résultats
        results: dict[str, Any] = {
            "auteurs": [],
            "auteurs_total_count": 0,
            "livres": [],
            "livres_total_count": 0,
            "editeurs": [],
            "editeurs_total_count": 0,
            "episodes": [],
            "episodes_total_count": 0,
            "emissions": [],
            "emissions_total_count": 0,
        }

        # Rechercher dans les entités demandées avec offset et limit
        if "episodes" in requested_entities:
            episodes_search_result = mongodb_service.search_episodes(q, limit, offset)
            episodes_list = episodes_search_result.get("episodes", [])
            results["episodes"] = [
                {
                    "titre": episode.get("titre_corrige") or episode.get("titre", ""),
                    "description": episode.get("description_corrigee")
                    or episode.get("description", ""),
                    "date": episode.get("date", ""),
                    "score": episode.get("score", 0),
                    "match_type": episode.get("match_type", "none"),
                    "search_context": episode.get("search_context", ""),
                    "_id": episode.get("_id", ""),
                    "emission_date": episode.get("emission_date"),
                }
                for episode in episodes_list
            ]
            results["episodes_total_count"] = episodes_search_result.get(
                "total_count", 0
            )

        if "auteurs" in requested_entities:
            auteurs_search_result = mongodb_service.search_auteurs(q, limit, offset)
            results["auteurs"] = auteurs_search_result.get("auteurs", [])
            results["auteurs_total_count"] = auteurs_search_result.get("total_count", 0)

        if "livres" in requested_entities:
            livres_search_result = mongodb_service.search_livres(q, limit, offset)
            results["livres"] = livres_search_result.get("livres", [])
            results["livres_total_count"] = livres_search_result.get("total_count", 0)

        if "editeurs" in requested_entities:
            # Recherche dans la collection editeurs
            editeurs_search_result = mongodb_service.search_editeurs(q, limit, offset)
            results["editeurs"] = editeurs_search_result.get("editeurs", [])
            results["editeurs_total_count"] = editeurs_search_result.get(
                "total_count", 0
            )

        if "emissions" in requested_entities:
            # Recherche dans les émissions (via collection avis - titres/auteurs/éditeurs)
            emissions_search_result = mongodb_service.search_emissions(q, limit, offset)
            results["emissions"] = [
                {
                    "_id": emission.get("_id", ""),
                    "emission_date": emission.get("emission_date"),
                    "search_context": emission.get("search_context", ""),
                }
                for emission in emissions_search_result.get("emissions", [])
            ]
            results["emissions_total_count"] = emissions_search_result.get(
                "total_count", 0
            )

        # Calculer le nombre total de pages (basé sur la plus grande collection)
        max_total = max(
            results["episodes_total_count"],
            results["auteurs_total_count"],
            results["livres_total_count"],
            results["editeurs_total_count"],
            results["emissions_total_count"],
        )
        total_pages = (max_total + limit - 1) // limit if max_total > 0 else 1

        response = {
            "query": q,
            "results": results,
            "pagination": {"page": page, "limit": limit, "total_pages": total_pages},
        }

        return response

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/update-fixtures", response_model=dict[str, Any])
async def update_fixtures(request: FixtureUpdateRequest) -> dict[str, Any]:
    """Met à jour les fixtures YAML avec les appels API capturés."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        updater = FixtureUpdaterService()
        result = updater.update_from_captured_calls(
            [call.model_dump() for call in request.calls]
        )

        return {
            "success": True,
            "updated_files": result.updated_files,
            "added_cases": result.added_cases,
            "updated_cases": result.updated_cases,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# Nouveaux endpoints pour l'Issue #96 - Pages de visualisation Auteur et Livre


@app.get("/api/auteur/{auteur_id}", response_model=dict[str, Any])
async def get_auteur_detail(auteur_id: str) -> dict[str, Any]:
    """Récupère les détails d'un auteur avec la liste de ses livres (Issue #96 - Phase 1).

    Args:
        auteur_id: ID de l'auteur (MongoDB ObjectId)

    Returns:
        Dict avec auteur_id, nom, nombre_oeuvres, et livres triés alphabétiquement

    Raises:
        404: Si l'auteur n'existe pas
        400: Si l'ID est invalide
        500: En cas d'erreur serveur
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Validation du format ObjectId
    if len(auteur_id) != 24:
        raise HTTPException(status_code=404, detail="Auteur non trouvé")

    try:
        from bson import ObjectId

        # Vérifier que c'est un ObjectId valide
        ObjectId(auteur_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail="Auteur non trouvé") from e

    try:
        auteur_data = mongodb_service.get_auteur_with_livres(auteur_id)
        if not auteur_data:
            raise HTTPException(status_code=404, detail="Auteur non trouvé")

        return auteur_data
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/livre/{livre_id}", response_model=dict[str, Any])
async def get_livre_detail(livre_id: str) -> dict[str, Any]:
    """Récupère les détails d'un livre avec la liste de ses épisodes (Issue #96 - Phase 2).

    Args:
        livre_id: ID du livre (MongoDB ObjectId)

    Returns:
        Dict avec livre_id, titre, auteur_id, auteur_nom, editeur, nombre_episodes,
        et episodes triés par date décroissante

    Raises:
        404: Si le livre n'existe pas
        500: En cas d'erreur serveur
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Validation du format ObjectId
    if len(livre_id) != 24:
        raise HTTPException(status_code=404, detail="Livre non trouvé")

    try:
        from bson import ObjectId

        # Vérifier que c'est un ObjectId valide
        ObjectId(livre_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail="Livre non trouvé") from e

    try:
        livre_data = mongodb_service.get_livre_with_episodes(livre_id)
        if not livre_data:
            raise HTTPException(status_code=404, detail="Livre non trouvé")

        # Issue #200: Prepend CALIBRE_VIRTUAL_LIBRARY_TAG when calibre_tags exist
        # Tag is added regardless of whether book is in Calibre library,
        # so user always has the correct tags ready to copy into Calibre.
        if settings.calibre_virtual_library_tag and livre_data.get("calibre_tags"):
            livre_data["calibre_tags"].insert(0, settings.calibre_virtual_library_tag)

        # Issue #214: Enrich with Calibre library status (in_library, read, rating, current_tags)
        try:
            calibre_index = calibre_matching_service.get_calibre_index()
            calibre_matching_service.enrich_palmares_item(livre_data, calibre_index)
        except Exception:
            livre_data["calibre_in_library"] = False
            livre_data["calibre_read"] = None
            livre_data["calibre_rating"] = None
            livre_data["calibre_current_tags"] = None

        return livre_data
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# --- Refresh Babelio endpoints (Issue #189) ---


class ApplyRefreshRequest(BaseModel):
    """Données à appliquer lors du refresh Babelio."""

    titre: str | None = None
    editeur: str | None = None
    auteur_nom: str | None = None
    auteur_url_babelio: str | None = None


@app.post("/api/livres/{livre_id}/refresh-babelio", response_model=dict[str, Any])
async def refresh_livre_from_babelio(
    livre_id: str,
) -> dict[str, Any]:
    """Scrape Babelio et retourne une comparaison current vs babelio (Issue #189).

    Args:
        livre_id: ID du livre (MongoDB ObjectId)

    Returns:
        Dict avec current, babelio, changes_detected
    """
    # Validation ObjectId
    try:
        ObjectId(livre_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail="Livre non trouvé") from e

    # Récupérer le livre
    assert mongodb_service.livres_collection is not None
    livre = mongodb_service.livres_collection.find_one({"_id": ObjectId(livre_id)})
    if not livre:
        raise HTTPException(status_code=404, detail="Livre non trouvé")

    url_babelio = livre.get("url_babelio")
    if not url_babelio:
        raise HTTPException(
            status_code=400,
            detail="Ce livre n'a pas d'URL Babelio configurée",
        )

    # Récupérer l'auteur actuel
    auteur_id = livre.get("auteur_id")
    auteur = None
    if auteur_id:
        assert mongodb_service.auteurs_collection is not None
        auteur = mongodb_service.auteurs_collection.find_one(
            {
                "_id": auteur_id
                if isinstance(auteur_id, ObjectId)
                else ObjectId(auteur_id)
            }
        )

    # Issue #189: Résoudre le nom de l'éditeur (string ou via editeur_id)
    editeur_nom = livre.get("editeur", "")
    editeur_needs_migration = False
    if not editeur_nom and livre.get("editeur_id"):
        # Livre déjà migré: résoudre editeur_id -> nom
        assert mongodb_service.editeurs_collection is not None
        editeur_doc = mongodb_service.editeurs_collection.find_one(
            {"_id": livre["editeur_id"]}
        )
        if editeur_doc:
            editeur_nom = editeur_doc.get("nom", "")
    elif editeur_nom and not livre.get("editeur_id"):
        # Livre avec editeur string mais sans editeur_id -> migration nécessaire
        editeur_needs_migration = True

    current = {
        "titre": livre.get("titre", ""),
        "editeur": editeur_nom,
        "auteur_nom": auteur.get("nom", "") if auteur else "",
        "auteur_url_babelio": auteur.get("url_babelio") if auteur else None,
    }

    # Scraper Babelio (avec le cookie stocké côté serveur)
    try:
        babelio_titre = await babelio_service.fetch_full_title_from_url(url_babelio)
        babelio_editeur = await babelio_service.fetch_publisher_from_url(url_babelio)
        babelio_auteur_url = await babelio_service.fetch_author_url_from_page(
            url_babelio
        )
        babelio_auteur_nom = await babelio_service._scrape_author_from_book_page(
            url_babelio
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors du scraping Babelio: {e!s}",
        ) from e

    babelio = {
        "titre": babelio_titre,
        "editeur": babelio_editeur,
        "auteur_nom": babelio_auteur_nom,
        "auteur_url_babelio": babelio_auteur_url,
    }

    # Détecter les changements (valeurs ou migration structurelle)
    changes_detected = editeur_needs_migration or any(
        current.get(key) != babelio.get(key)
        for key in ("titre", "editeur", "auteur_nom", "auteur_url_babelio")
    )

    return {
        "status": "success",
        "livre_id": livre_id,
        "current": current,
        "babelio": babelio,
        "changes_detected": changes_detected,
        "editeur_needs_migration": editeur_needs_migration,
    }


@app.post("/api/livres/{livre_id}/apply-refresh", response_model=dict[str, Any])
async def apply_livre_refresh(
    livre_id: str, request: ApplyRefreshRequest
) -> dict[str, Any]:
    """Applique les modifications validées par l'utilisateur (Issue #189).

    Args:
        livre_id: ID du livre
        request: Données à appliquer

    Returns:
        Confirmation avec détails des mises à jour
    """
    # Validation ObjectId
    try:
        ObjectId(livre_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail="Livre non trouvé") from e

    # Récupérer le livre pour l'auteur_id
    assert mongodb_service.livres_collection is not None
    livre = mongodb_service.livres_collection.find_one({"_id": ObjectId(livre_id)})
    if not livre:
        raise HTTPException(status_code=404, detail="Livre non trouvé")

    auteur_id = livre.get("auteur_id")

    # Préparer les mises à jour du livre
    livre_updates: dict[str, Any] = {}
    editeur_created = False

    if request.titre:
        livre_updates["titre"] = request.titre

    if request.editeur:
        editeur_oid, editeur_created = mongodb_service.get_or_create_editeur(
            request.editeur
        )
        # Issue #189: editeur_id remplace editeur (string), pas de duplication
        # update_livre_from_refresh fera le $unset du champ editeur
        livre_updates["editeur_id"] = editeur_oid

    # Mettre à jour le livre si des changements existent
    if livre_updates:
        mongodb_service.update_livre_from_refresh(livre_id, livre_updates)

    # Mettre à jour l'auteur
    if auteur_id and (request.auteur_nom or request.auteur_url_babelio):
        auteur_id_str = str(auteur_id)
        mongodb_service.update_auteur_name_and_url(
            auteur_id_str,
            nom=request.auteur_nom,
            url_babelio=request.auteur_url_babelio,
        )
        if request.auteur_url_babelio:
            await _merge_if_author_url_taken(auteur_id_str, request.auteur_url_babelio)

    return {
        "status": "success",
        "livre_id": livre_id,
        "editeur_created": editeur_created,
    }


@app.get("/api/critiques", response_model=list[dict[str, Any]])
async def get_all_critiques() -> list[dict[str, Any]]:
    """Liste tous les critiques avec leurs statistiques (Issue #227).

    Returns:
        Liste triée par nom avec id, nom, animateur, variantes, nombre_avis, note_moyenne
    """
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        critiques = mongodb_service.get_all_critiques()
        return [
            {
                "id": str(c["_id"]),
                "nom": c.get("nom", ""),
                "animateur": c.get("animateur", False),
                "variantes": c.get("variantes", []),
                "nombre_avis": c.get("nombre_avis", 0),
                "note_moyenne": c.get("note_moyenne"),
            }
            for c in critiques
        ]
    except Exception as e:
        logger.error(f"Erreur get_all_critiques: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/critiques/merge", response_model=dict[str, Any])
async def merge_critiques(request: MergeCritiquesRequest) -> dict[str, Any]:
    """Fusionne deux critiques doublons (Issue #227).

    Le champ target_nom sert de confirmation obligatoire : il doit correspondre
    exactement au nom du critique target pour éviter les erreurs irréversibles.

    Args:
        request: source_id (à supprimer), target_id (à conserver), target_nom (confirmation)

    Returns:
        Dict avec merged_avis, deleted_critique, target_id

    Raises:
        400: Si source_id == target_id, ou si target_nom ne correspond pas
        404: Si source ou target introuvable
    """
    if request.source_id == request.target_id:
        raise HTTPException(
            status_code=400,
            detail="source_id et target_id doivent être différents",
        )

    if mongodb_service.critiques_collection is None:
        raise HTTPException(status_code=500, detail="Service MongoDB non disponible")

    try:
        from bson import ObjectId

        target = mongodb_service.critiques_collection.find_one(
            {"_id": ObjectId(request.target_id)}
        )
        if not target:
            raise HTTPException(status_code=404, detail="Critique target introuvable")

        source = mongodb_service.critiques_collection.find_one(
            {"_id": ObjectId(request.source_id)}
        )
        if not source:
            raise HTTPException(status_code=404, detail="Critique source introuvable")

        if target.get("nom") != request.target_nom:
            raise HTTPException(
                status_code=400,
                detail=f"Confirmation incorrecte : attendu '{target.get('nom')}', reçu '{request.target_nom}'",
            )

        result = mongodb_service.merge_critiques(request.source_id, request.target_id)
        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur merge_critiques: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/critique/{critique_id}", response_model=dict[str, Any])
async def get_critique_detail(critique_id: str) -> dict[str, Any]:
    """Récupère les détails d'un critique avec stats et oeuvres enrichies (Issue #191).

    Args:
        critique_id: ID du critique (MongoDB ObjectId)

    Returns:
        Dict avec critique_id, nom, animateur, variantes, nombre_avis,
        note_moyenne, note_distribution, coups_de_coeur, et oeuvres

    Raises:
        404: Si le critique n'existe pas
        500: En cas d'erreur serveur
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    # Validation du format ObjectId
    if len(critique_id) != 24:
        raise HTTPException(status_code=404, detail="Critique non trouvé")

    try:
        from bson import ObjectId

        # Vérifier que c'est un ObjectId valide
        ObjectId(critique_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail="Critique non trouvé") from e

    try:
        critique_data = mongodb_service.get_critique_detail(critique_id)
        if not critique_data:
            raise HTTPException(status_code=404, detail="Critique non trouvé")

        return critique_data
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# Nouveaux endpoints pour l'Issue #66 - Gestion des collections auteurs/livres


@app.get("/api/livres-auteurs/statistics", response_model=dict[str, Any])
async def get_livres_auteurs_statistics() -> dict[str, Any]:
    """Récupère les statistiques pour la page livres-auteurs (Issue #124: includes Babelio metrics)."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        # Utiliser stats_service qui contient toutes les métriques, y compris Babelio (Issue #124)
        stats = stats_service.get_cache_statistics()
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/livres-auteurs/auto-process-verified", response_model=dict[str, Any])
async def auto_process_verified_books(
    request: AutoProcessVerifiedRequest | None = None,
) -> dict[str, Any]:
    """Traite automatiquement les livres avec statut 'verified'.

    Si `cache_id` est fourni (Issue #282), ne traite que ce livre précis
    (bouton "Traiter" d'un livre donné). Sinon, traite tous les livres
    'verified' (auto-processing en arrière-plan).
    """
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        cache_id = request.cache_id if request else None
        result = collections_management_service.auto_process_verified_books(
            cache_id=cache_id
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/livres-auteurs/books/{status}", response_model=list[dict[str, Any]])
async def get_books_by_validation_status(status: str) -> list[dict[str, Any]]:
    """Récupère les livres par statut de validation."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        books = collections_management_service.get_books_by_validation_status(status)
        return books
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/livres-auteurs/validate-suggestion", response_model=dict[str, Any])
async def validate_suggestion(request: ValidateSuggestionRequest) -> dict[str, Any]:
    """Valide manuellement une suggestion d'auteur/livre."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        result = collections_management_service.handle_book_validation(
            request.model_dump()
        )
        # Comme le chemin verified : couverture et URL auteur (page en cache)
        if request.babelio_url and result.get("book_id") and result.get("author_id"):
            await _enrich_livre_from_babelio_page(
                result["book_id"],
                result["author_id"],
                request.babelio_url,
                expected_title=request.user_validated_title,
            )
        # livre validé, résumé corrigé : les Passages de l'émission sont
        # repérés de nouveau, hors de la boucle d'événements
        try:
            await asyncio.to_thread(passages_service.recalculer, request.episode_oid)
        except Exception as e:
            logger.error(f"Passages non recalculés pour {request.episode_oid}: {e}")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.delete(
    "/api/livres-auteurs/cache/episode/{episode_oid}", response_model=dict[str, Any]
)
async def delete_cache_by_episode(episode_oid: str) -> dict[str, Any]:
    """Rafraîchit le cache d'un épisode : supprime ses entrées non validées.

    Les entrées `status: "mongo"` (livres déjà en base) sont conservées et ne
    repassent pas par Babelio. Les autres livres du résumé reviennent sans
    statut au chargement suivant (`GET /api/livres-auteurs`).
    """
    try:
        deleted_count = (
            livres_auteurs_cache_service.delete_unvalidated_cache_by_episode(
                episode_oid
            )
        )
        return {"deleted_count": deleted_count, "episode_oid": episode_oid}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.delete("/api/livres-auteurs/cache/{cache_id}", response_model=dict[str, Any])
def delete_cache_entry(cache_id: str) -> dict[str, Any]:
    """Supprime une entrée de cache précise et écarte durablement son titre.

    Permet de retirer manuellement un livre détecté par erreur (mentionné
    en passant dans l'épisode, pas au programme) avant qu'il ne soit
    validé/créé en base livres/auteurs. Le titre du résumé rejoint le
    registre `avis_critiques.livres_ecartes` : ni l'extraction des avis ni
    un rafraîchissement du cache ne le recréent. Ne gère pas la suppression
    cascade d'un livre déjà créé en base (status == "mongo") — hors scope.
    """
    if len(cache_id) != 24 or not all(c in "0123456789abcdefABCDEF" for c in cache_id):
        raise HTTPException(status_code=404, detail="Entrée de cache non trouvée")

    try:
        object_id = ObjectId(cache_id)
        deleted_entry = livres_auteurs_cache_service.delete_cache_entry(object_id)
        if not deleted_entry:
            raise HTTPException(status_code=404, detail="Entrée de cache non trouvée")
        if deleted_entry.get("avis_critique_id") and deleted_entry.get("titre"):
            mongodb_service.add_livre_ecarte(
                deleted_entry["avis_critique_id"],
                deleted_entry["titre"],
                deleted_entry.get("auteur", ""),
            )
        return {"deleted": True, "cache_id": cache_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/livres-auteurs/rouvrir", response_model=dict[str, Any])
async def rouvrir_livre(request: RouvrirLivreRequest) -> dict[str, Any]:
    """Défait la validation d'un livre « Traité » : résumé, cache et lien à l'émission."""
    if len(request.cache_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in request.cache_id
    ):
        raise HTTPException(status_code=404, detail="Entrée de cache non trouvée")
    try:
        result = collections_management_service.rouvrir_livre(request.cache_id)
    except ValueError as e:
        raise HTTPException(
            status_code=404 if "non trouvée" in str(e) else 409, detail=str(e)
        ) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e
    entree = livres_auteurs_cache_service.get_cache_entry_by_id(
        ObjectId(request.cache_id)
    )
    if entree:
        try:
            await asyncio.to_thread(passages_service.recalculer, entree["episode_oid"])
        except Exception as e:
            logger.error(f"Passages non recalculés pour {entree['episode_oid']}: {e}")
    return result


@app.post("/api/livres-auteurs/ecarter", response_model=dict[str, Any])
def ecarter_livre_episode(request: EcarterLivreEpisodeRequest) -> dict[str, Any]:
    """« Supprimer » de la validation Babelio : écarte un titre de l'épisode.

    Fonctionne aussi pour un livre tout juste extrait du résumé, pas encore
    enregistré en cache (sans cache_id). Le titre rejoint le registre
    `avis_critiques.livres_ecartes` et ses entrées de cache non validées sont
    supprimées (Issue #380).
    """
    titre = request.titre.strip()
    if not titre:
        raise HTTPException(status_code=422, detail="Le titre est requis")
    avis_critiques = mongodb_service.get_critical_reviews_by_episode_oid(
        request.episode_oid
    )
    if not avis_critiques:
        raise HTTPException(
            status_code=404, detail="Aucun avis critique pour cet épisode"
        )
    livres_ecartes: list[dict[str, Any]] = []
    for avis_critique in avis_critiques:
        livres_ecartes = (
            mongodb_service.add_livre_ecarte(
                avis_critique["_id"], titre, request.auteur.strip()
            )
            or []
        )
    livres_auteurs_cache_service.delete_unvalidated_entries_by_title(
        request.episode_oid, titre
    )
    return {"livres_ecartes": _serialize_livres_ecartes(livres_ecartes)}


# Note: add_manual_book endpoint removed - functionality unified with validate_suggestion


@app.get("/api/authors", response_model=list[dict[str, Any]])
async def get_all_authors() -> list[dict[str, Any]]:
    """Récupère tous les auteurs de la collection."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        authors = collections_management_service.get_all_authors()
        return authors
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/books", response_model=list[dict[str, Any]])
async def get_all_books() -> list[dict[str, Any]]:
    """Récupère tous les livres de la collection."""
    # Vérification mémoire
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        books = collections_management_service.get_all_books()
        return books
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/books/duplicates/statistics", response_model=dict[str, Any])
async def get_duplicate_books_statistics() -> dict[str, Any]:
    """Récupère les statistiques des doublons de livres (Issue #178)."""
    try:
        stats = await duplicate_books_service.get_duplicate_statistics()
        return stats
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des stats doublons: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/books/duplicates/groups", response_model=list[dict[str, Any]])
async def get_duplicate_books_groups() -> list[dict[str, Any]]:
    """Récupère tous les groupes de doublons de livres (Issue #178).

    Utilise la détection insensible à la casse (Issue #267) : elle couvre
    aussi les doublons à casse identique (cas particulier), donc c'est la
    seule source nécessaire pour cette page.
    """
    try:
        groups = await duplicate_books_service.find_duplicate_groups_by_url_case_insensitive()
        return groups
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des groupes doublons: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/books/duplicates/merge", response_model=dict[str, Any])
async def merge_duplicate_books_group(
    request: MergeDuplicateGroupRequest,
) -> dict[str, Any]:
    """Fusionne un groupe de doublons (Issue #178)."""
    try:
        result = await duplicate_books_service.merge_duplicate_group(
            url_babelio=request.url_babelio,
            book_ids=request.book_ids,
        )

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["error"])

        return {
            "status": "success",
            "message": "Groupe fusionné avec succès",
            "result": result,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la fusion du groupe: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/books/duplicates/merge/batch")
async def merge_duplicate_books_batch(request: MergeBatchRequest) -> Response:
    """Fusionne en batch tous les groupes de doublons (Issue #178)."""
    try:

        async def event_generator() -> AsyncGenerator[str, None]:
            """Générateur d'événements Server-Sent Events."""
            async for event in duplicate_books_service.merge_batch(
                skip_list=request.skip_list
            ):
                yield f"data: {event}\n\n"

        return Response(
            content=event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
    except Exception as e:
        logger.error(f"Erreur lors du batch merge: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# ========== DUPLICATE AUTHORS ENDPOINTS (Issue #178) ==========


@app.get("/api/authors/duplicates/statistics", response_model=dict[str, Any])
async def get_duplicate_authors_statistics() -> dict[str, Any]:
    """Récupère les statistiques des doublons d'auteurs (Issue #178)."""
    try:
        stats = await duplicate_books_service.get_duplicate_authors_statistics()
        return stats
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des stats doublons auteurs: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/authors/duplicates/groups", response_model=list[dict[str, Any]])
async def get_duplicate_authors_groups() -> list[dict[str, Any]]:
    """Récupère tous les groupes d'auteurs en doublon (Issue #178)."""
    try:
        groups = await duplicate_books_service.find_duplicate_authors_by_url()
        return groups
    except Exception as e:
        logger.error(
            f"Erreur lors de la récupération des groupes doublons auteurs: {e}"
        )
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/authors/duplicates/merge", response_model=dict[str, Any])
async def merge_duplicate_authors_group(
    request: MergeDuplicateAuthorsRequest,
) -> dict[str, Any]:
    """Fusionne un groupe d'auteurs en doublon (Issue #178)."""
    try:
        result = await duplicate_books_service.merge_duplicate_authors(
            url_babelio=request.url_babelio,
            auteur_ids=request.auteur_ids,
        )

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["error"])

        return {
            "status": "success",
            "message": "Groupe d'auteurs fusionné avec succès",
            "result": result,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la fusion du groupe d'auteurs: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/stats", response_model=dict[str, Any])
async def get_cache_statistics() -> dict[str, Any] | JSONResponse:
    """Récupère les statistiques de base du cache livres/auteurs."""
    try:
        return stats_service.get_cache_statistics()
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/stats/detailed", response_model=list[dict[str, Any]])
async def get_detailed_breakdown() -> list[dict[str, Any]] | JSONResponse:
    """Récupère la répartition détaillée par biblio_verification_status."""
    try:
        result = stats_service.get_detailed_breakdown()
        return list(result) if result else []
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/stats/recent", response_model=list[dict[str, Any]])
async def get_recent_processed_books(
    limit: int = 10,
) -> list[dict[str, Any]] | JSONResponse:
    """Récupère les livres récemment auto-traités."""
    try:
        result = stats_service.get_recent_processed_books(limit)
        return list(result) if result else []
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/stats/summary")
async def get_human_readable_summary() -> Response:
    """Récupère un résumé lisible des statistiques."""
    try:
        summary = stats_service.get_human_readable_summary()
        return Response(content=summary, media_type="text/plain; charset=utf-8")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/stats/validation", response_model=list[dict[str, Any]])
async def get_validation_status_breakdown() -> list[dict[str, Any]] | JSONResponse:
    """Récupère la répartition par validation_status."""
    try:
        result = stats_service.get_validation_status_breakdown()
        return list(result) if result else []
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# Endpoint Palmarès (Issue #195, enrichissement Calibre Issue #199)
@app.get("/api/palmares", response_model=dict[str, Any])
async def get_palmares(page: int = 1, limit: int = 30) -> dict[str, Any] | JSONResponse:
    """Get books ranked by average rating (descending).

    Returns paginated list of books with at least 2 reviews,
    sorted by average rating. Enriched with Calibre data when available.
    """
    try:
        result = mongodb_service.get_palmares(page=page, limit=limit)
        calibre_index = calibre_matching_service.get_calibre_index()
        for item in result["items"]:
            calibre_matching_service.enrich_palmares_item(item, calibre_index)
        return result
    except Exception as e:
        logger.error(f"Error getting palmares: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# Endpoint recommandations par collaborative filtering (Issue #222)
@app.get("/api/recommendations/me", response_model=list[dict[str, Any]])
async def get_recommendations(
    top_n: int = 20, min_critiques: int = 2
) -> list[dict[str, Any]]:
    """Recommandations de livres par collaborative filtering SVD.

    Combine les avis du Masque & la Plume (matrice critique×livre) avec
    les notes personnelles Calibre pour recommander les livres non lus.

    Score hybride : 0.7 × SVD + 0.3 × moyenne Masque

    Args:
        top_n: Nombre de recommandations à retourner (défaut: 20)
        min_critiques: Nombre minimum de critiques requis par livre (défaut: 2).
            Passer 1 pour inclure les livres notés par un seul critique.

    Returns:
        Liste de dicts avec rank, livre_id, titre, auteur_id, auteur_nom,
        score_hybride, svd_predict, masque_mean, masque_count, plus le statut
        Calibre (calibre_in_library, calibre_read, calibre_rating,
        calibre_current_tags).
    """
    try:
        recommendations = recommendation_service.get_recommendations(
            top_n=top_n, min_critiques_per_livre=min_critiques
        )
    except Exception as e:
        logger.error(f"Error getting recommendations: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e

    # Issue #325: statut de possession Calibre (◯ / ✓ Lu / lien Anna's Archive)
    try:
        calibre_index = calibre_matching_service.get_calibre_index()
        for item in recommendations:
            calibre_matching_service.enrich_palmares_item(item, calibre_index)
    except Exception as e:
        logger.warning(f"Enrichissement Calibre des recommandations impossible: {e}")
        for item in recommendations:
            item["calibre_in_library"] = False
            item["calibre_read"] = None
            item["calibre_rating"] = None
            item["calibre_current_tags"] = None

    return recommendations


# Endpoint pour la configuration Anna's Archive (Issue #188)
@app.get("/api/config/annas-archive-url")
async def get_annas_archive_url() -> dict[str, str]:
    """Get the current Anna's Archive base URL.

    Priority:
    1. Environment variable (ANNAS_ARCHIVE_URL) + health check
    2. Wikipedia scraping (cached 24h) + health check
    3. Hardcoded default

    Returns:
        {"url": "https://fr.annas-archive.se"}
    """
    try:
        url = await annas_archive_url_service.get_url()
        return {"url": url}
    except Exception as e:
        logger.error(f"Error getting Anna's Archive URL: {e}")
        # Fallback to hardcoded default
        return {"url": "https://fr.annas-archive.li"}


# Endpoints pour la migration Babelio (Issue #124)
@app.get("/api/babelio-migration/status")
async def get_migration_status() -> dict[str, Any]:
    """Récupère le statut de la migration Babelio."""
    return babelio_migration_service.get_migration_status()


@app.get("/api/babelio-migration/problematic-cases")
async def get_problematic_cases() -> list[dict[str, Any]]:
    """Récupère la liste des cas problématiques de la migration."""
    return babelio_migration_service.get_problematic_cases()


@app.post("/api/babelio-migration/accept-suggestion")
async def accept_suggestion(request: AcceptSuggestionRequest) -> JSONResponse:
    """Accepte la suggestion Babelio et met à jour MongoDB."""
    try:
        success = babelio_migration_service.accept_suggestion(
            livre_id=request.livre_id,
            babelio_url=request.babelio_url,
            babelio_author_url=request.babelio_author_url,
            corrected_title=request.corrected_title,
        )

        if success:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"Suggestion acceptée pour livre {request.livre_id}",
                },
            )
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Livre non trouvé"},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.get("/api/babelio-migration/covers/pending")
async def get_pending_covers() -> list[dict[str, Any]]:
    """Retourne les livres ayant url_babelio mais pas encore de url_cover (Issue #238)."""
    return babelio_migration_service.get_books_pending_covers()


@app.post("/api/babelio-migration/covers/save")
async def save_cover_url(request: SaveCoverUrlRequest) -> JSONResponse:
    """Sauvegarde l'URL de couverture d'un livre dans MongoDB (Issue #238)."""
    try:
        success = babelio_migration_service.save_cover_url(
            livre_id=request.livre_id,
            url_cover=request.url_cover,
        )

        if success:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"Couverture sauvegardée pour livre {request.livre_id}",
                },
            )
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Livre non trouvé"},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.get("/api/babelio-migration/covers/mismatch")
async def get_cover_mismatch_cases() -> list[dict[str, Any]]:
    """Retourne les livres avec cover_mismatch_page_title (à traiter manuellement, Issue #238)."""
    return babelio_migration_service.get_cover_mismatch_cases()


@app.post("/api/babelio-migration/covers/save-mismatch")
async def save_cover_mismatch(request: SaveCoverMismatchRequest) -> JSONResponse:
    """Sauvegarde un cas mismatch de couverture pour traitement manuel (Issue #238)."""
    try:
        success = babelio_migration_service.save_cover_mismatch(
            livre_id=request.livre_id,
            page_title=request.page_title,
            cover_url_found=request.cover_url_found,
        )
        if success:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"Mismatch sauvegardé pour livre {request.livre_id}",
                },
            )
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Livre non trouvé"},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/babelio-migration/covers/clear-mismatch")
async def clear_cover_mismatch(request: SaveCoverMismatchRequest) -> JSONResponse:
    """Efface le cover_mismatch_page_title d'un livre (cas traité manuellement, Issue #238)."""
    try:
        success = babelio_migration_service.clear_cover_mismatch(
            livre_id=request.livre_id
        )
        if success:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"Mismatch effacé pour livre {request.livre_id}",
                },
            )
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Livre non trouvé"},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/babelio/extract-cover-url")
async def extract_cover_url(request: ExtractCoverUrlRequest) -> JSONResponse:
    """Extrait l'URL de couverture depuis une page Babelio (proxy server-side, Issue #238)."""
    try:
        result = await babelio_service.fetch_cover_url_from_babelio_page(
            request.babelio_url,
            expected_title=request.expected_title,
        )
        if isinstance(result, str) and result.startswith("TITLE_MISMATCH:"):
            rest = result[len("TITLE_MISMATCH:") :]
            page_title, cover_url_found = (
                rest.split("|", 1) if "|" in rest else (rest, "")
            )
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "url_cover": None,
                    "title_mismatch": True,
                    "page_title": page_title,
                    "cover_url_found": cover_url_found or None,
                },
            )
        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "url_cover": result,
                "title_mismatch": False,
            },
        )
    except Exception as e:
        blocked = _babelio_blocked_response(e)
        if blocked is not None:
            return blocked
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


# ── Babelio control endpoints (Issue #254) ───────────────────────────────────


@app.get("/api/babelio/status")
async def get_babelio_status(live_check: bool = False) -> dict[str, Any]:
    """Retourne l'état du service Babelio: cache, requêtes récentes, dernier statut.

    Si live_check=true, lance d'abord un essai de connexion TCP vers Babelio
    (probe_reachability, sans TLS ni HTTP) : il dit si l'IP est bannie sans
    rien envoyer que Babelio puisse journaliser. Réservé à un déclenchement
    explicite (bouton "Rafraîchir"), jamais au polling automatique du frontend.
    """
    if live_check:
        await babelio_service.probe_reachability(timeout_sec=PROBE_TIMEOUT_SEC)

    recent = babelio_service.get_recent_requests()
    cache_entries = 0
    cache_service = getattr(babelio_service, "cache_service", None)
    if cache_service is not None:
        import contextlib

        with contextlib.suppress(Exception):
            cache_entries = len(cache_service.list_entries())

    # Determine overall status from most recent non-cache request
    overall = "unknown"
    last_real = next((r for r in recent if not r.get("cache_hit")), None)
    if last_real is None:
        overall = "unknown"
    elif last_real["status_code"] == 403:
        overall = "blocked_403"
    elif last_real["status_code"] == 200:
        # Check if captcha (status 200 but we detected a captcha challenge)
        overall = "captcha" if last_real.get("captcha") else "ok"
    else:
        overall = "degraded"
    # Un 403 « Vérification de sécurité » se règle en se connectant à Babelio,
    # pas en renouvelant le cookie : on le distingue d'un 403 ordinaire.
    if babelio_service.get_circuit_reason() == CIRCUIT_REASON_CAPTCHA:
        overall = "captcha"

    cache_ttl_hours = getattr(cache_service, "ttl_hours", None)
    # Âge du cookie serveur : la seule référence pour savoir s'il est encore
    # utilisable (le navigateur ne garde plus de cookie).
    cookie_age_sec = babelio_service.get_cookie_age_sec()
    cookie_max_age_sec = babelio_service.cookie_max_age_sec

    return {
        "overall": overall,
        "cookie_active": bool(babelio_service.get_cookie()),
        "cookie_source": babelio_service.get_cookie_source(),
        "cookie_age_sec": (
            round(cookie_age_sec, 1) if cookie_age_sec is not None else None
        ),
        "cookie_max_age_sec": cookie_max_age_sec,
        "cookie_expired": (
            cookie_age_sec is not None and cookie_age_sec >= cookie_max_age_sec
        ),
        "cookie_anonymous": babelio_service.get_cookie_anonymous(),
        "cookie_browser_not_firefox": (
            babelio_service.get_cookie_browser_not_firefox()
        ),
        "browser_user_agent": babelio_service.get_browser_identity()["user_agent"],
        "browser_accept_language": babelio_service.get_browser_identity()[
            "accept_language"
        ],
        "circuit_open": bool(getattr(babelio_service, "_circuit_open", False)),
        "circuit_reason": babelio_service.get_circuit_reason(),
        "last_probe": babelio_service.get_last_probe(),
        "cache_entries": cache_entries,
        "recent_requests_count": len(recent),
        "min_interval_sec": getattr(babelio_service, "min_interval", 2.0),
        "cache_ttl_hours": cache_ttl_hours,
    }


@app.post("/api/babelio/probe")
async def probe_babelio() -> dict[str, Any]:
    """Essai TCP court (sans HTTP) avant un traitement Babelio.

    Si l'IP est bannie, l'appelant s'arrête aussitôt au lieu d'attendre le
    timeout de la première requête.
    """
    result = await babelio_service.probe_reachability(
        timeout_sec=PRECHECK_PROBE_TIMEOUT_SEC
    )
    return {
        "reachable": result == "reachable",
        "circuit_open": bool(getattr(babelio_service, "_circuit_open", False)),
        "circuit_reason": babelio_service.get_circuit_reason(),
    }


@app.post("/api/babelio/cookie")
async def set_babelio_cookie(request: Request) -> dict[str, Any]:
    """Stocke le cookie Babelio côté serveur pour toutes les requêtes Babelio."""
    body = await request.json()
    cookie = body.get("cookie") or None
    if cookie is not None:
        try:
            cookie = normalize_cookie_header(cookie)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
    # Cette requête part du navigateur qui vient de récupérer le cookie : ses
    # en-têtes sont ceux pour lesquels Babelio a ouvert la session.
    babelio_service.set_cookie(
        cookie,
        user_agent=request.headers.get("user-agent"),
        accept_language=request.headers.get("accept-language"),
        # Seul le relai se déclare ; jamais par le User-Agent, rejoué vers Babelio
        source="relay" if body.get("source") == "relay" else None,
    )
    # Pas de refus : un cookie anonyme passe parfois, mais l'utilisateur est prévenu
    warning = (
        BABELIO_ANONYMOUS_COOKIE_WARNING
        if cookie and is_anonymous_cookie(cookie)
        else None
    )
    # Empreinte Firefox + User-Agent d'un autre navigateur : prévenir sans refuser
    browser_warning = (
        BABELIO_NON_FIREFOX_WARNING
        if babelio_service.get_cookie_browser_not_firefox()
        else None
    )
    return {
        "ok": True,
        "cookie_active": bool(cookie),
        "warning": warning,
        "browser_warning": browser_warning,
        "circuit_open": bool(getattr(babelio_service, "_circuit_open", False)),
        "circuit_reason": babelio_service.get_circuit_reason(),
    }


@app.delete("/api/babelio/cookie")
async def clear_babelio_cookie() -> dict[str, Any]:
    """Efface le cookie Babelio stocké côté serveur."""
    babelio_service.set_cookie(None)
    return {"ok": True, "cookie_active": False}


@app.get("/api/babelio/cache/entries")
async def get_babelio_cache_entries() -> list[dict[str, Any]]:
    """Retourne la liste des entrées du cache Babelio (triées par date, la plus récente d'abord)."""
    cache_service = getattr(babelio_service, "cache_service", None)
    if cache_service is None:
        return []
    try:
        return list(cache_service.list_entries())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/babelio/cache/{entry_id}")
async def delete_babelio_cache_entry(entry_id: str) -> dict[str, Any]:
    """Invalide une entrée spécifique du cache Babelio par son identifiant."""
    cache_service = getattr(babelio_service, "cache_service", None)
    if cache_service is None:
        raise HTTPException(status_code=503, detail="Cache service non disponible")
    deleted = cache_service.invalidate(entry_id)
    if not deleted:
        raise HTTPException(
            status_code=404, detail=f"Entrée cache '{entry_id}' non trouvée"
        )
    return {"deleted": True, "entry_id": entry_id}


@app.delete("/api/babelio/cache")
async def delete_all_babelio_cache() -> dict[str, Any]:
    """Invalide toutes les entrées du cache Babelio."""
    cache_service = getattr(babelio_service, "cache_service", None)
    if cache_service is None:
        raise HTTPException(status_code=503, detail="Cache service non disponible")
    try:
        count = cache_service.invalidate_all()
        return {"deleted_count": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/babelio/blocked-responses")
def get_babelio_blocked_responses() -> list[dict[str, Any]]:
    """Dernières réponses 403 de Babelio, pour comprendre un refus.

    En-têtes reçus, début du corps (refus sec, défi anti-robots, message…) et
    en-têtes envoyés, cookie masqué. Lecture seule : aucune requête à Babelio.
    """
    return babelio_service.get_blocked_responses()


@app.get("/api/babelio/requests/recent")
async def get_babelio_recent_requests() -> list[dict[str, Any]]:
    """Retourne les dernières requêtes Babelio (max 50, les plus récentes en premier)."""
    return babelio_service.get_recent_requests()


# ── End of Babelio control endpoints ──────────────────────────────────────────


# ── RSS Masque Et La Plume sync endpoints (Issue #295) ────────────────────────


@app.post("/api/rss/sync")
async def trigger_rss_sync(request: TriggerRssSyncRequest) -> dict[str, Any]:
    """Déclenche une synchronisation RSS Le Masque et la Plume.

    Appelé par le workflow n8n (trigger="api") ou par le bouton UI
    "🔄 Rafraîchir Episodes" (trigger="manual"). Synchrone : retourne le
    résumé du run une fois terminé (faible volume, 0 ou 1 épisode/semaine).
    """
    try:
        return await rss_sync_service.sync(trigger=request.trigger)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/rss/logs")
async def get_rss_sync_logs(limit: int = 50) -> list[dict[str, Any]]:
    """Historique des runs de synchronisation RSS, plus récent en premier."""
    try:
        return mongodb_service.get_rss_download_logs(limit=limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/rss/logs/{log_id}")
async def get_rss_sync_log_detail(log_id: str) -> dict[str, Any]:
    """Détail d'un run de synchronisation RSS."""
    log = mongodb_service.get_rss_download_log_by_id(log_id)
    if not log:
        raise HTTPException(status_code=404, detail="Log non trouvé")
    return log


@app.post("/api/episodes/from-radiofrance-page")
async def add_episode_from_radiofrance_page(
    request: AddEpisodeFromRadiofrancePageRequest,
) -> dict[str, Any]:
    """Ajoute une émission absente du flux RSS depuis sa page radiofrance.fr.

    Synchrone : lit la page, vérifie durée et doublon, télécharge l'audio,
    puis insère l'épisode. Les refus gardent leur statut (400 URL invalide,
    409 doublon, 422 séquence trop courte, 502 page ou audio inaccessible).
    """
    try:
        return await manual_episode_service.add_from_radiofrance_page(request.url)
    except Exception as e:
        # Comparaison par nom : voir CLAUDE.md, imports `src.` vs sans préfixe
        if type(e).__name__ == "ManualEpisodeError":
            raise HTTPException(
                status_code=e.status_code,  # type: ignore[attr-defined]
                detail=e.message,  # type: ignore[attr-defined]
            ) from e
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


TYPES_AUDIO = {".m4a": "audio/mp4", ".mp3": "audio/mpeg"}


@app.get("/api/episodes/{episode_id}/audio")
def get_audio_episode(episode_id: str) -> FileResponse:
    """L'audio de l'épisode, tel quel, pour écouter ses Passages dans lmelp.

    Lu en réseau local, sans clé (la clé d'écoute ne sert qu'à lmelp-mobile).
    Range permet au lecteur de ne charger que le Passage ; aucune copie n'est
    gardée par le navigateur. Un chemin qui sort du dossier audio est refusé.
    """
    if not ObjectId.is_valid(episode_id):
        raise HTTPException(status_code=404, detail="Épisode non trouvé")
    episode = mongodb_service.get_episode_by_id(episode_id)
    if not episode or not episode.get("audio_rel_filename"):
        raise HTTPException(status_code=404, detail="Audio non trouvé")
    dossier = Path(settings.audio_storage_path).resolve()
    fichier = (dossier / episode["audio_rel_filename"]).resolve()
    if dossier not in fichier.parents or not fichier.is_file():
        raise HTTPException(status_code=404, detail="Fichier audio absent")
    return FileResponse(
        fichier,
        media_type=TYPES_AUDIO.get(fichier.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/episodes/{episode_id}/passages")
def get_passages_episode(episode_id: str, segments: bool = True) -> dict[str, Any]:
    """Segments, Passages et livres sans Passage d'un épisode.

    `segments=false` omet la transcription horodatée (lecteur des fiches).
    """
    try:
        return passages_service.passages_de(episode_id, avec_segments=segments)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


class DebutPassageRequest(BaseModel):
    debut_ms: int


class FinPassageRequest(BaseModel):
    fin_ms: int


def _corriger_passage(action: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Applique une correction de Passage : 404 inconnu, 422 refusée."""
    try:
        return action()
    except Exception as e:
        # Comparaison par nom : voir CLAUDE.md, imports `src.` vs sans préfixe
        if type(e).__name__ == "PassageInconnuError":
            raise HTTPException(status_code=404, detail="Passage non trouvé") from e
        if type(e).__name__ == "EmissionInconnueError":
            raise HTTPException(status_code=404, detail="Émission non trouvée") from e
        if type(e).__name__ == "CorrectionRefuseeError":
            raise HTTPException(status_code=422, detail=str(e)) from e
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# ------------------------------------------------ signalements (US 12 à 21)


@app.post("/api/signalements", status_code=201)
def creer_signalement(
    corps: Annotated[dict[str, Any], Body()],
    x_lmelp_source: str | None = Header(default=None),
) -> dict[str, str]:
    """Signalement anonyme d'un Passage mal découpé, depuis le lecteur de lmelp
    ou depuis lmelp-mobile (relayé par lmelp-streaming, `X-Lmelp-Source: mobile`).
    400 corps invalide, 404 pas de Passage pour cet épisode et ce livre."""
    from pydantic import ValidationError

    from .services.signalements_service import (
        NouveauSignalement,
        PassageIntrouvableError,
        signalements_service,
    )

    try:
        demande = NouveauSignalement.model_validate(corps)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail="Signalement invalide") from e
    try:
        signalements_service.creer(demande, source=x_lmelp_source or "web")
    except PassageIntrouvableError as e:
        raise HTTPException(
            status_code=404, detail="Pas de Passage pour cet épisode et ce livre"
        ) from e
    return {"statut": "enregistre"}


@app.get("/api/signalements/compte")
def compter_signalements() -> dict[str, int]:
    """Nombre de signalements ouverts (tuile « Passages signalés »)."""
    from .services.signalements_service import signalements_service

    return {"ouverts": signalements_service.compte_ouverts()}


@app.get("/api/signalements")
def lister_signalements() -> list[dict[str, Any]]:
    """Signalements ouverts, avec les bornes écoutées et les bornes actuelles."""
    from .services.signalements_service import signalements_service

    return signalements_service.ouverts()


@app.post("/api/signalements/{signalement_id}/rejeter")
def rejeter_signalement(signalement_id: str) -> dict[str, str]:
    """Clôt un signalement sans corriger le Passage."""
    from .services.signalements_service import (
        SignalementDejaClosError,
        SignalementInconnuError,
        signalements_service,
    )

    try:
        signalements_service.rejeter(signalement_id)
    except SignalementInconnuError as e:
        raise HTTPException(status_code=404, detail="Signalement inconnu") from e
    except SignalementDejaClosError as e:
        raise HTTPException(status_code=409, detail="Signalement déjà clos") from e
    return {"statut": "rejete"}


# ---------------------------------------------- clé d'écoute (ADR 0003)


@app.get("/api/cle-ecoute/verifier", status_code=204)
def verifier_cle_ecoute(
    x_lmelp_cle: str | None = Header(default=None),
    cle: str | None = Query(default=None),
) -> Response:
    """Sous-requête `auth_request` de lmelp-streaming : 204 si la clé est la
    bonne (en-tête `X-Lmelp-Cle` ou `?cle=`, transmis par nginx), 403 sinon."""
    from .services.cle_ecoute_service import cle_ecoute_service

    if cle_ecoute_service.est_valide(x_lmelp_cle or cle):
        return Response(status_code=204)
    return Response(status_code=403)


@app.post("/api/cle-ecoute/invalider")
def invalider_cle_ecoute() -> dict[str, Any]:
    """Remplace la clé d'écoute : l'ancienne est refusée aussitôt."""
    from .services.cle_ecoute_service import cle_ecoute_service

    return cle_ecoute_service.invalider()


@app.get("/api/cle-ecoute")
def lire_cle_ecoute() -> dict[str, Any]:
    """Clé d'écoute, date de création et dates des changements, pour
    la page « lmelp-mobile » (réseau local)."""
    from .services.cle_ecoute_service import cle_ecoute_service

    return cle_ecoute_service.lire()


# ---------------------------------------------- applis et extensions


@app.get("/api/applis/lmelp-mobile")
async def lire_version_mobile() -> dict[str, Any]:
    """Dernière version publiée de lmelp-mobile et lien de son APK. 503 si GitHub
    n'a pas répondu et qu'aucune version n'est encore connue."""
    from .services.applis_service import applis_service

    version = await applis_service.derniere_version_mobile()
    if version is None:
        raise HTTPException(status_code=503, detail="Dernière version introuvable")
    return version


@app.get("/api/applis/plugin-calibre")
def lire_version_plugin_calibre() -> dict[str, str]:
    """Version du plugin Calibre que sert lmelp."""
    from .services import plugin_calibre_service

    return {"version": plugin_calibre_service.version()}


@app.get("/api/applis/plugin-calibre/livres")
def lire_livres_plugin_calibre() -> dict[str, list[dict[str, Any]]]:
    """Livres associés de la bibliothèque virtuelle, avec lien Babelio et score.

    503 si Calibre ou MongoDB n'a pas pu être lu : jamais une liste vide.
    Synchrone : le calcul des scores occupe un thread, pas la boucle asyncio.
    """
    from .services.livres_plugin_calibre_service import livres_pour_le_plugin

    try:
        livres = livres_pour_le_plugin(calibre_matching_service, recommendation_service)
    except DonneesIndisponiblesError as e:
        logger.error(f"Livres du plugin Calibre: {e}")
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        logger.exception("Livres du plugin Calibre: calcul impossible")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e
    return {"livres": livres}


@app.get("/api/applis/plugin-calibre/zip")
def telecharger_plugin_calibre(adresse: str) -> Response:
    """ZIP du plugin Calibre. `adresse` : celle de lmelp vue par le navigateur, que
    le backend ne peut pas déduire derrière le nginx du frontend."""
    from .services import plugin_calibre_service

    try:
        contenu = plugin_calibre_service.construire_zip(adresse)
    except plugin_calibre_service.AdresseInvalideError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    nom = f"lmelp-{plugin_calibre_service.version()}.zip"
    return Response(
        content=contenu,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{nom}"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/passages/statuts")
def get_statuts_passages() -> dict[str, str]:
    """Pastille de chaque émission qui a des Segments : valide ou a_verifier."""
    try:
        return passages_service.statuts()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/passages/rattraper-livres")
def rattraper_livres_des_passages() -> dict[str, int]:
    """Pose `livre_oid` sur les Passages de toutes les émissions qui n'en ont
    pas, quand leur livre est en base (l'export lmelp-mobile le lit en base)."""
    try:
        return {"mis_a_jour": passages_service.rattraper_livres()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/episodes/{episode_id}/passages/validation")
def valider_passages(episode_id: str) -> dict[str, Any]:
    """Les Passages de l'émission sont vérifiés (🟢)."""
    return _corriger_passage(lambda: correction_passages.valider(episode_id))


@app.delete("/api/episodes/{episode_id}/passages/validation")
def retirer_validation_passages(episode_id: str) -> dict[str, Any]:
    """Retire la validation des Passages de l'émission (🟠)."""
    return _corriger_passage(lambda: correction_passages.retirer_validation(episode_id))


@app.patch("/api/passages/{passage_id}/debut")
def deplacer_debut_passage(
    passage_id: str, request: DebutPassageRequest
) -> dict[str, Any]:
    """Pose le début d'un Passage ; la fin du précédent suit s'ils se touchaient."""
    return _corriger_passage(
        lambda: correction_passages.deplacer_debut(passage_id, request.debut_ms)
    )


@app.patch("/api/passages/{passage_id}/fin")
def deplacer_fin_passage(passage_id: str, request: FinPassageRequest) -> dict[str, Any]:
    """Pose la fin d'un Passage ; le début du suivant suit s'ils se touchaient."""
    return _corriger_passage(
        lambda: correction_passages.deplacer_fin(passage_id, request.fin_ms)
    )


@app.post("/api/passages/{passage_id}/supprimer")
def supprimer_passage(passage_id: str) -> dict[str, Any]:
    """Retire un Passage (gardé : un recalcul ne le recrée pas)."""
    return _corriger_passage(lambda: correction_passages.supprimer(passage_id))


@app.post("/api/passages/{passage_id}/restaurer")
def restaurer_passage(passage_id: str) -> dict[str, Any]:
    """Rend un Passage supprimé."""
    return _corriger_passage(lambda: correction_passages.restaurer(passage_id))


@app.post("/api/episodes/{episode_id}/passages/rejouer")
def rejouer_auto_reperage(episode_id: str) -> dict[str, Any]:
    """Rejoue l'auto-repérage des Passages de l'émission."""
    return _corriger_passage(lambda: correction_passages.rejouer(episode_id))


class DeposerLivreRequest(BaseModel):
    titre: str
    critique: str | None = None  # citation visée si le livre est cité plusieurs fois
    debut_ms: int
    fin_ms: int


class OccuperRequest(BaseModel):
    mode: Literal["tout", "tete", "fin"]


@app.post("/api/episodes/{episode_id}/passages")
def deposer_livre(episode_id: str, request: DeposerLivreRequest) -> dict[str, Any]:
    """Place un livre sans Passage sur un trou de l'émission."""
    return _corriger_passage(
        lambda: correction_passages.deposer(
            episode_id,
            request.titre,
            request.debut_ms,
            request.fin_ms,
            request.critique,
        )
    )


@app.patch("/api/passages/{passage_id}/occuper")
def occuper_trou(passage_id: str, request: OccuperRequest) -> dict[str, Any]:
    """Un livre placé prend tout le trou, ou sa première ou sa dernière partie."""
    return _corriger_passage(
        lambda: correction_passages.occuper(passage_id, request.mode)
    )


@app.post("/api/passages/{passage_id}/remettre")
def remettre_a_placer(passage_id: str) -> dict[str, Any]:
    """Reprend un livre placé à la main : il redevient à placer."""
    return _corriger_passage(lambda: correction_passages.remettre(passage_id))


@app.post("/api/passages/{passage_id}/lier")
def lier_passage(passage_id: str) -> dict[str, Any]:
    """Le livre partage le Passage du suivant (présentés d'un seul tenant)."""
    return _corriger_passage(lambda: correction_passages.lier(passage_id))


@app.post("/api/passages/{passage_id}/delier")
def delier_passage(passage_id: str) -> dict[str, Any]:
    """Le livre ne partage plus de Passage : il redevient à placer."""
    return _corriger_passage(lambda: correction_passages.delier(passage_id))


@app.post("/api/passages/{passage_id}/figer")
def figer_passage(passage_id: str) -> dict[str, Any]:
    """Fige les deux bornes d'un Passage : plus rien ne les déplace."""
    return _corriger_passage(lambda: correction_passages.figer(passage_id))


@app.post("/api/passages/{passage_id}/defiger")
def defiger_passage(passage_id: str) -> dict[str, Any]:
    """Rend un Passage figé de nouveau corrigeable."""
    return _corriger_passage(lambda: correction_passages.defiger(passage_id))


class PassagesResumeRequest(BaseModel):
    livre_ids: list[str] = Field(max_length=1000)


@app.post("/api/livres/passages-resume")
def post_passages_resume(request: PassagesResumeRequest) -> dict[str, list[Any]]:
    """Les Passages de plusieurs livres en un appel, par date (liste vide si un
    livre n'en a pas). Déclarée avant les routes paramétriques `/api/livres/{id}`."""
    try:
        return passages_service.passages_des_livres(request.livre_ids)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/livres/{livre_id}/passages")
def get_passages_livre(livre_id: str) -> dict[str, Any]:
    """Les Passages d'un livre dans ses émissions, et les émissions où il n'en
    a pas, avec la raison."""
    if not ObjectId.is_valid(livre_id):
        raise HTTPException(status_code=404, detail="Livre non trouvé")
    try:
        return passages_service.passages_du_livre(livre_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.get("/api/pap/remises")
def get_pap_remises_a_integrer() -> list[dict[str, Any]]:
    """Remises livrées par lmelp-pap pas encore intégrées, plus récentes d'abord."""
    try:
        return pap_remises_service.list_a_integrer()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.post("/api/pap/remises/integrer")
async def integrer_pap_remise(request: IntegrerRemisePapRequest) -> dict[str, Any]:
    """Fait d'une remise livrée un épisode, puis lance sa transcription PGX.

    Refus : 404 remise inconnue, 409 déjà intégrée, 422 fichier absent ou
    empreinte SHA-256 différente de la fiche.
    """
    try:
        return await pap_remises_service.integrer(request.remise_id)
    except Exception as e:
        # Comparaison par nom : voir CLAUDE.md, imports `src.` vs sans préfixe
        if type(e).__name__ == "PapRemiseError":
            raise HTTPException(
                status_code=e.status_code,  # type: ignore[attr-defined]
                detail=e.message,  # type: ignore[attr-defined]
            ) from e
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


# ── End of RSS Masque Et La Plume sync endpoints ──────────────────────────────


@app.post("/api/babelio-migration/mark-not-found")
async def mark_not_found(request: MarkNotFoundRequest) -> JSONResponse:
    """Marque un livre ou auteur comme non trouvé sur Babelio."""
    try:
        success = babelio_migration_service.mark_as_not_found(
            item_id=request.item_id,
            reason=request.reason,
            item_type=request.item_type,
        )

        if success:
            item_label = "Livre" if request.item_type == "livre" else "Auteur"
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"{item_label} {request.item_id} marqué comme not found",
                },
            )
        item_label = "Livre" if request.item_type == "livre" else "Auteur"
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": f"{item_label} non trouvé"},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/babelio-migration/requeue-blocked-403")
async def requeue_blocked_403_cases() -> JSONResponse:
    """Libère tous les cas bloqués par un 403 Babelio transitoire (Issue #304).

    Retire de babelio_problematic_cases tous les cas dont la raison contient
    "blocked_403" (cookie expiré au moment d'un run de migration), pour
    qu'ils soient repris automatiquement au prochain lancement du batch.
    """
    try:
        count = babelio_migration_service.requeue_blocked_403_cases()
        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "requeued_count": count,
                "message": f"{count} cas libérés pour retraitement au prochain run",
            },
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/babelio-migration/update-from-url")
async def update_from_babelio_url(request: UpdateFromBabelioUrlRequest) -> JSONResponse:
    """Met à jour un livre/auteur depuis une URL Babelio manuelle."""
    try:
        result = await babelio_migration_service.update_from_babelio_url(
            item_id=request.item_id,
            babelio_url=request.babelio_url,
            item_type=request.item_type,
        )

        if result["success"]:
            item_label = "Livre" if request.item_type == "livre" else "Auteur"
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"{item_label} mis à jour depuis URL Babelio",
                    "data": result["scraped_data"],
                },
            )
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "message": result.get("error", "Erreur inconnue"),
            },
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/babelio-migration/correct-title")
async def correct_title(request: CorrectTitleRequest) -> JSONResponse:
    """Corrige le titre d'un livre et le retire des cas problématiques."""
    try:
        success = babelio_migration_service.correct_title(
            livre_id=request.livre_id,
            new_title=request.new_title,
        )

        if success:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "success",
                    "message": f"Titre corrigé: '{request.new_title}'",
                },
            )
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Livre non trouvé"},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/babelio-migration/retry-with-title")
async def retry_with_title(request: RetryWithTitleRequest) -> dict[str, Any]:
    """Réessaie la recherche Babelio avec un nouveau titre."""
    return await babelio_migration_service.retry_with_new_title(
        livre_id=request.livre_id,
        new_title=request.new_title,
        author=request.author,
    )


@app.post("/api/babelio/extract-from-url")
async def extract_from_babelio_url(
    request: ExtractFromBabelioUrlRequest,
) -> JSONResponse:
    """Extrait les données depuis une URL Babelio sans mise à jour (Issue #159)."""
    try:
        # Scraper les données depuis l'URL Babelio (cookies transmis pour contourner captcha)
        scraped_data = await babelio_migration_service.extract_from_babelio_url(
            request.babelio_url,
        )

        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "data": scraped_data,
            },
        )
    except ValueError as e:
        # Erreur de validation d'URL
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "message": str(e),
            },
        )
    except Exception as e:
        blocked = _babelio_blocked_response(e)
        if blocked is not None:
            logger.warning(f"Extraction Babelio refusée: {e}")
            return blocked
        # Autres erreurs (scraping, réseau, etc.)
        logger.error(f"Error extracting from Babelio URL: {e}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": str(e),
            },
        )


@app.post("/api/babelio-migration/start")
async def start_migration_process() -> JSONResponse:
    """Lance le processus de migration automatique des URL Babelio."""
    try:
        from .utils.migration_runner import migration_runner

        result = await migration_runner.start_migration()
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"Error starting migration: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )


@app.get("/api/babelio-migration/progress")
async def get_migration_progress() -> JSONResponse:
    """Récupère la progression actuelle de la migration."""
    try:
        from .utils.migration_runner import migration_runner

        status = migration_runner.get_status()
        return JSONResponse(content=status)
    except Exception as e:
        logger.error(f"Error getting migration progress: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )


@app.get("/api/babelio-migration/logs")
async def get_migration_logs() -> JSONResponse:
    """Récupère tous les logs détaillés de la migration."""
    try:
        from .utils.migration_runner import migration_runner

        logs = migration_runner.get_detailed_logs()
        return JSONResponse(content={"logs": logs})
    except Exception as e:
        logger.error(f"Error getting migration logs: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )


@app.post("/api/babelio-migration/stop")
async def stop_migration_process() -> JSONResponse:
    """Arrête le processus de migration en cours."""
    try:
        from .utils.migration_runner import migration_runner

        result = await migration_runner.stop_migration()
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"Error stopping migration: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )


@app.get("/api/pgx/diagnostics")
async def get_pgx_diagnostics() -> JSONResponse:
    """Checklist de disponibilité PGX (joignabilité, auth SSH, répertoires distants).

    Retourne une liste vide de diagnostics tant que la configuration PGX
    (variables d'environnement) est incomplète, sans tenter d'appel réseau
    voué à planter (piège lmelp Issue #110).
    """
    try:
        config = {
            "host": settings.pgx_host,
            "user": settings.pgx_user,
            "key_path": settings.pgx_ssh_key_path,
            "remote_audio_root": settings.pgx_remote_audio_root,
            "remote_transcription_root": settings.pgx_remote_transcription_root,
            "host_key": settings.pgx_host_key,
            "candidates": settings.pgx_host_candidates,
        }
        missing_vars = pgx_service.get_pgx_config_missing_vars(config)
        if missing_vars:
            return JSONResponse(
                content={"diagnostics": [], "missing_vars": missing_vars}
            )

        diagnostics = await pgx_service.run_pgx_diagnostics(config)
        return JSONResponse(content={"diagnostics": diagnostics, "missing_vars": []})
    except Exception as e:
        logger.error(f"Erreur lors du diagnostic PGX: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/pgx/ssh-key")
async def get_pgx_ssh_key() -> JSONResponse:
    """Clé publique SSH dédiée à PGX, à autoriser dans `authorized_keys` sur PGX.

    Génère la paire de clés si elle n'existe pas encore (idempotent, voir
    `pgx_service.ensure_pgx_ssh_key`). Ne nécessite pas que le reste de la
    configuration PGX (host/user/répertoires distants) soit complet : la clé
    doit pouvoir être affichée et déployée sur PGX avant même que ces autres
    variables ne soient renseignées.
    """
    try:
        key_path = settings.pgx_ssh_key_path
        if not key_path:
            return JSONResponse(content={"public_key": None, "missing_config": True})

        public_key = await pgx_service.ensure_pgx_ssh_key(key_path)
        return JSONResponse(content={"public_key": public_key, "missing_config": False})
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de la clé SSH PGX: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/pgx/episodes-without-transcription")
async def get_pgx_episodes_without_transcription() -> JSONResponse:
    """Liste les épisodes sans transcription — file traitée par le pipeline PGX."""
    try:
        episodes = stats_service.get_episodes_without_transcription()
        return JSONResponse(content={"episodes": episodes})
    except Exception as e:
        logger.error(
            f"Erreur lors de la récupération des épisodes sans transcription: {e}"
        )
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/pgx/transcription/start")
async def start_pgx_transcription(
    request: TriggerPgxTranscriptionRequest = _default_trigger_pgx_transcription_request,
) -> JSONResponse:
    """Lance le traitement de la file d'épisodes sans transcription sur PGX.

    trigger="manual" (défaut, bouton UI) : comportement inchangé, abandon
    immédiat si PGX injoignable. trigger="api" (n8n/Automatisch) : retry
    horaire automatique si PGX injoignable, plafonné (Issue #309).
    """
    try:
        from .utils.pgx_transcription_runner import pgx_transcription_runner

        result = await pgx_transcription_runner.start_transcription(
            trigger=request.trigger
        )
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"Erreur lors du démarrage de la transcription PGX: {e}")
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.get("/api/pgx/episodes-sans-segments")
def get_pgx_episodes_sans_segments() -> JSONResponse:
    """Épisodes avec audio sans Segments : la file de la retranscription
    horodatée de l'archive (#427)."""
    try:
        from .services.passages_service import passages_service

        return JSONResponse(
            content={"episodes": passages_service.episodes_sans_segments()}
        )
    except Exception as e:
        logger.error(f"Erreur lors de la lecture des épisodes sans Segments: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/pgx/transcription/archive")
async def start_pgx_retranscription_archive() -> JSONResponse:
    """Retranscrit une fois, avec la sortie horodatée, tous les épisodes qui
    ont un audio mais pas de Segments (#427, ~18-20 h sur PGX)."""
    try:
        from .utils.pgx_transcription_runner import pgx_transcription_runner

        result = await pgx_transcription_runner.start_transcription(
            trigger="manual", archive=True
        )
        return JSONResponse(content=result)
    except Exception as e:
        logger.error(f"Erreur lors du démarrage de la retranscription: {e}")
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.post("/api/pgx/transcription/retry-now")
async def retry_pgx_transcription_now() -> JSONResponse:
    """Avance la prochaine tentative d'un cycle en attente de PGX (Issue #402).

    Renvoie {"status": "retrying"} si un cycle attendait PGX,
    {"status": "no_pending_retry"} sinon. `async def` malgré l'absence
    d'`await` : l'asyncio.Event du runner doit être posé depuis la boucle
    d'événements, pas depuis le threadpool d'un endpoint `def`.
    """
    try:
        from .utils.pgx_transcription_runner import pgx_transcription_runner

        return JSONResponse(content=pgx_transcription_runner.request_retry_now())
    except Exception as e:
        logger.error(
            f"Erreur lors de la relance immédiate de la transcription PGX: {e}"
        )
        return JSONResponse(
            status_code=500, content={"status": "error", "message": str(e)}
        )


@app.get("/api/pgx/transcription/progress")
async def get_pgx_transcription_progress() -> JSONResponse:
    """Récupère la progression actuelle du pipeline de transcription PGX (polling)."""
    try:
        from .utils.pgx_transcription_runner import pgx_transcription_runner

        status = pgx_transcription_runner.get_status()
        return JSONResponse(content=status)
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de la progression PGX: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/pgx/logs")
async def get_pgx_transcription_logs(limit: int = 50) -> JSONResponse:
    """Historique des cycles de transcription PGX, plus récent en premier (Issue #309)."""
    try:
        logs = mongodb_service.get_pgx_transcription_logs(limit=limit)
        return JSONResponse(content=logs)
    except Exception as e:
        logger.error(f"Erreur lors de la récupération de l'historique PGX: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/pgx/logs/{log_id}")
async def get_pgx_transcription_log_detail(log_id: str) -> JSONResponse:
    """Détail d'un cycle de transcription PGX (Issue #309)."""
    try:
        log = mongodb_service.get_pgx_transcription_log_by_id(log_id)
        if log is None:
            return JSONResponse(status_code=404, content={"error": "Log non trouvé"})
        return JSONResponse(content=log)
    except Exception as e:
        logger.error(f"Erreur lors de la récupération du détail PGX: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/openapi_reduced.json")
async def openapi_reduced() -> JSONResponse:
    """Retourne une version allégée de la spec OpenAPI (chemins, méthodes, summary, params, responses).

    Utile pour un client qui veut lister rapidement les endpoints et leurs usages sans charger
    toute la définition des schémas.
    """
    try:
        schema = app.openapi()

        reduced: dict[str, object] = {
            "openapi": schema.get("openapi"),
            "info": {
                "title": schema.get("info", {}).get("title"),
                "version": schema.get("info", {}).get("version"),
            },
            "paths": {},
        }

        for path, methods in (schema.get("paths") or {}).items():
            reduced_methods: dict[str, object] = {}
            for method, op in methods.items():
                params = []
                for p in op.get("parameters", []) if op.get("parameters") else []:
                    p_schema = p.get("schema", {})
                    params.append(
                        {
                            "name": p.get("name"),
                            "in": p.get("in"),
                            "required": p.get("required", False),
                            "type": p_schema.get("type"),
                        }
                    )

                responses = {
                    status: (resp.get("description") if isinstance(resp, dict) else "")
                    for status, resp in (op.get("responses") or {}).items()
                }

                reduced_methods[method] = {
                    "summary": op.get("summary"),
                    "description": op.get("description"),
                    "tags": op.get("tags", []),
                    "parameters": params,
                    "responses": responses,
                }

            paths_dict = reduced["paths"]
            assert isinstance(paths_dict, dict)
            paths_dict[path] = reduced_methods

        return JSONResponse(content=reduced)
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# ============================================================================
# ENDPOINTS CRITIQUES ET EMISSIONS (Issue #154)
# ============================================================================


@app.get("/api/episodes/{episode_id}/critiques-detectes")
async def get_detected_critiques(episode_id: str) -> JSONResponse:
    """
    Extrait les critiques détectés dans l'avis critique d'un épisode.

    Returns:
        Liste des critiques détectés avec leur statut de matching
    """
    try:
        if (
            mongodb_service.avis_critiques_collection is None
            or mongodb_service.critiques_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # Récupérer l'avis critique pour cet épisode
        # Note: episode_oid est stocké en STRING dans MongoDB, pas en ObjectId
        avis_critique = mongodb_service.avis_critiques_collection.find_one(
            {"episode_oid": episode_id}
        )

        if not avis_critique:
            raise HTTPException(
                status_code=404, detail="Aucun avis critique trouvé pour cet épisode"
            )

        # Extraire les critiques depuis le summary
        summary = avis_critique.get("summary", "")
        detected_names = critiques_extraction_service.extract_critiques_from_summary(
            summary
        )

        # Récupérer tous les critiques existants
        existing_critiques = list(mongodb_service.critiques_collection.find({}))

        # Pour chaque nom détecté, chercher une correspondance
        results = []
        for detected_name in detected_names:
            match = critiques_extraction_service.find_matching_critique(
                detected_name, existing_critiques
            )

            if match:
                # Critique existant trouvé
                results.append(
                    {
                        "detected_name": detected_name,
                        "status": "existing",
                        "match_type": match["match_type"],
                        "matched_critique": match["nom"],
                        "matched_critique_id": match.get("id"),
                    }
                )
            else:
                # Nouveau critique
                results.append(
                    {
                        "detected_name": detected_name,
                        "status": "new",
                        "match_type": None,
                        "matched_critique": None,
                    }
                )

        return JSONResponse(
            content={
                "episode_id": episode_id,
                "avis_critique_id": str(avis_critique["_id"]),
                "detected_critiques": results,
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de l'extraction des critiques: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/stats/critiques-manquants")
async def get_critiques_manquants_count() -> JSONResponse:
    """
    Compte le nombre d'épisodes avec des critiques manquants.

    Returns:
        {"count": nombre d'épisodes avec critiques manquants}
    """
    try:
        if (
            mongodb_service.episodes_collection is None
            or mongodb_service.avis_critiques_collection is None
            or mongodb_service.critiques_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # Récupérer tous les episode_oid qui ont des avis critiques (strings)
        episode_ids_with_reviews = set(
            mongodb_service.avis_critiques_collection.distinct("episode_oid")
        )

        # Convertir les episode_oid en ObjectId pour récupérer les épisodes
        from bson import ObjectId

        episode_object_ids = [
            ObjectId(ep_id) for ep_id in episode_ids_with_reviews if ep_id
        ]

        # Récupérer les épisodes pour vérifier le statut masqué
        # Issue #107: Filtrer les épisodes masqués
        episodes_data = list(
            mongodb_service.episodes_collection.find(
                {"_id": {"$in": episode_object_ids}}
            )
        )

        # Compter combien d'épisodes ont au moins un critique "new" (manquant)
        episodes_with_missing_critiques = 0

        # Récupérer tous les critiques existants une seule fois
        existing_critiques = list(mongodb_service.critiques_collection.find({}))

        avis_by_episode = _first_avis_critique_by_episode(
            [str(ep["_id"]) for ep in episodes_data]
        )

        for episode_data in episodes_data:
            # Filtrer les épisodes masqués
            episode = Episode(episode_data)
            if episode.masked:
                continue

            episode_id = str(episode_data["_id"])

            # Récupérer l'avis critique
            avis_critique = avis_by_episode.get(episode_id)

            if not avis_critique:
                continue

            # Extraire les critiques détectés
            summary = avis_critique.get("summary", "")
            detected_names = (
                critiques_extraction_service.extract_critiques_from_summary(summary)
            )

            # Vérifier si au moins un critique est "new" (manquant)
            has_missing = False
            for detected_name in detected_names:
                match = critiques_extraction_service.find_matching_critique(
                    detected_name, existing_critiques
                )
                if not match:
                    # Ce critique est "new" (manquant)
                    has_missing = True
                    break

            if has_missing:
                episodes_with_missing_critiques += 1

        return JSONResponse(content={"count": episodes_with_missing_critiques})

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors du comptage des critiques manquants: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


def _first_avis_critique_by_episode(
    episode_oids: list[str],
) -> dict[str, dict[str, Any]]:
    """Un avis critique par épisode (le premier, comme `find_one`), en une requête."""
    avis_by_episode: dict[str, dict[str, Any]] = {}
    if mongodb_service.avis_critiques_collection is None or not episode_oids:
        return avis_by_episode
    for avis in mongodb_service.avis_critiques_collection.find(
        {"episode_oid": {"$in": episode_oids}}
    ):
        avis_by_episode.setdefault(avis["episode_oid"], avis)
    return avis_by_episode


@app.get("/api/episodes-with-avis-critiques")
async def get_episodes_with_avis_critiques() -> JSONResponse:
    """
    Récupère la liste des épisodes qui ont des avis critiques associés.

    Returns:
        Liste des épisodes avec avis critiques
    """
    try:
        if (
            mongodb_service.episodes_collection is None
            or mongodb_service.avis_critiques_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        from bson import ObjectId

        # Récupérer tous les episode_oid qui ont des avis critiques (ce sont des strings)
        episode_ids_with_reviews = set(
            mongodb_service.avis_critiques_collection.distinct("episode_oid")
        )

        # Convertir les strings en ObjectId pour la recherche dans episodes
        episode_object_ids = [
            ObjectId(ep_id) for ep_id in episode_ids_with_reviews if ep_id
        ]

        # Récupérer les épisodes correspondants
        episodes = list(
            mongodb_service.episodes_collection.find(
                {"_id": {"$in": episode_object_ids}}
            )
        )

        # Convertir en format JSON compatible avec EpisodeDropdown
        # (même structure que /api/episodes-with-reviews)
        # Lectures groupées : un avis par épisode (le premier, comme find_one) et la
        # liste des critiques, lue une seule fois
        avis_by_episode = _first_avis_critique_by_episode(
            [str(oid) for oid in episode_object_ids]
        )
        existing_critiques: list[dict[str, Any]] | None = None

        episodes_json = []
        for episode_data in episodes:
            from back_office_lmelp.models.episode import Episode

            episode = Episode(episode_data)

            # Issue #107: Filtrer les épisodes masqués
            if episode.masked:
                continue

            # Utiliser to_summary_dict() pour cohérence avec /api/episodes-with-reviews
            episode_dict = episode.to_summary_dict()

            # Ajouter les flags pour les pastilles de couleur dans EpisodeDropdown
            episode_oid = str(episode_data["_id"])

            # Pour la page Identification Critiques, les pastilles reflètent UNIQUEMENT
            # le statut des critiques (pas des livres):
            # - 🟢 Vert: TOUS les critiques ont été créés
            # - ⚪ Gris: AUCUN critique n'a été créé
            # - 🔴 Rouge: CERTAINS critiques créés ET CERTAINS "new"
            num_new_critiques = 0
            num_existing_critiques = 0

            avis_critique = avis_by_episode.get(episode_oid)
            if (
                avis_critique
                and avis_critique.get("summary")
                and mongodb_service.critiques_collection is not None
            ):
                # Extraire les critiques détectés
                detected_critiques = (
                    critiques_extraction_service.extract_critiques_from_summary(
                        avis_critique["summary"]
                    )
                )
                if detected_critiques:
                    # Récupérer les critiques existants
                    if existing_critiques is None:
                        existing_critiques = list(
                            mongodb_service.critiques_collection.find()
                        )
                    # Compter les critiques "new" vs existants
                    for detected_name in detected_critiques:
                        match = critiques_extraction_service.find_matching_critique(
                            detected_name, existing_critiques
                        )
                        if match:
                            num_existing_critiques += 1
                        else:
                            num_new_critiques += 1

            total_critiques = num_new_critiques + num_existing_critiques

            # Déterminer les flags selon la logique:
            # - Si aucun critique: gris (has_cached_books=False)
            # - Si tous créés: vert (has_cached_books=True, has_incomplete_books=False)
            # - Si certains créés et certains new: rouge (has_cached_books=True, has_incomplete_books=True)
            if total_critiques == 0:
                # Aucun critique détecté → Gris
                episode_dict["has_cached_books"] = False
                episode_dict["has_incomplete_books"] = False
            elif num_new_critiques == 0:
                # Tous les critiques ont été créés → Vert
                episode_dict["has_cached_books"] = True
                episode_dict["has_incomplete_books"] = False
            else:
                # Au moins un critique "new" → Rouge
                episode_dict["has_cached_books"] = True
                episode_dict["has_incomplete_books"] = True

            episodes_json.append(episode_dict)

        # Issue #154: Trier par date décroissante (le plus récent en premier)
        episodes_json.sort(key=lambda ep: ep.get("date") or "", reverse=True)

        return JSONResponse(content=episodes_json)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des épisodes: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/episodes-sans-avis-critiques")
async def get_episodes_sans_avis_critiques() -> JSONResponse:
    """
    Liste épisodes avec transcription mais sans avis critique.

    Returns:
        Liste des épisodes (id, titre, date, transcription_length, has_episode_page_url)
    """
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        if (
            mongodb_service.episodes_collection is None
            or mongodb_service.avis_critiques_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # 1. Get episode IDs that have avis_critiques
        avis_critiques = list(
            mongodb_service.avis_critiques_collection.find({}, {"episode_oid": 1})
        )
        episode_ids_with_avis = {avis["episode_oid"] for avis in avis_critiques}

        # 2. Find episodes with transcription but not in the set
        # Issue #107: Exclure les épisodes masqués
        episodes = list(
            mongodb_service.episodes_collection.find(
                {
                    "transcription": {"$exists": True, "$nin": [None, ""]},
                    "masked": {"$ne": True},  # Exclure les épisodes masqués
                    "_id": {
                        "$nin": [ObjectId(eid) for eid in episode_ids_with_avis if eid]
                    },
                },
                {"titre": 1, "date": 1, "transcription": 1, "episode_page_url": 1},
            ).sort([("date", -1)])
        )

        # 3. Format response
        result = []
        for ep in episodes:
            result.append(
                {
                    "id": str(ep["_id"]),
                    "titre": ep.get("titre", ""),
                    "date": ep.get("date").isoformat() if ep.get("date") else None,
                    "transcription_length": len(ep.get("transcription", "")),
                    "has_episode_page_url": bool(ep.get("episode_page_url")),
                    "episode_page_url": ep.get(
                        "episode_page_url"
                    ),  # Retourner l'URL elle-même
                }
            )

        return JSONResponse(content=result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur récupération épisodes sans avis: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/episodes-with-summaries")
async def get_episodes_with_summaries() -> JSONResponse:
    """
    Liste épisodes qui ont des avis critiques.

    Returns:
        Liste des épisodes avec summary (id, titre, date, transcription_length, has_episode_page_url, has_summary)
    """
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        if (
            mongodb_service.episodes_collection is None
            or mongodb_service.avis_critiques_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # 1. Get all episode IDs that have avis_critiques
        avis_critiques = list(
            mongodb_service.avis_critiques_collection.find({}, {"episode_oid": 1})
        )
        episode_ids_with_avis = {
            avis["episode_oid"] for avis in avis_critiques if avis.get("episode_oid")
        }

        if not episode_ids_with_avis:
            return JSONResponse(content=[])

        # 2. Convert string IDs to ObjectId and find episodes
        object_ids = [ObjectId(eid) for eid in episode_ids_with_avis if eid]

        episodes = list(
            mongodb_service.episodes_collection.find(
                {"_id": {"$in": object_ids}, "masked": {"$ne": True}},
                {"titre": 1, "date": 1, "transcription": 1, "episode_page_url": 1},
            ).sort([("date", -1)])
        )

        # 3. Format response
        result = []
        for ep in episodes:
            result.append(
                {
                    "id": str(ep["_id"]),
                    "titre": ep.get("titre", ""),
                    "date": ep.get("date").isoformat() if ep.get("date") else None,
                    "transcription_length": len(ep.get("transcription", "")),
                    "has_episode_page_url": bool(ep.get("episode_page_url")),
                    "episode_page_url": ep.get("episode_page_url"),
                    "has_summary": True,  # All episodes in this endpoint have summaries
                }
            )

        return JSONResponse(content=result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur récupération épisodes avec summaries: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/avis-critiques/by-episode/{episode_id}")
async def get_summary_by_episode(episode_id: str) -> JSONResponse:
    """
    Récupère le summary existant pour un épisode.

    Args:
        episode_id: ID de l'épisode

    Returns:
        summary, summary_phase1, metadata, created_at, updated_at

    Raises:
        404: Aucun avis critique trouvé pour cet épisode
    """
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        if mongodb_service.avis_critiques_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        avis = mongodb_service.avis_critiques_collection.find_one(
            {"episode_oid": episode_id}
        )

        if not avis:
            raise HTTPException(
                status_code=404,
                detail=f"Aucun avis critique trouvé pour l'épisode {episode_id}",
            )

        result = {
            "summary": avis.get("summary", ""),
            "summary_phase1": avis.get("summary_phase1", ""),
            "metadata": avis.get("metadata_source", {}),
            "created_at": (
                avis["created_at"].isoformat() if avis.get("created_at") else None
            ),
            "updated_at": (
                avis["updated_at"].isoformat() if avis.get("updated_at") else None
            ),
        }

        return JSONResponse(content=result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur récupération summary pour épisode {episode_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/avis-critiques/generate", response_model=GenerateAvisCritiquesResponse)
async def generate_avis_critiques(
    request: GenerateAvisCritiquesRequest,
) -> GenerateAvisCritiquesResponse:
    """
    Génère un avis critique en 2 phases LLM (Phase 1 + Phase 2 avec correction).

    Args:
        request: episode_id

    Returns:
        success, summary, summary_phase1, metadata, corrections_applied, warnings
    """
    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        if mongodb_service.episodes_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # 1. Fetch episode
        episode = mongodb_service.get_episode_by_id(request.episode_id)
        if not episode:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        transcription = episode.get("transcription")
        if not transcription:
            raise HTTPException(status_code=400, detail="Épisode sans transcription")

        # 2. Extract date
        episode_date = episode.get("date")
        if isinstance(episode_date, datetime):
            episode_date_str = episode_date.strftime("%Y-%m-%d")
        else:
            episode_date_str = str(episode_date).split("T")[0] if episode_date else ""

        # 3. Get episode page URL for metadata extraction
        episode_page_url = episode.get("episode_page_url")

        # 4. Generate full summary (Phase 1 + Phase 2)
        # Le service attendra automatiquement si l'URL est en cours de fetch
        result = await avis_critiques_generation_service.generate_full_summary(
            transcription, episode_date_str, episode_page_url, request.episode_id
        )

        return GenerateAvisCritiquesResponse(
            success=True,
            summary=result["summary"],
            summary_phase1=result["summary_phase1"],
            metadata=result["metadata"],
            corrections_applied=result["corrections_applied"],
            warnings=result["warnings"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur génération avis: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


def _validate_summary(summary: str) -> tuple[bool, str | None]:
    """
    Valide un summary d'avis critique pour détecter les générations échouées.

    Critères de validation:
    1. Summary non vide
    2. Summary pas trop long (>50000 caractères = signe de malformation)
    3. Pas d'espaces consécutifs anormaux (100+ espaces = bug LLM)
    4. Structure markdown attendue présente (section 1 "LIVRES DISCUTÉS")
    5. Section 2 "COUPS DE CŒUR DES CRITIQUES" présente (génération complète)

    Args:
        summary: Le summary à valider

    Returns:
        Tuple (is_valid, error_message)
    """
    if not summary or summary is None:
        return False, "Aucun summary fourni"

    summary_stripped = summary.strip()

    # 1. Vérifier que le summary n'est pas vide
    if len(summary_stripped) == 0:
        return False, "Summary vide"

    # 2. Vérifier que le summary n'est pas suspicieusement long (> 50000 caractères)
    # Signe d'un tableau markdown tronqué/malformé
    if len(summary_stripped) > 50000:
        return False, "Summary trop long (probablement malformé/tronqué)"

    # 3. Détecter les séquences d'espaces anormalement longues (bug LLM)
    # Rechercher 10000+ espaces consécutifs (signe de génération malformée)
    # Note: 100 était trop restrictif et bloquait le formatage des tableaux markdown
    import re

    if re.search(r"\s{10000,}", summary):
        return False, "Summary malformé (espaces consécutifs anormaux détectés)"

    # 4. Vérifier la présence de la structure markdown attendue
    if "## 1. LIVRES DISCUTÉS" not in summary:
        return False, 'Structure markdown manquante (pas de section "LIVRES DISCUTÉS")'

    # 5. Vérifier la présence de la section "COUPS DE CŒUR DES CRITIQUES"
    # Cette section est toujours présente dans les générations réussies
    # Son absence indique une génération incomplète
    if "2. COUPS DE CŒUR DES CRITIQUES" not in summary:
        return (
            False,
            'Génération incomplète (pas de section "2. COUPS DE CŒUR DES CRITIQUES")',
        )

    return True, None


def _livres_non_cites(
    ancien_avis: dict[str, Any] | None, nouveau_resume: str
) -> list[dict[str, str]]:
    """Livres de l'ancien résumé que le nouveau ne cite plus (Issue #508).

    Sans frise (émission sans transcription), rien d'autre ne signale un livre
    que le LLM a oublié : la page de génération les affiche.
    """
    if not ancien_avis or not ancien_avis.get("summary"):
        return []
    from .utils.reperage_passages import livres_du_resume

    ecartes = ancien_avis.get("livres_ecartes")
    cites = {
        normalize_for_matching(ligne.titre)
        for ligne in livres_du_resume(nouveau_resume, ecartes)
    }
    perdus: dict[str, dict[str, str]] = {}
    for ligne in livres_du_resume(ancien_avis["summary"], ecartes):
        cle = normalize_for_matching(ligne.titre)
        if cle not in cites:
            perdus.setdefault(cle, {"titre": ligne.titre, "auteur": ligne.auteur})
    return list(perdus.values())


@app.post("/api/avis-critiques/save")
async def save_avis_critiques(request: SaveAvisCritiquesRequest) -> JSONResponse:
    """
    Sauvegarde un avis critique généré dans MongoDB.

    Args:
        request: episode_id, summary, summary_phase1, metadata

    Returns:
        success, avis_critique_id
    """
    from datetime import datetime
    from pathlib import Path

    memory_check = memory_guard.check_memory_limit()
    if memory_check:
        if "LIMITE MÉMOIRE DÉPASSÉE" in memory_check:
            memory_guard.force_shutdown(memory_check)
        print(f"⚠️ {memory_check}")

    try:
        if mongodb_service.avis_critiques_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # VALIDATION: Vérifier que le summary est valide AVANT sauvegarde
        is_valid, error_message = _validate_summary(request.summary)
        if not is_valid:
            logger.warning(
                f"Tentative de sauvegarde d'un summary invalide pour épisode {request.episode_id}: {error_message}"
            )

            # Écrire le contenu dans un fichier pour diagnostic
            debug_dir = Path("/tmp/avis_critiques_debug")
            debug_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            debug_file = (
                debug_dir / f"validation_failed_{request.episode_id}_{timestamp}.md"
            )
            debug_file.write_text(request.summary, encoding="utf-8")

            logger.error("=" * 80)
            logger.error("❌ VALIDATION ÉCHEC - SUMMARY INVALIDE")
            logger.error(f"Épisode: {request.episode_id}")
            logger.error(f"Erreur: {error_message}")
            logger.error(f"Longueur: {len(request.summary)} caractères")
            logger.error(f"📁 Fichier debug: {debug_file}")
            logger.error("=" * 80)

            raise HTTPException(
                status_code=400,
                detail=f"Summary invalide: {error_message}. Le résultat n'a pas été sauvegardé.",
            )

        # Récupérer les infos de l'épisode pour episode_title et episode_date
        episode = mongodb_service.get_episode_by_id(request.episode_id)
        if not episode:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        episode_title = episode.get("titre", "")
        episode_date_obj = episode.get("date")
        if isinstance(episode_date_obj, datetime):
            episode_date = episode_date_obj.strftime("%Y-%m-%d")
        else:
            episode_date = (
                str(episode_date_obj).split("T")[0] if episode_date_obj else ""
            )

        # Vérifier si avis existe déjà
        existing = mongodb_service.avis_critiques_collection.find_one(
            {"episode_oid": request.episode_id}
        )

        # Issue #508 : livres de l'ancien résumé que le nouveau ne cite plus
        livres_non_cites = _livres_non_cites(existing, request.summary)

        # Nettoyer metadata pour ne pas stocker page_text (trop volumineux)
        metadata_clean = {k: v for k, v in request.metadata.items() if k != "page_text"}

        avis_data = {
            "episode_oid": request.episode_id,
            "episode_title": episode_title,
            "episode_date": episode_date,
            "summary": request.summary,
            "summary_phase1": request.summary_phase1,
            "summary_origin": "llm_generation_phase2",
            "metadata_source": metadata_clean,
            "updated_at": datetime.now(UTC),
        }

        if existing:
            # Update
            mongodb_service.avis_critiques_collection.update_one(
                {"episode_oid": request.episode_id}, {"$set": avis_data}
            )
            avis_id = str(existing["_id"])
            logger.info(f"Avis critique mis à jour: {avis_id}")
        else:
            # Insert
            avis_data["created_at"] = datetime.now(UTC)
            insert_result = mongodb_service.avis_critiques_collection.insert_one(
                avis_data
            )
            avis_id = str(insert_result.inserted_id)
            logger.info(f"Avis critique créé: {avis_id}")

        # Issue #508 : les livres de l'émission se rattachent de nouveau à la
        # revalidation ; ceux qui ne reviennent pas sont purgés en fin de validation
        try:
            mongodb_service.detacher_livres_de_episode(request.episode_id, avis_id)
        except Exception as detach_err:
            logger.error(f"Livres non détachés pour {request.episode_id}: {detach_err}")

        # Issue #185: Vider le cache livresauteurs_cache car le summary a changé
        try:
            deleted = livres_auteurs_cache_service.delete_cache_by_episode(
                request.episode_id
            )
            if deleted > 0:
                logger.info(
                    f"Cache livresauteurs vidé pour épisode {request.episode_id}: {deleted} entrée(s) supprimée(s)"
                )
        except Exception as cache_err:
            logger.warning(
                f"Impossible de vider le cache livresauteurs pour {request.episode_id}: {cache_err}"
            )

        # nouveau résumé, nouveaux livres à repérer ; hors de la boucle
        # d'événements, le repérage prend environ une seconde
        try:
            await asyncio.to_thread(passages_service.recalculer, request.episode_id)
        except Exception as e:
            logger.error(f"Passages non recalculés pour {request.episode_id}: {e}")

        return JSONResponse(
            content={
                "success": True,
                "avis_critique_id": avis_id,
                "livres_non_cites": livres_non_cites,
            }
        )

    except HTTPException:
        # Re-raise HTTPException telles quelles (400, 404, etc.)
        raise
    except Exception as e:
        logger.error(f"Erreur sauvegarde avis: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/critiques")
async def create_critique(request: Request) -> JSONResponse:
    """
    Crée un nouveau critique.

    Body: {
        "nom": "Prénom Nom",
        "variantes": ["Variante 1", "Variante 2"],  # Optionnel
        "animateur": false
    }
    """
    try:
        if mongodb_service.critiques_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        data = await request.json()

        # Valider les données
        if not data.get("nom"):
            raise HTTPException(status_code=400, detail="Le champ 'nom' est requis")

        # Préparer les variantes (enlever les doublons et les vides)
        variantes = data.get("variantes", [])
        if variantes:
            # Enlever les doublons et les chaînes vides
            variantes = list({v.strip() for v in variantes if v and v.strip()})
            # Enlever la variante si elle est identique au nom
            variantes = [v for v in variantes if v != data["nom"]]

        # Vérifier si un critique avec ce nom existe déjà
        existing = mongodb_service.critiques_collection.find_one({"nom": data["nom"]})
        if existing:
            # Comportement: Au lieu de rejeter, ajouter les variantes au critique existant
            # (Issue #154: permettre d'ajouter des variantes via l'interface de création)
            existing_variantes = set(existing.get("variantes", []))
            new_variantes = existing_variantes.union(set(variantes))

            # Mettre à jour le critique avec les nouvelles variantes
            from datetime import datetime

            mongodb_service.critiques_collection.update_one(
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "variantes": list(new_variantes),
                        "updated_at": datetime.now(),
                    }
                },
            )

            # Récupérer le critique mis à jour
            updated_critique = mongodb_service.critiques_collection.find_one(
                {"_id": existing["_id"]}
            )

            if not updated_critique:
                raise HTTPException(
                    status_code=500, detail="Erreur lors de la mise à jour du critique"
                )

            critique = Critique(updated_critique)

            return JSONResponse(
                content={
                    **critique.to_dict(),
                    "message": "Variantes ajoutées au critique existant",
                },
                status_code=200,
            )

        # Préparer les données pour MongoDB (nouveau critique)
        critique_data = Critique.for_mongodb_insert(
            {
                "nom": data["nom"],
                "variantes": variantes,
                "animateur": data.get("animateur", False),
            }
        )

        # Insérer dans MongoDB
        result = mongodb_service.critiques_collection.insert_one(critique_data)

        # Récupérer le critique créé
        created_critique = mongodb_service.critiques_collection.find_one(
            {"_id": result.inserted_id}
        )

        if not created_critique:
            raise HTTPException(
                status_code=500, detail="Erreur lors de la création du critique"
            )

        critique = Critique(created_critique)

        return JSONResponse(content=critique.to_dict(), status_code=201)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la création du critique: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/critiques/{critique_id}/variantes")
async def add_variante(critique_id: str, request: Request) -> JSONResponse:
    """
    Ajoute une variante à un critique existant.

    Body: {
        "variante": "Nouvelle variante"
    }
    """
    try:
        from bson import ObjectId

        if mongodb_service.critiques_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        data = await request.json()
        variante = data.get("variante")

        if not variante:
            raise HTTPException(
                status_code=400, detail="Le champ 'variante' est requis"
            )

        # Récupérer le critique
        critique_doc = mongodb_service.critiques_collection.find_one(
            {"_id": ObjectId(critique_id)}
        )

        if not critique_doc:
            raise HTTPException(status_code=404, detail="Critique non trouvé")

        critique = Critique(critique_doc)

        # Ajouter la variante
        critique.add_variante(variante)

        # Mettre à jour dans MongoDB
        result = mongodb_service.critiques_collection.update_one(
            {"_id": ObjectId(critique_id)},
            {
                "$set": {
                    "variantes": critique.variantes,
                    "updated_at": critique.updated_at,
                }
            },
        )

        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Critique non trouvé")

        return JSONResponse(content=critique.to_dict())

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de l'ajout de la variante: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/emissions")
async def create_emission(request: Request) -> JSONResponse:
    """
    Crée une nouvelle émission.

    Body: {
        "episode_id": "ObjectId",
        "avis_critique_id": "ObjectId",
        "animateur_id": "ObjectId" (optionnel)
    }
    """
    try:
        from bson import ObjectId

        if (
            mongodb_service.episodes_collection is None
            or mongodb_service.emissions_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        data = await request.json()

        # Valider les données
        if not data.get("episode_id") or not data.get("avis_critique_id"):
            raise HTTPException(
                status_code=400,
                detail="Les champs 'episode_id' et 'avis_critique_id' sont requis",
            )

        # Récupérer l'épisode pour copier date et durée
        episode = mongodb_service.episodes_collection.find_one(
            {"_id": ObjectId(data["episode_id"])}
        )

        if not episode:
            raise HTTPException(status_code=404, detail="Épisode non trouvé")

        # Préparer les données pour MongoDB
        emission_data = Emission.for_mongodb_insert(
            {
                "episode_id": ObjectId(data["episode_id"]),
                "avis_critique_id": ObjectId(data["avis_critique_id"]),
                "date": episode.get("date"),
                "duree": episode.get("duree"),
                "animateur_id": (
                    ObjectId(data["animateur_id"]) if data.get("animateur_id") else None
                ),
                "avis_ids": [],  # Sera rempli dans une future issue
            }
        )

        # Insérer dans MongoDB
        result = mongodb_service.emissions_collection.insert_one(emission_data)

        # Récupérer l'émission créée
        created_emission = mongodb_service.emissions_collection.find_one(
            {"_id": result.inserted_id}
        )

        if not created_emission:
            raise HTTPException(
                status_code=500, detail="Erreur lors de la création de l'émission"
            )

        emission = Emission(created_emission)

        return JSONResponse(content=emission.to_dict(), status_code=201)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Erreur lors de la création de l'émission: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


# =============================================================================
# Endpoints AVIS (collection structurée extraite des summaries)
# =============================================================================


def _resolve_critique_enrichment(
    avis: dict[str, Any], existing_critiques: list[dict[str, Any]] | None
) -> tuple[str | None, str | None]:
    """Résout critique_oid/critique_nom pour un avis, avec fallback variante.

    Si critique_oid est déjà présent, il est utilisé tel quel (le nom est
    résolu séparément via critiques_collection.find_one par l'appelant).
    Sinon, si critique_nom_extrait est renseigné et que la liste des
    critiques existants est disponible, retente le matching à la volée
    (Issue #256: reflète les variantes ajoutées après la sauvegarde de l'avis).
    """
    critique_oid = avis.get("critique_oid")
    if critique_oid or not avis.get("critique_nom_extrait") or not existing_critiques:
        return critique_oid, None

    match = critiques_extraction_service.find_matching_critique(
        avis["critique_nom_extrait"], existing_critiques
    )
    if match:
        return match["id"], match["nom"]
    return critique_oid, None


@app.get("/api/avis/by-emission/{emission_id}")
async def get_avis_by_emission(emission_id: str) -> JSONResponse:
    """
    Récupère tous les avis structurés d'une émission.

    Args:
        emission_id: L'ID de l'émission

    Returns:
        Liste des avis avec données enrichies (livre, critique, auteur)
    """
    try:
        if mongodb_service.avis_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        avis_list = mongodb_service.get_avis_by_emission(emission_id)

        existing_critiques = (
            list(mongodb_service.critiques_collection.find({}))
            if mongodb_service.critiques_collection is not None
            else None
        )

        # Lectures groupées des entités liées : une requête par collection, pas
        # une par avis
        livres_by_id: dict[str, dict[str, Any]] = {}
        if mongodb_service.livres_collection is not None:
            livre_oids = [
                ObjectId(avis["livre_oid"])
                for avis in avis_list
                if avis.get("livre_oid")
            ]
            if livre_oids:
                for livre in mongodb_service.livres_collection.find(
                    {"_id": {"$in": livre_oids}}
                ):
                    livres_by_id[str(livre["_id"])] = livre
                # Éditeur officiel (texte ou editeur_id), une requête pour le lot
                mongodb_service.fill_editeur_names(livres_by_id.values())

        critiques_by_id: dict[str, dict[str, Any]] = {
            str(critique["_id"]): critique for critique in existing_critiques or []
        }

        auteurs_by_id: dict[str, dict[str, Any]] = {}

        def load_auteurs(auteur_ids: Iterable[Any]) -> None:
            """Charge en une requête les auteurs pas encore lus."""
            missing = {
                aid for aid in auteur_ids if aid and str(aid) not in auteurs_by_id
            }
            if not missing or mongodb_service.auteurs_collection is None:
                return
            for auteur in mongodb_service.auteurs_collection.find(
                {"_id": {"$in": list(missing)}}
            ):
                auteurs_by_id[str(auteur["_id"])] = auteur

        load_auteurs(livre.get("auteur_id") for livre in livres_by_id.values())

        # Enrichir avec les noms des entités liées
        enriched_avis = []
        for avis in avis_list:
            # Convertir les dates en ISO format pour JSON
            created_at = avis.get("created_at")
            updated_at = avis.get("updated_at")
            if created_at is not None and hasattr(created_at, "isoformat"):
                created_at = created_at.isoformat()
            if updated_at is not None and hasattr(updated_at, "isoformat"):
                updated_at = updated_at.isoformat()

            enriched: dict[str, str | int | None] = {
                "id": str(avis["_id"]),
                "emission_oid": avis.get("emission_oid"),
                "livre_oid": avis.get("livre_oid"),
                "critique_oid": avis.get("critique_oid"),
                "commentaire": avis.get("commentaire", ""),
                "note": avis.get("note"),
                "section": avis.get("section", "programme"),
                "livre_titre_extrait": avis.get("livre_titre_extrait", ""),
                "auteur_nom_extrait": avis.get("auteur_nom_extrait", ""),
                "editeur_extrait": avis.get("editeur_extrait", ""),
                "critique_nom_extrait": avis.get("critique_nom_extrait", ""),
                "created_at": created_at,
                "updated_at": updated_at,
            }

            # Enrichir avec le nom du livre et l'auteur si résolu
            livre_oid = avis.get("livre_oid")
            if livre_oid and mongodb_service.livres_collection is not None:
                livre = livres_by_id.get(str(livre_oid))
                if livre:
                    enriched["livre_titre"] = livre.get("titre", "")
                    # Éditeur officiel du livre, déjà résolu pour le lot
                    editeur_officiel = livre.get("editeur", "")
                    if editeur_officiel:
                        enriched["editeur"] = editeur_officiel
                    auteur_id = livre.get("auteur_id")
                    if auteur_id:
                        enriched["auteur_oid"] = str(auteur_id)
                        # Enrichir avec le nom de l'auteur officiel
                        auteur = auteurs_by_id.get(str(auteur_id))
                        if auteur:
                            enriched["auteur_nom"] = auteur.get("nom", "")

            # Enrichir avec le nom du critique si résolu
            critique_oid = avis.get("critique_oid")
            if critique_oid and mongodb_service.critiques_collection is not None:
                critique = critiques_by_id.get(str(critique_oid))
                if critique:
                    enriched["critique_nom"] = critique.get("nom", "")
            elif not critique_oid:
                resolved_oid, resolved_nom = _resolve_critique_enrichment(
                    avis, existing_critiques
                )
                if resolved_oid:
                    enriched["critique_oid"] = resolved_oid
                    enriched["critique_nom"] = resolved_nom

            enriched_avis.append(enriched)

        # Calculer les statistiques de matching à partir des avis
        # Compter les livres uniques par phase de match
        unique_titles: dict[str, int | None] = {}  # titre -> match_phase
        livres_summary_sans_match: list[dict[str, str]] = []
        for avis in avis_list:
            titre = avis.get("livre_titre_extrait", "")
            cle = cle_titre_cite(titre)
            if titre and cle not in unique_titles:
                # Utiliser match_phase sauvegardé dans l'avis
                unique_titles[cle] = avis.get("match_phase")
                if unique_titles[cle] is None:
                    livres_summary_sans_match.append(
                        {"titre": titre, "auteur": avis.get("auteur_nom_extrait", "")}
                    )

        # Compter les livres Mongo liés à l'émission, et identifier ceux qui ne
        # sont cités par aucun avis extrait (Issue #267)
        livres_mongo_count = 0
        livres_mongo_non_cites: list[dict[str, str]] = []
        emission = None
        if mongodb_service.emissions_collection is not None:
            emission = mongodb_service.emissions_collection.find_one(
                {"_id": ObjectId(emission_id)}
            )
        if emission:
            episode_id = emission.get("episode_id")
            if episode_id and mongodb_service.livres_collection is not None:
                livres_mongo_count = mongodb_service.livres_collection.count_documents(
                    {"episodes": str(episode_id)}
                )

                cited_livre_oids = {
                    avis.get("livre_oid") for avis in avis_list if avis.get("livre_oid")
                }

                livres_episode = list(
                    mongodb_service.livres_collection.find(
                        {"episodes": str(episode_id)}
                    )
                )

                # Index des livres cités par (titre normalisé, auteur_id) pour
                # détecter les doublons probables (Issue #267)
                cited_by_normalized_key = {
                    (
                        normalize_for_matching(livre.get("titre", "")),
                        str(livre.get("auteur_id", "")),
                    ): str(livre["_id"])
                    for livre in livres_episode
                    if str(livre["_id"]) in cited_livre_oids
                }

                load_auteurs(livre.get("auteur_id") for livre in livres_episode)

                for livre in livres_episode:
                    livre_oid = str(livre["_id"])
                    if livre_oid in cited_livre_oids:
                        continue

                    auteur_nom = ""
                    auteur_id = livre.get("auteur_id")
                    if auteur_id:
                        auteur = auteurs_by_id.get(str(auteur_id))
                        if auteur:
                            auteur_nom = auteur.get("nom", "")

                    key = (
                        normalize_for_matching(livre.get("titre", "")),
                        str(auteur_id or ""),
                    )
                    doublon_probable_de = cited_by_normalized_key.get(key)

                    non_cite_entry: dict[str, str] = {
                        "livre_oid": livre_oid,
                        "titre": livre.get("titre", ""),
                        "auteur": auteur_nom,
                    }
                    if doublon_probable_de:
                        non_cite_entry["doublon_probable_de"] = doublon_probable_de
                        if livre.get("url_babelio"):
                            non_cite_entry["url_babelio"] = livre["url_babelio"]

                    livres_mongo_non_cites.append(non_cite_entry)

        matching_stats = {
            "livres_summary": len(unique_titles),
            "livres_mongo": livres_mongo_count,
            "livres_mongo_non_cites": livres_mongo_non_cites,
            "livres_summary_sans_match": livres_summary_sans_match,
            "match_phase1": sum(1 for p in unique_titles.values() if p == 1),
            "match_phase2": sum(1 for p in unique_titles.values() if p == 2),
            "match_phase3": sum(1 for p in unique_titles.values() if p == 3),
            "match_phase4": sum(1 for p in unique_titles.values() if p == 4),
            "unmatched": sum(1 for p in unique_titles.values() if p is None),
        }

        # Titres écartés du résumé, pour les rétablir depuis la page (Issue #380)
        livres_ecartes: list[dict[str, Any]] = []
        if (
            emission
            and ObjectId.is_valid(emission.get("avis_critique_id"))
            and mongodb_service.avis_critiques_collection is not None
        ):
            avis_critique = mongodb_service.avis_critiques_collection.find_one(
                {"_id": ObjectId(emission["avis_critique_id"])}
            )
            if avis_critique and isinstance(avis_critique.get("livres_ecartes"), list):
                livres_ecartes = _serialize_livres_ecartes(
                    avis_critique["livres_ecartes"],
                    summary=avis_critique.get("summary") or "",
                )

        return JSONResponse(
            content={
                "avis": enriched_avis,
                "matching_stats": matching_stats,
                "livres_ecartes": livres_ecartes,
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/avis/extract/{emission_id}")
async def extract_avis_from_emission(emission_id: str) -> JSONResponse:
    """
    Extrait les avis structurés depuis le summary d'une émission.

    Cette opération est idempotente : les anciens avis sont supprimés
    avant la ré-extraction.

    Args:
        emission_id: L'ID de l'émission

    Returns:
        Résultat de l'extraction avec nombre d'avis créés
    """
    from back_office_lmelp.models.avis import Avis
    from back_office_lmelp.services.avis_extraction_service import AvisExtractionService

    try:
        if (
            mongodb_service.avis_collection is None
            or mongodb_service.emissions_collection is None
            or mongodb_service.avis_critiques_collection is None
        ):
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        # 1. Récupérer l'émission
        emission = mongodb_service.emissions_collection.find_one(
            {"_id": ObjectId(emission_id)}
        )
        if not emission:
            raise HTTPException(status_code=404, detail="Émission non trouvée")

        # 2. Récupérer l'avis_critique associé pour le summary
        avis_critique_id = emission.get("avis_critique_id")
        if not avis_critique_id:
            raise HTTPException(
                status_code=400,
                detail="Émission sans avis_critique associé",
            )

        avis_critique = mongodb_service.avis_critiques_collection.find_one(
            {"_id": ObjectId(avis_critique_id)}
        )
        if not avis_critique:
            raise HTTPException(status_code=404, detail="Avis critique non trouvé")

        summary = avis_critique.get("summary", "")
        if not summary:
            raise HTTPException(
                status_code=400,
                detail="Pas de summary disponible pour extraction",
            )

        # 3. Extraire les avis du summary
        extraction_service = AvisExtractionService()
        livres_ecartes = avis_critique.get("livres_ecartes") or []
        extracted_avis = extraction_service.extract_avis_from_summary(
            summary, emission_id, livres_ecartes=livres_ecartes
        )

        if not extracted_avis:
            # Si des titres sont écartés, leurs anciens avis ne doivent pas
            # survivre à la ré-extraction (Issue #380)
            deleted_count = (
                mongodb_service.delete_avis_by_emission(emission_id)
                if livres_ecartes
                else 0
            )
            return JSONResponse(
                content={
                    "message": "Aucun avis extrait du summary",
                    "extracted_count": 0,
                    "deleted_count": deleted_count,
                }
            )

        # 4. Récupérer les livres de l'épisode pour le matching
        # Utilise get_livres_from_collections (via livresauteurs_cache) au lieu
        # de livres_collection.find direct, pour trouver les livres même si
        # leur champ episodes[] n'a pas encore été mis à jour (Issue #185)
        episode_id = emission.get("episode_id")
        livres: list[dict[str, Any]] = []
        if episode_id:
            try:
                # Récupérer via le cache (même méthode que /details)
                livres_from_cache = await get_livres_from_collections(str(episode_id))

                # Convertir au format attendu par resolve_entities
                # Le format de get_livres_from_collections a les clés:
                # _id, livre_id, titre, auteur, auteur_id, editeur, url_babelio
                for livre_cache in livres_from_cache:
                    livres.append(
                        {
                            "_id": ObjectId(livre_cache["_id"]),
                            "titre": livre_cache.get("titre", ""),
                            "auteur_id": ObjectId(livre_cache["auteur_id"])
                            if livre_cache.get("auteur_id")
                            else None,
                            "editeur": livre_cache.get("editeur", ""),
                        }
                    )

                # Livres en base liés à l'épisode dont l'entrée de cache n'est
                # pas (ou plus) en `mongo` : ils restent candidats au matching
                if mongodb_service.livres_collection is not None:
                    known_ids = {livre["_id"] for livre in livres}
                    for livre_doc in mongodb_service.livres_collection.find(
                        {"episodes": str(episode_id)}
                    ):
                        if livre_doc["_id"] not in known_ids:
                            livres.append(livre_doc)
                            known_ids.add(livre_doc["_id"])

                # 4b. Mettre à jour les livres dont episodes[] ne contient pas cet épisode
                # Cela corrige la navigation future
                if mongodb_service.livres_collection is not None:
                    for livre_cache in livres_from_cache:
                        livre_id = livre_cache["_id"]
                        # Vérifier si l'episode_id est déjà dans episodes[]
                        livre_doc = mongodb_service.livres_collection.find_one(
                            {"_id": ObjectId(livre_id)}
                        )
                        if livre_doc:
                            episodes_list = livre_doc.get("episodes", [])
                            if str(episode_id) not in episodes_list:
                                # Ajouter l'episode_id manquant
                                mongodb_service.livres_collection.update_one(
                                    {"_id": ObjectId(livre_id)},
                                    {"$addToSet": {"episodes": str(episode_id)}},
                                )
            except HTTPException:
                # Si validation episode_oid échoue, fallback sur ancienne méthode
                if mongodb_service.livres_collection is not None:
                    livres = list(
                        mongodb_service.livres_collection.find(
                            {"episodes": str(episode_id)}
                        )
                    )

        # 5. Récupérer tous les critiques pour le matching
        critiques: list[dict[str, Any]] = []
        if mongodb_service.critiques_collection is not None:
            critiques = list(mongodb_service.critiques_collection.find())

        # 6. Résoudre les entités (livre_oid, critique_oid) avec statistiques
        resolved_avis, matching_stats = extraction_service.resolve_entities_with_stats(
            extracted_avis, livres, critiques
        )

        # 7. Supprimer les anciens avis de cette émission
        deleted_count = mongodb_service.delete_avis_by_emission(emission_id)

        # 8. Préparer et sauvegarder les nouveaux avis
        avis_to_save = [Avis.for_mongodb_insert(avis) for avis in resolved_avis]
        saved_ids = mongodb_service.save_avis_batch(avis_to_save)

        # 9. Collecter les avis non matchés (livre_oid is None)
        unmatched_avis = [
            {
                "livre_titre_extrait": a.get("livre_titre_extrait"),
                "auteur_nom_extrait": a.get("auteur_nom_extrait"),
                "editeur_extrait": a.get("editeur_extrait"),
                "critique_nom_extrait": a.get("critique_nom_extrait"),
                "commentaire": a.get("commentaire"),
                "note": a.get("note"),
                "section": a.get("section"),
                "livre_oid": a.get("livre_oid"),  # None
            }
            for a in resolved_avis
            if a.get("livre_oid") is None
        ]

        return JSONResponse(
            content={
                "message": f"{len(saved_ids)} avis extraits et sauvegardés",
                "extracted_count": len(saved_ids),
                "deleted_count": deleted_count,
                "unresolved_livres": sum(
                    1 for a in resolved_avis if a.get("livre_oid") is None
                ),
                "unresolved_critiques": sum(
                    1 for a in resolved_avis if a.get("critique_oid") is None
                ),
                "matching_stats": matching_stats,
                "unmatched_avis": unmatched_avis,
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/avis/by-critique/{critique_id}")
async def get_avis_by_critique(critique_id: str) -> JSONResponse:
    """
    Récupère tous les avis d'un critique.

    Args:
        critique_id: L'ID du critique

    Returns:
        Liste des avis du critique
    """
    try:
        if mongodb_service.avis_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        avis_list = mongodb_service.get_avis_by_critique(critique_id)

        result = []
        for avis in avis_list:
            result.append(
                {
                    "id": str(avis["_id"]),
                    "emission_oid": avis.get("emission_oid"),
                    "livre_oid": avis.get("livre_oid"),
                    "livre_titre_extrait": avis.get("livre_titre_extrait", ""),
                    "commentaire": avis.get("commentaire", ""),
                    "note": avis.get("note"),
                    "section": avis.get("section"),
                }
            )

        return JSONResponse(content={"avis": result})

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/avis/by-livre/{livre_id}")
async def get_avis_by_livre(livre_id: str) -> JSONResponse:
    """
    Récupère tous les avis d'un livre.

    Args:
        livre_id: L'ID du livre

    Returns:
        Liste des avis du livre
    """
    try:
        if mongodb_service.avis_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        avis_list = mongodb_service.get_avis_by_livre(livre_id)

        existing_critiques = (
            list(mongodb_service.critiques_collection.find({}))
            if mongodb_service.critiques_collection is not None
            else None
        )

        result = []
        for avis in avis_list:
            enriched: dict[str, str | int | None] = {
                "id": str(avis["_id"]),
                "emission_oid": avis.get("emission_oid"),
                "critique_oid": avis.get("critique_oid"),
                "critique_nom_extrait": avis.get("critique_nom_extrait", ""),
                "commentaire": avis.get("commentaire", ""),
                "note": avis.get("note"),
                "section": avis.get("section"),
            }

            # Enrich with critic name if resolved
            critique_oid = avis.get("critique_oid")
            if critique_oid and mongodb_service.critiques_collection is not None:
                critique = mongodb_service.critiques_collection.find_one(
                    {"_id": ObjectId(critique_oid)}
                )
                if critique:
                    enriched["critique_nom"] = critique.get("nom", "")
            elif not critique_oid:
                resolved_oid, resolved_nom = _resolve_critique_enrichment(
                    avis, existing_critiques
                )
                if resolved_oid:
                    enriched["critique_oid"] = resolved_oid
                    enriched["critique_nom"] = resolved_nom

            # Enrich with emission date
            emission_oid = avis.get("emission_oid")
            if emission_oid and mongodb_service.emissions_collection is not None:
                emission = mongodb_service.emissions_collection.find_one(
                    {"_id": ObjectId(emission_oid)}
                )
                if emission:
                    emission_date = emission.get("date")
                    if emission_date and hasattr(emission_date, "isoformat"):
                        enriched["emission_date"] = emission_date.isoformat()
                    elif emission_date:
                        enriched["emission_date"] = str(emission_date)

            result.append(enriched)

        return JSONResponse(content={"avis": result})

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/avis/orphaned/statistics", response_model=dict[str, Any])
async def get_orphaned_avis_statistics() -> dict[str, Any]:
    """Récupère le nombre d'avis orphelins (Issue #271)."""
    try:
        return await orphaned_avis_service.get_orphaned_statistics()
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des stats avis orphelins: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


def _safe_count_pap_remises_a_integrer() -> int | None:
    """Compte les remises pap à intégrer, sans casser le reste du dashboard.

    En cas d'échec (Mongo indisponible…), seule la tuile « Émissions anciennes à intégrer »
    reste vide (None), pas les autres.
    """
    try:
        return pap_remises_service.count_a_integrer()
    except Exception as e:
        logger.error(f"Erreur lors du comptage des remises pap à intégrer: {e}")
        return None


def _safe_count_calibre_ecarts() -> int | None:
    """Compte les écarts Calibre non ignorés, sans casser le reste du dashboard.

    Même compteur que `GET /api/calibre/ecarts` (`statistics.total_ecarts`).
    En cas d'échec (copie Calibre illisible, Mongo indisponible…), seule la
    tuile « Écarts Calibre » reste vide (None).
    """
    try:
        return int(calibre_matching_service.get_ecarts()["statistics"]["total_ecarts"])
    except Exception as e:
        logger.error(f"Erreur lors du comptage des écarts Calibre: {e}")
        return None


async def _compute_dashboard_stats() -> dict[str, Any]:
    """Agrège les sources de statistiques consommées par le dashboard (Issue #279)."""
    critiques_manquants_response = await get_critiques_manquants_count()
    critiques_manquants_data = json.loads(bytes(critiques_manquants_response.body))

    # Lit la copie Calibre (SQLite) et MongoDB (I/O bloquantes) → thread,
    # lancé en parallèle du gather. La copie servie ne change qu'à la
    # synchronisation nocturne : le cache de 5 min suffit.
    calibre_ecarts_task = asyncio.create_task(
        asyncio.to_thread(_safe_count_calibre_ecarts)
    )

    (
        statistics,
        collections_statistics,
        duplicate_books_stats,
        duplicate_authors_stats,
        orphaned_avis_stats,
        pap_remises_a_integrer_count,
    ) = await asyncio.gather(
        get_statistics(),
        get_livres_auteurs_statistics(),
        duplicate_books_service.get_duplicate_statistics(),
        duplicate_books_service.get_duplicate_authors_statistics(),
        orphaned_avis_service.get_orphaned_statistics(),
        # Lit pap_remises et episodes, teste les fichiers audio sur disque
        # (I/O bloquantes) → thread. Une intégration écrit dans `episodes`,
        # surveillée par le listener : la tuile baisse aussitôt. Les écritures
        # de lmelp-pap lui échappent : une nouvelle remise apparaît à
        # l'expiration du cache (5 min) ou par « Actualiser ».
        asyncio.to_thread(_safe_count_pap_remises_a_integrer),
    )
    calibre_ecarts_count = await calibre_ecarts_task

    return {
        "statistics": statistics,
        "collections_statistics": collections_statistics,
        "critiques_manquants_count": critiques_manquants_data["count"],
        "duplicate_books_count": duplicate_books_stats["total_duplicates"],
        "duplicate_authors_count": duplicate_authors_stats["total_duplicates"],
        "orphaned_avis_count": orphaned_avis_stats["orphaned_count"],
        "pap_remises_a_integrer_count": pap_remises_a_integrer_count,
        "calibre_ecarts_count": calibre_ecarts_count,
    }


@app.get("/api/dashboard/stats", response_model=None)
async def get_dashboard_stats() -> dict[str, Any] | JSONResponse:
    """Récupère les statistiques agrégées du dashboard, mises en cache (Issue #279).

    Agrège en un seul payload les 6 sources consommées par les 14 tuiles
    "Informations générales" de la page d'accueil. Mis en cache 5 minutes
    (voir DashboardStatsCacheService) pour éviter de tout recalculer à
    chaque affichage de la page.
    """
    try:
        cached = dashboard_stats_cache_service.get_cached()
        if cached is not None:
            return cached

        stats = await _compute_dashboard_stats()
        dashboard_stats_cache_service.set_cache(stats)
        return stats
    except Exception as e:
        logger.error(f"Erreur lors du calcul des statistiques dashboard: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/dashboard/stats/cache/invalidate", response_model=None)
async def invalidate_dashboard_stats_cache() -> dict[str, str] | JSONResponse:
    """Invalide le cache des statistiques dashboard (Issue #279).

    Appelé par le bouton "Actualiser" du dashboard, sur le même pattern
    que POST /api/calibre/cache/invalidate (Issue #199).
    """
    try:
        dashboard_stats_cache_service.invalidate_cache()
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error invalidating dashboard stats cache: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/avis/orphaned", response_model=list[dict[str, Any]])
async def get_orphaned_avis() -> list[dict[str, Any]]:
    """Liste les avis orphelins pour la page de nettoyage (Issue #271)."""
    try:
        return await orphaned_avis_service.list_orphaned_avis()
    except Exception as e:
        logger.error(f"Erreur lors de la récupération des avis orphelins: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {e!s}") from e


@app.put("/api/avis/{avis_id}")
async def update_avis(avis_id: str, request: Request) -> JSONResponse:
    """
    Met à jour un avis (résolution manuelle d'entité).

    Body: {
        "livre_oid": "string" (optionnel),
        "critique_oid": "string" (optionnel),
        "note": int (optionnel),
        "commentaire": "string" (optionnel)
    }
    """
    try:
        if mongodb_service.avis_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        data = await request.json()

        # Filtrer les champs autorisés à modifier
        allowed_fields = ["livre_oid", "critique_oid", "note", "commentaire"]
        update_data = {k: v for k, v in data.items() if k in allowed_fields}

        if not update_data:
            raise HTTPException(
                status_code=400,
                detail="Aucun champ valide à mettre à jour",
            )

        success = mongodb_service.update_avis(avis_id, update_data)

        if not success:
            raise HTTPException(status_code=404, detail="Avis non trouvé")

        return JSONResponse(content={"message": "Avis mis à jour avec succès"})

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/avis/{avis_id}")
async def delete_avis(avis_id: str) -> JSONResponse:
    """
    Supprime un avis.

    Args:
        avis_id: L'ID de l'avis à supprimer
    """
    try:
        if mongodb_service.avis_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        success = mongodb_service.delete_avis(avis_id)

        if not success:
            raise HTTPException(status_code=404, detail="Avis non trouvé")

        return JSONResponse(content={"message": "Avis supprimé avec succès"})

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/stats/avis")
async def get_avis_stats() -> JSONResponse:
    """
    Récupère les statistiques sur les avis structurés.

    Returns:
        {
            "total": int,
            "unresolved_livre": int,
            "unresolved_critique": int,
            "missing_note": int,
            "emissions_with_avis": int,
            "emissions_total": int,
            "emissions_without_avis": int
        }
    """
    try:
        if mongodb_service.avis_collection is None:
            raise HTTPException(
                status_code=500, detail="Service MongoDB non disponible"
            )

        stats = mongodb_service.get_avis_stats()

        # Compter le nombre total d'émissions
        emissions_total = 0
        if mongodb_service.emissions_collection is not None:
            emissions_total = mongodb_service.emissions_collection.count_documents({})

        stats["emissions_total"] = emissions_total
        stats["emissions_without_avis"] = emissions_total - stats["emissions_with_avis"]

        return JSONResponse(content=stats)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


# Variables globales pour la gestion propre du serveur
_server_instance: "uvicorn.Server | None" = None


def signal_handler(signum, frame):
    """Gestionnaire de signaux pour arrêt propre."""
    print(f"\n🛑 Signal {signum} reçu - Arrêt en cours...")

    # Arrêter le serveur proprement si disponible
    if _server_instance is not None:
        _server_instance.should_exit = True
        print("📡 Signal d'arrêt envoyé au serveur")

    # Forcer la fermeture des ressources
    with suppress(Exception):
        mongodb_service.disconnect()
        print("🔌 MongoDB déconnecté")

    # Nettoyer le fichier de découverte de port unifié
    with suppress(Exception):
        port_file = PortDiscovery.get_unified_port_file_path()
        PortDiscovery.cleanup_unified_port_file(port_file)
        print("🧹 Unified port discovery file cleaned up")


def find_free_port_or_default() -> int:
    """Find a free port using priority strategy.

    Priority order:
    1. Environment variable API_PORT if specified (current behavior)
    2. Default preferred port 54321 (try first)
    3. Fallback range 54322-54350 (scan for first available)

    Returns:
        Available port number

    Raises:
        ValueError: If environment variable contains invalid port number
        RuntimeError: If no available port is found in the range
    """
    # 1. Check environment variable first
    if "API_PORT" in os.environ:
        api_port_str = os.getenv("API_PORT")
        if api_port_str is None:
            # Should not happen since we checked the key exists, but satisfy mypy
            raise ValueError("API_PORT environment variable is None")
        try:
            return int(api_port_str)
        except (TypeError, ValueError) as e:
            raise ValueError(
                f"Invalid API_PORT environment variable: {api_port_str}"
            ) from e

    # Get the same host that will be used by the server
    host = os.getenv("API_HOST", "0.0.0.0")

    # 2. Try preferred default port 54321
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind((host, 54321))
            return 54321
    except OSError:
        # Port 54321 is occupied, continue to fallback range
        pass

    # 3. Scan fallback range 54322-54350 (29 attempts)
    return PortDiscovery.find_available_port(
        start_port=54322, max_attempts=29, host=host
    )


def main():
    """Fonction principale pour démarrer le serveur."""
    global _server_instance

    import signal

    import uvicorn

    # Enregistrer les gestionnaires de signaux
    signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
    signal.signal(signal.SIGTERM, signal_handler)  # Termination

    host = os.getenv("API_HOST", "0.0.0.0")
    port = find_free_port_or_default()

    # Determine if port was automatically selected
    port_auto_selected = "API_PORT" not in os.environ
    port_message = f"🚀 Démarrage du serveur sur {host}:{port}"
    if port_auto_selected:
        port_message += " (port automatiquement sélectionné)"

    print(port_message)
    print("🛡️ Garde-fou mémoire activé")

    # Create unified port discovery file for frontend
    port_file = PortDiscovery.get_unified_port_file_path()
    PortDiscovery.write_backend_info_to_unified_file(port_file, port, host)
    print(f"📡 Unified port discovery file created: {port_file}")

    try:
        # Créer la configuration uvicorn avec des paramètres pour un arrêt propre
        config = uvicorn.Config(
            app,
            host=host,
            port=port,
            access_log=False,
            server_header=False,
            date_header=False,
            lifespan="on",
            # Paramètres pour un arrêt plus propre
            timeout_keep_alive=5,
            timeout_graceful_shutdown=10,
        )

        # Créer le serveur et le garder en référence globale
        _server_instance = uvicorn.Server(config)

        # Démarrer le serveur
        _server_instance.run()

    except KeyboardInterrupt:
        print("\n⚠️ Interruption clavier détectée")
    except Exception as e:
        print(f"❌ Erreur serveur: {e}")
    finally:
        # Nettoyage final garanti
        print("🧹 Nettoyage final...")
        with suppress(Exception):
            mongodb_service.disconnect()
        with suppress(Exception):
            port_file = PortDiscovery.get_unified_port_file_path()
            PortDiscovery.cleanup_unified_port_file(port_file)
        print("✅ Arrêt complet")


if __name__ == "__main__":
    main()

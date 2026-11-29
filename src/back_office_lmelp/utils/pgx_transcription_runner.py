"""Orchestrateur de la file de transcription PGX (Issue #302).

Singleton calqué sur MigrationRunner (utils/migration_runner.py) : traite
séquentiellement tous les épisodes sans transcription au moment du
lancement — une seule machine PGX, pas de parallélisme possible. Déclenché
par POST /api/pgx/transcription/start, suivi par polling GET
/api/pgx/transcription/progress (pas de SSE, cf. convention du projet).
"""

import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId

from ..services import pgx_service
from ..services.mongodb_service import mongodb_service
from ..services.passages_service import passages_service
from ..services.pgx_service import PgxError
from ..services.stats_service import stats_service
from ..settings import settings
from .ntfy import send_ntfy_notification
from .sortie_whisper import lire_sortie_whisper


logger = logging.getLogger(__name__)


# Un épisode interrompu par la perte de PGX se reprend au plus ce nombre de fois :
# au-delà (PGX qui décroche à chaque essai), il compte comme un échec
REPRISES_MAX_PAR_EPISODE = 3


class PgxTranscriptionRunner:
    """Singleton pour gérer un seul traitement de file PGX à la fois."""

    _instance: "PgxTranscriptionRunner | None" = None
    _lock = asyncio.Lock()

    def __new__(cls) -> "PgxTranscriptionRunner":
        """Ensure singleton pattern."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self) -> None:
        """Initialize the runner state."""
        self.is_running = False
        self.episode_ids: list[str] = []
        self.current_episode_id: str | None = None
        self.current_episode_index: int = 0
        self.processed: list[dict[str, Any]] = []
        self.start_time: datetime | None = None
        self.logs: list[str] = []
        self.last_update: datetime | None = None
        self.retry_pending: bool = False
        self.next_attempt_at: datetime | None = None
        self.retry_attempts: list[dict[str, Any]] = []
        self.current_log_id: str | None = None
        # Retranscription horodatée de l'archive (#427) : la même boucle, sur
        # les épisodes sans Segments, avec un seul bilan ntfy à la fin
        self.archive: bool = False
        # épisodes de l'archive : un nouvel épisode arrivé pendant la passe
        # garde sa notification et ne compte pas dans le bilan
        self.archive_ids: set[str] = set()
        # Réveille l'attente horaire du retry à la demande de l'UI (Issue #402)
        self._retry_now_event = asyncio.Event()

    @classmethod
    def get_instance(cls) -> "PgxTranscriptionRunner":
        """Get the singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _log(self, message: str) -> None:
        now = datetime.now(UTC)
        local_now = now.astimezone(ZoneInfo("Europe/Paris"))
        self.logs.append(f"{local_now.strftime('%d/%m/%y %H:%M:%S')} - {message}")
        if len(self.logs) > 200:
            self.logs = self.logs[-200:]
        self.last_update = now
        logger.info(message)

    async def start_transcription(
        self, trigger: str = "manual", archive: bool = False
    ) -> dict[str, Any]:
        """Démarre le traitement de la file d'épisodes sans transcription.

        Args:
            trigger: "manual" (bouton UI, défaut) ou "api" (déclenchement
                externe n8n/Automatisch). "api" active le retry horaire
                automatique si PGX est injoignable (Issue #309) ;
                "manual" garde le comportement d'abandon immédiat.
            archive: retranscrire avec la sortie horodatée les épisodes qui
                ont un audio mais pas de Segments (#427). Même traitement par
                épisode ; pas de notification par épisode, un bilan à la fin.

        Returns:
            {"status": "already_running"} si un traitement est déjà en cours,
            {"status": "nothing_to_do"} si aucun épisode n'est en attente,
            {"status": "started", "episode_count": N} sinon.
        """
        async with self._lock:
            if self.is_running:
                return {"status": "already_running"}

            episodes = (
                passages_service.episodes_sans_segments()
                if archive
                else stats_service.get_episodes_without_transcription()
            )
            if not episodes:
                return {"status": "nothing_to_do"}

            self.is_running = True
            self.archive = archive
            self.archive_ids = {ep["id"] for ep in episodes} if archive else set()
            self.episode_ids = [ep["id"] for ep in episodes]
            self.current_episode_id = None
            self.current_episode_index = 0
            self.processed = []
            self.start_time = datetime.now(UTC)
            self.logs = []
            self.last_update = self.start_time
            self.retry_pending = False
            self.next_attempt_at = None
            self.retry_attempts = []
            self.current_log_id = None

            asyncio.create_task(self._run(trigger))

            return {"status": "started", "episode_count": len(episodes)}

    async def _send_notification(self, title: str, message: str) -> None:
        await send_ntfy_notification(
            settings.ntfy_server_url, settings.ntfy_topic, title, message
        )

    def _persist_pending_retry_cycle(self, trigger: str) -> None:
        """Persiste le cycle dès la première tentative de retry ratée
        (Issue #313), pour que l'utilisateur voie qu'un cycle est en cours
        dans l'historique sans attendre sa fin (potentiellement des heures
        plus tard). Statut 'pgx' — mis à jour ensuite au fil des tentatives
        puis avec le statut définitif à la fin du cycle."""
        log_document = self._build_log_document(trigger, "pgx", finished=False)
        try:
            self.current_log_id = mongodb_service.insert_pgx_transcription_log(
                dict(log_document)
            )
        except Exception as exc:  # noqa: BLE001 - la persistance ne doit jamais casser le run
            logger.error(f"Erreur lors de la persistance anticipée du log PGX: {exc}")

    def _sync_retry_attempts_to_log(self) -> None:
        """Met à jour le document déjà persisté avec les tentatives de retry
        au fur et à mesure (Issue #313)."""
        if self.current_log_id is None:
            return
        try:
            mongodb_service.update_pgx_transcription_log(
                self.current_log_id, {"retry_attempts": list(self.retry_attempts)}
            )
        except Exception as exc:  # noqa: BLE001 - la persistance ne doit jamais casser le run
            logger.error(f"Erreur lors de la mise à jour du log PGX: {exc}")

    @staticmethod
    async def _locate_pgx() -> pgx_service.PgxLocation:
        """Localise PGX d'après sa clé d'hôte (Issue #362, ADR 0002)."""
        host = settings.pgx_host
        host_key = settings.pgx_host_key
        if not host or not host_key:
            return pgx_service.PgxLocation(None, "Configuration PGX incomplète")
        return await pgx_service.locate_pgx(
            host=host,
            host_key=host_key,
            candidates=settings.pgx_host_candidates,
        )

    async def _wait_for_reachable_with_retry(self, trigger: str) -> str | None:
        """Retry horaire de localisation de PGX, plafonné (Issues #309, #362).

        Notifie une seule fois au premier échec (pas à chaque tentative),
        pour que l'utilisateur sache qu'il doit allumer PGX. Retourne
        l'adresse où PGX a été retrouvée, None si le plafond est dépassé.
        """
        retry_deadline = datetime.now(UTC) + timedelta(
            hours=settings.pgx_transcription_retry_max_hours
        )
        self.retry_attempts.append(
            {"attempted_at": datetime.now(UTC).isoformat(), "reachable": False}
        )
        first_attempt = True
        while datetime.now(UTC) < retry_deadline:
            self.retry_pending = True
            self.next_attempt_at = datetime.now(UTC) + timedelta(
                hours=settings.pgx_transcription_retry_interval_hours
            )
            self._log(
                "PGX injoignable — nouvelle tentative dans "
                f"{settings.pgx_transcription_retry_interval_hours}h"
            )
            if first_attempt:
                interval_h = settings.pgx_transcription_retry_interval_hours
                max_h = settings.pgx_transcription_retry_max_hours
                await self._send_notification(
                    "PGX injoignable — transcription en attente",
                    "Allumez PGX pour reprendre la transcription. Nouvelle "
                    f"tentative automatique toutes les {interval_h}h pendant "
                    f"{max_h}h.",
                )
                self._persist_pending_retry_cycle(trigger)
                first_attempt = False

            await self._wait_for_next_attempt(
                settings.pgx_transcription_retry_interval_hours * 3600
            )

            location = await self._locate_pgx()
            self.retry_attempts.append(
                {
                    "attempted_at": datetime.now(UTC).isoformat(),
                    "reachable": location.address is not None,
                }
            )
            self._sync_retry_attempts_to_log()
            if location.address is not None:
                self.retry_pending = False
                self.next_attempt_at = None
                self._log(f"{location.detail} — reprise du traitement")
                return location.address

        self.retry_pending = False
        self.next_attempt_at = None
        return None

    async def _wait_for_next_attempt(self, seconds: float) -> None:
        """Attend la prochaine tentative, ou moins si l'UI la demande (Issue #402).

        Course entre l'intervalle horaire et `request_retry_now()` : la
        première qui se termine relance la localisation de PGX.
        """
        self._retry_now_event.clear()
        sleep_task = asyncio.create_task(asyncio.sleep(seconds))
        wake_task = asyncio.create_task(self._retry_now_event.wait())
        try:
            await asyncio.wait(
                {sleep_task, wake_task}, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            for task in (sleep_task, wake_task):
                task.cancel()

    def request_retry_now(self) -> dict[str, Any]:
        """Avance la prochaine tentative d'un cycle en attente de PGX (Issue #402).

        Le cycle relocalise PGX tout de suite ; s'il ne la trouve pas,
        l'attente horaire reprend, avec le même plafond.
        """
        if not self.retry_pending:
            return {"status": "no_pending_retry"}
        self._log("Nouvelle tentative demandée depuis l'interface")
        self._retry_now_event.set()
        return {"status": "retrying"}

    def _append_new_pending_episodes(self) -> None:
        """Ajoute au cycle en cours les épisodes arrivés pendant le cycle (Issue #402).

        Un épisode déjà dans la liste (traité, en échec ou à venir) n'est
        jamais rajouté : un échec n'est pas retenté dans le même cycle.
        """
        try:
            pending = stats_service.get_episodes_without_transcription()
        except Exception as exc:  # noqa: BLE001 - la relecture ne doit jamais casser le run
            logger.error(f"Erreur lors de la relecture de la file PGX: {exc}")
            return
        known = set(self.episode_ids)
        new_ids = [ep["id"] for ep in pending if ep["id"] not in known]
        if new_ids:
            if self.archive:
                # pendant la retranscription de l'archive (~19 h), un nouvel
                # épisode passe juste après l'épisode en cours
                position = self.current_episode_index + 1
                self.episode_ids[position:position] = new_ids
            else:
                self.episode_ids.extend(new_ids)
            self._log(f"{len(new_ids)} épisode(s) ajouté(s) au cycle en cours")

    async def _has_orphan_mp3(
        self,
        local_audio_path: str,
        remote_mp3_path: str,
        remote_txt_path: str,
        *,
        host: str,
        user: str,
        key_path: str,
    ) -> bool:
        """Détecte un mp3 converti resté sur PGX sans transcription (Issue #320).

        Whisper saute la conversion quand le mp3 existe : renvoyer le m4a ne crée
        alors aucun job de transcription. Un audio déjà en .mp3 n'est pas concerné,
        son renvoi crée un job.
        """
        if local_audio_path.endswith(".mp3"):
            return False
        return await pgx_service.remote_file_exists(
            remote_mp3_path, host=host, user=user, key_path=key_path
        ) and not await pgx_service.remote_file_exists(
            remote_txt_path, host=host, user=user, key_path=key_path
        )

    def _enregistrer_segments(
        self, episode_id: str, titre: str, whisper: dict[str, Any]
    ) -> None:
        """Enregistre les Segments et repère les Passages (#427).

        Un échec ici ne fait pas échouer la transcription, déjà enregistrée :
        il est seulement journalisé.
        """
        try:
            passages_service.enregistrer_segments(episode_id, whisper)
        except Exception as exc:  # noqa: BLE001 - la transcription reste acquise
            self._log(f"{titre}: Segments non enregistrés ({exc})")

    @staticmethod
    def _format_episode_date(episode_date: datetime) -> str:
        """Formate la date d'un épisode pour affichage (dd/mm/yy)."""
        return episode_date.strftime("%d/%m/%y")

    def _build_log_document(
        self,
        trigger: str,
        status: str,
        error_message: str | None = None,
        finished: bool = True,
    ) -> dict[str, Any]:
        """Construit le document de cycle persisté dans pgx_transcription_logs.

        `finished=False` pour le document intermédiaire persisté dès l'entrée
        en retry (Issue #313) : le cycle n'est pas terminé, `finished_at` ne
        doit donc pas prendre l'heure de cet instant intermédiaire (trompeur
        pour l'affichage — donnerait la date de la 1re tentative ratée
        plutôt que la vraie fin de cycle).
        """
        return {
            "started_at": self.start_time.isoformat() if self.start_time else None,
            "finished_at": datetime.now(UTC).isoformat() if finished else None,
            "trigger": trigger,
            "status": status,
            "episode_ids": list(self.episode_ids),
            "episodes": list(self.processed),
            "retry_attempts": list(self.retry_attempts),
            # en archive, le bilan de fin de cycle est toujours envoyé
            "notification_sent": self.archive or bool(self.processed),
            "error_message": error_message,
            "archive": self.archive,
        }

    async def _finalize_cycle(
        self, trigger: str, status: str, error_message: str | None = None
    ) -> None:
        """Persiste l'historique du cycle (Issue #309).

        Les notifications ntfy sont envoyées au fil de l'eau, par épisode
        (succès/échec) ou au premier échec de joignabilité — jamais ici en
        résumé groupé (même logique que RssSyncService : un message par
        événement, pas de synthèse de fin de cycle).
        """
        log_document = self._build_log_document(trigger, status, error_message)
        try:
            if self.current_log_id is not None:
                mongodb_service.update_pgx_transcription_log(
                    self.current_log_id, dict(log_document)
                )
            else:
                mongodb_service.insert_pgx_transcription_log(dict(log_document))
        except Exception as exc:  # noqa: BLE001 - la persistance ne doit jamais casser le run
            logger.error(f"Erreur lors de la persistance du log PGX: {exc}")

    async def _run(self, trigger: str = "manual") -> None:
        """Traite la file d'épisodes séquentiellement."""
        status = "success"
        error_message: str | None = None
        try:
            host = settings.pgx_host
            user = settings.pgx_user
            key_path = settings.pgx_ssh_key_path
            remote_audio_root = settings.pgx_remote_audio_root
            remote_transcription_root = settings.pgx_remote_transcription_root
            transcription_timeout_s = settings.pgx_transcription_timeout_s
            poll_interval_s = settings.pgx_poll_interval_s
            host_key = settings.pgx_host_key

            if not (
                host
                and user
                and key_path
                and remote_audio_root
                and remote_transcription_root
                and host_key
            ):
                self._log("Configuration PGX incomplète — abandon")
                status = "error"
                error_message = "Configuration PGX incomplète"
                return

            # Seule la clé d'hôte de PGX est acceptée par ssh/scp (ADR 0002)
            try:
                pgx_service.install_pgx_host_key(host_key)
            except ValueError as exc:
                self._log(f"PGX_HOST_KEY invalide — abandon ({exc})")
                status = "error"
                error_message = f"PGX_HOST_KEY invalide : {exc}"
                return

            pgx_reachability_checked = False
            abandoned = False
            # PGX perdue en cours de cycle : reprises d'un même épisode
            reprises = 0

            # `while` plutôt que `for` : un épisode interrompu par la perte de
            # PGX se reprend au même index une fois PGX retrouvée
            index = 0
            while index < len(self.episode_ids):
                episode_id = self.episode_ids[index]
                self.current_episode_id = episode_id
                self.current_episode_index = index
                episode = None
                titre = episode_id

                try:
                    episode = mongodb_service.get_episode_by_id(episode_id)
                    if episode is None:
                        raise PgxError(f"Épisode {episode_id} introuvable en base")

                    titre = episode.get("titre", episode_id)

                    year = str(episode["date"].year)
                    mp3_fullpath = os.path.join(
                        settings.audio_storage_path, episode["audio_rel_filename"]
                    )
                    base_locale = os.path.splitext(mp3_fullpath)[0]
                    stem = os.path.basename(base_locale)
                    local_txt_path = base_locale + ".txt"
                    local_json_path = base_locale + ".json"
                    # cache local seulement avec ses Segments : un .txt seul
                    # (transcrit avant -oj) ou un .json illisible repasse par PGX
                    whisper = lire_sortie_whisper(local_json_path)

                    if os.path.exists(local_txt_path) and whisper is not None:
                        self._log(
                            f"[{index + 1}/{len(self.episode_ids)}] {titre}: "
                            "transcription trouvée en cache local"
                        )
                        with open(local_txt_path) as f:
                            transcription_text = f.read()
                    else:
                        if not pgx_reachability_checked:
                            self._log("Localisation de PGX…")
                            location = await self._locate_pgx()
                            if location.address is None:
                                self._log(location.detail)
                                if trigger == "manual":
                                    self._log(
                                        "Vérifiez qu'elle est allumée et sur le "
                                        "réseau (aucun réveil automatique n'est "
                                        "tenté)"
                                    )
                                    return
                                address = await self._wait_for_reachable_with_retry(
                                    trigger
                                )
                                if address is None:
                                    self._log(
                                        "PGX toujours introuvable après "
                                        f"{settings.pgx_transcription_retry_max_hours}h "
                                        "— abandon du cycle"
                                    )
                                    abandoned = True
                                    break
                                host = address
                            else:
                                self._log(location.detail)
                                host = location.address
                            pgx_reachability_checked = True

                        remote_audio_dir = f"{remote_audio_root}/{year}"
                        remote_txt_path = (
                            f"{remote_transcription_root}/{year}/{stem}.txt"
                        )
                        # whisper écrit le .json horodaté (-oj) à côté du .txt :
                        # c'est lui qui signale une transcription terminée (#427)
                        remote_json_path = (
                            f"{remote_transcription_root}/{year}/{stem}.json"
                        )

                        # Reprise (Issue #337) : un cycle interrompu après la
                        # transcription laisse le .txt sur PGX. Le rapatrier
                        # directement, sans renvoyer l'audio ni attendre.
                        transcription_on_pgx = await pgx_service.remote_file_exists(
                            remote_json_path, host=host, user=user, key_path=key_path
                        )
                        if transcription_on_pgx:
                            self._log(
                                f"[{index + 1}/{len(self.episode_ids)}] {titre}: "
                                "transcription déjà présente sur PGX, rapatriement…"
                            )
                        elif await self._has_orphan_mp3(
                            mp3_fullpath,
                            f"{remote_audio_dir}/{stem}.mp3",
                            remote_json_path,
                            host=host,
                            user=user,
                            key_path=key_path,
                        ):
                            self._log(
                                f"[{index + 1}/{len(self.episode_ids)}] {titre}: "
                                "mp3 déjà sur PGX sans transcription, relance…"
                            )
                            await pgx_service.requeue_pgx_audio(
                                f"{settings.pgx_container_audio_root}/{year}/{stem}.mp3",
                                container=settings.pgx_whisper_container,
                                host=host,
                                user=user,
                                key_path=key_path,
                            )
                        else:
                            self._log(
                                f"[{index + 1}/{len(self.episode_ids)}] {titre}: envoi…"
                            )
                            await pgx_service.send_audio_to_pgx(
                                mp3_fullpath,
                                remote_audio_dir,
                                host=host,
                                user=user,
                                key_path=key_path,
                            )

                        if not transcription_on_pgx:
                            self._log(
                                f"[{index + 1}/{len(self.episode_ids)}] {titre}: "
                                "attente…"
                            )
                            if not await pgx_service.wait_for_pgx_transcription(
                                remote_json_path,
                                host=host,
                                user=user,
                                key_path=key_path,
                                timeout_s=transcription_timeout_s,
                                poll_interval_s=poll_interval_s,
                            ):
                                raise PgxError(
                                    f"Timeout: transcription non disponible sur "
                                    f"PGX après {transcription_timeout_s}s"
                                )

                            self._log(
                                f"[{index + 1}/{len(self.episode_ids)}] {titre}: "
                                "rapatriement…"
                            )
                        transcription_text = (
                            await pgx_service.fetch_transcription_from_pgx(
                                remote_txt_path,
                                local_txt_path,
                                host=host,
                                user=user,
                                key_path=key_path,
                            )
                        )
                        whisper = await pgx_service.fetch_segments_from_pgx(
                            remote_json_path,
                            local_json_path,
                            host=host,
                            user=user,
                            key_path=key_path,
                            attente_s=poll_interval_s,
                        )

                    if mongodb_service.episodes_collection is None:
                        raise PgxError("Connexion MongoDB non établie")
                    mongodb_service.episodes_collection.update_one(
                        {"_id": ObjectId(episode_id)},
                        {"$set": {"transcription": transcription_text}},
                    )
                    self._enregistrer_segments(episode_id, titre, whisper)
                    self._log(
                        f"[{index + 1}/{len(self.episode_ids)}] {titre}: terminé ✅"
                    )
                    self.processed.append(
                        {
                            "episode_id": episode_id,
                            "titre": titre,
                            "date": episode["date"].isoformat(),
                            "success": True,
                            "error": None,
                        }
                    )
                    if episode_id not in self.archive_ids:
                        episode_date_str = self._format_episode_date(episode["date"])
                        await self._send_notification(
                            "Nouvel épisode Le Masque et la Plume transcrit — "
                            f"{episode_date_str}",
                            titre,
                        )
                except PgxError as exc:
                    # PGX a perdu le réseau en cours de cycle : ce n'est pas un
                    # échec de l'épisode. La file attend PGX (même attente que
                    # pour un déclenchement automatique, alerte ntfy comprise),
                    # puis reprend au même épisode.
                    if pgx_reachability_checked and reprises < REPRISES_MAX_PAR_EPISODE:
                        location = await self._locate_pgx()
                        if location.address is None:
                            self._log(
                                f"[{index + 1}/{len(self.episode_ids)}] {titre}: "
                                f"PGX perdue ({location.detail}) — file en pause"
                            )
                            address = await self._wait_for_reachable_with_retry(trigger)
                            if address is None:
                                self._log(
                                    "PGX toujours introuvable après "
                                    f"{settings.pgx_transcription_retry_max_hours}h "
                                    "— abandon du cycle"
                                )
                                abandoned = True
                                break
                            host = address
                            reprises += 1
                            continue
                    self._log(f"[{index + 1}/{len(self.episode_ids)}] Échec: {exc}")
                    self.processed.append(
                        {
                            "episode_id": episode_id,
                            "titre": titre,
                            "date": episode["date"].isoformat()
                            if episode is not None
                            else None,
                            "success": False,
                            "error": str(exc),
                        }
                    )
                    if episode_id not in self.archive_ids:
                        if episode is not None:
                            episode_date_str = self._format_episode_date(
                                episode["date"]
                            )
                            title = f"Échec transcription PGX — {episode_date_str}"
                        else:
                            title = "Échec transcription PGX"
                        await self._send_notification(
                            title,
                            f"{titre} : erreur technique, voir l'historique dans "
                            "lmelp pour le détail",
                        )

                # La boucle voit les ids ajoutés en fin de liste (Issue #402)
                self._append_new_pending_episodes()
                index += 1
                reprises = 0

            failed_count = sum(1 for entry in self.processed if not entry["success"])
            if abandoned:
                status = "pgx"
            elif failed_count > 0:
                status = "error"
            else:
                status = "success"
        except Exception as exc:  # noqa: BLE001 - garde-fou pour toujours libérer is_running
            self._log(f"Erreur inattendue du pipeline PGX: {exc}")
            status = "error"
            error_message = str(exc)
        finally:
            self.is_running = False
            self.current_episode_id = None
            if self.start_time is not None:
                await self._finalize_cycle(trigger, status, error_message)
                if self.archive:
                    await self._notifier_bilan_archive(error_message)
            self.archive = False
            self.archive_ids = set()

    async def _notifier_bilan_archive(self, error_message: str | None) -> None:
        """Un seul message pour toute la retranscription de l'archive ; il dit
        si la passe s'est arrêtée avant la fin (PGX injoignable, erreur)."""
        traites = [e for e in self.processed if e["episode_id"] in self.archive_ids]
        reussis = sum(1 for e in traites if e["success"])
        echecs = len(traites) - reussis
        restants = len(self.archive_ids) - len(traites)
        message = f"{reussis} épisode(s) retranscrit(s), {echecs} échec(s)"
        if restants:
            titre = "Retranscription de l'archive interrompue"
            message += f", {restants} non traité(s)"
            if error_message:
                message += f" ({error_message})"
        else:
            titre = "Archive retranscrite (horodatage)"
        try:
            await self._send_notification(titre, message)
        except Exception as exc:  # noqa: BLE001 - la notification ne casse rien
            logger.error(f"Bilan de la retranscription non notifié : {exc}")

    def get_status(self) -> dict[str, Any]:
        """Récupère l'état actuel de la file, consommé par le polling GET."""
        return {
            "is_running": self.is_running,
            "episode_ids": self.episode_ids,
            "current_episode_id": self.current_episode_id,
            "current_episode_index": self.current_episode_index,
            "processed": self.processed,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "logs": self.logs[-50:],
            "last_update": self.last_update.isoformat() if self.last_update else None,
            "retry_pending": self.retry_pending,
            "next_attempt_at": self.next_attempt_at.isoformat()
            if self.next_attempt_at
            else None,
            "archive": self.archive,
        }


pgx_transcription_runner = PgxTranscriptionRunner.get_instance()

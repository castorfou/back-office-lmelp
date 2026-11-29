"""PGX perd le réseau pendant un cycle : la file se met en pause, puis reprend.

Un épisode qui échoue alors que PGX n'est plus joignable n'est pas un échec de
l'épisode : la file attend PGX (attente horaire, alerte ntfy au premier essai,
« Réessayer maintenant »), puis reprend au même épisode. Seul un échec alors
que PGX répond compte comme un échec. Même mécanisme que l'attente au démarrage
d'un déclenchement automatique, enveloppant la boucle existante.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from back_office_lmelp.services.pgx_service import PgxError, PgxLocation
from back_office_lmelp.utils.pgx_transcription_runner import PgxTranscriptionRunner


EP1_ID = "507f1f77bcf86cd799439011"
EP2_ID = "507f1f77bcf86cd799439012"
PGX_TROUVEE = PgxLocation("192.168.50.151", "PGX trouvée en 192.168.50.151")
PGX_PERDUE = PgxLocation(None, "192.168.50.151 ne répond pas sur le port 22")


@pytest.fixture(autouse=True)
def reset_singleton() -> Iterator[None]:
    PgxTranscriptionRunner._instance = None
    yield
    PgxTranscriptionRunner._instance = None


def _episode(episode_id: str, titre: str) -> dict[str, Any]:
    return {
        "_id": episode_id,
        "titre": titre,
        "date": datetime(2026, 3, 1, tzinfo=UTC),
        "audio_rel_filename": "2026/episode.mp3",
        "transcription": None,
    }


async def _cycle(
    tmp_path: Path,
    *,
    envois: list[Any],
    localisations: list[PgxLocation],
    attente: Any,
    trigger: str = "manual",
) -> tuple[Any, Any, Any]:
    """Un cycle sur deux épisodes. `envois` : effet de chaque envoi d'audio
    (None = réussi, une exception = échec). `localisations` : réponses
    successives de la localisation de PGX. `attente` : ce que rend l'attente
    horaire (adresse retrouvée, ou None au bout du plafond)."""
    runner = PgxTranscriptionRunner.get_instance()
    runner.episode_ids = [EP1_ID, EP2_ID]
    runner.is_running = True
    runner.start_time = datetime(2026, 3, 1, tzinfo=UTC)
    episodes = {
        EP1_ID: _episode(EP1_ID, "Episode Un"),
        EP2_ID: _episode(EP2_ID, "Episode Deux"),
    }

    with (
        patch(
            "back_office_lmelp.utils.pgx_transcription_runner.mongodb_service"
        ) as mongo,
        patch("back_office_lmelp.utils.pgx_transcription_runner.settings") as reglages,
        patch("back_office_lmelp.utils.pgx_transcription_runner.pgx_service") as pgx,
        patch("back_office_lmelp.utils.pgx_transcription_runner.passages_service"),
        patch(
            "back_office_lmelp.utils.pgx_transcription_runner.stats_service"
        ) as stats,
        patch.object(runner, "_send_notification", new=AsyncMock()),
        patch.object(
            runner, "_wait_for_reachable_with_retry", new=AsyncMock(side_effect=attente)
        ) as attendre,
    ):
        stats.get_episodes_without_transcription = MagicMock(return_value=[])
        mongo.get_episode_by_id = MagicMock(side_effect=lambda eid: episodes[eid])
        mongo.episodes_collection.update_one = MagicMock()
        mongo.insert_pgx_transcription_log = MagicMock()
        reglages.pgx_host = "192.168.50.151"
        reglages.pgx_user = "pgxuser"
        reglages.pgx_ssh_key_path = "/keys/pgx_ed25519"
        reglages.pgx_remote_audio_root = "/data/audios"
        reglages.pgx_remote_transcription_root = "/data/transcriptions"
        reglages.pgx_transcription_timeout_s = 1800.0
        reglages.pgx_poll_interval_s = 10.0
        reglages.pgx_transcription_retry_max_hours = 24
        reglages.audio_storage_path = str(tmp_path)
        pgx.locate_pgx = AsyncMock(side_effect=localisations)
        pgx.remote_file_exists = AsyncMock(return_value=False)
        pgx.send_audio_to_pgx = AsyncMock(side_effect=envois)
        pgx.wait_for_pgx_transcription = AsyncMock(return_value=True)
        pgx.fetch_segments_from_pgx = AsyncMock(return_value={"transcription": []})
        pgx.fetch_transcription_from_pgx = AsyncMock(return_value="Transcription")

        await runner._run(trigger)
        return runner, attendre, mongo


@pytest.mark.asyncio
async def test_pgx_perdue_en_cours_de_cycle_met_la_file_en_pause_puis_reprend(tmp_path):
    runner, attendre, _ = await _cycle(
        tmp_path,
        # l'envoi du 1er épisode échoue (réseau coupé), puis tout passe
        envois=[PgxError("scp: Connection timed out"), None, None],
        localisations=[PGX_TROUVEE, PGX_PERDUE],
        attente=["192.168.50.151"],
    )

    # pause même en déclenchement manuel, puis reprise AU MÊME épisode
    attendre.assert_awaited_once_with("manual")
    assert [(e["episode_id"], e["success"]) for e in runner.processed] == [
        (EP1_ID, True),
        (EP2_ID, True),
    ]
    assert any("PGX perdue" in ligne for ligne in runner.logs)


@pytest.mark.asyncio
async def test_pgx_toujours_perdue_au_bout_du_plafond_abandonne_le_cycle(tmp_path):
    runner, _, mongo = await _cycle(
        tmp_path,
        envois=[PgxError("scp: Connection timed out")],
        localisations=[PGX_TROUVEE, PGX_PERDUE],
        attente=[None],
    )

    # l'épisode n'est pas compté en échec, le suivant n'est pas tenté
    assert runner.processed == []
    document = mongo.insert_pgx_transcription_log.call_args.args[0]
    assert document["status"] == "pgx"


@pytest.mark.asyncio
async def test_un_echec_alors_que_pgx_repond_reste_un_echec(tmp_path):
    runner, attendre, _ = await _cycle(
        tmp_path,
        envois=[PgxError("scp: No such file or directory"), None],
        localisations=[PGX_TROUVEE, PGX_TROUVEE],
        attente=[],
    )

    attendre.assert_not_awaited()
    assert [(e["episode_id"], e["success"]) for e in runner.processed] == [
        (EP1_ID, False),
        (EP2_ID, True),
    ]


@pytest.mark.asyncio
async def test_un_episode_ne_se_reprend_pas_sans_fin_si_pgx_decroche_a_chaque_fois(
    tmp_path,
):
    perdu = PgxError("scp: Connection timed out")
    runner, attendre, _ = await _cycle(
        tmp_path,
        # le 1er épisode échoue à chaque fois, PGX décroche puis revient
        envois=[perdu, perdu, perdu, perdu, None],
        localisations=[PGX_TROUVEE, PGX_PERDUE, PGX_PERDUE, PGX_PERDUE],
        attente=["192.168.50.151"] * 3,
    )

    # trois reprises au plus, puis l'épisode compte en échec et la file avance
    assert attendre.await_count == 3
    assert [(e["episode_id"], e["success"]) for e in runner.processed] == [
        (EP1_ID, False),
        (EP2_ID, True),
    ]


@pytest.mark.asyncio
async def test_la_pause_envoie_une_alerte_ntfy_et_la_reprise_continue_la_file(tmp_path):
    """La vraie attente horaire (sans attendre une heure) : une alerte au premier
    essai, puis PGX retrouvée, la file reprend."""
    runner = PgxTranscriptionRunner.get_instance()
    runner.episode_ids = [EP1_ID]
    runner.is_running = True
    runner.start_time = datetime(2026, 3, 1, tzinfo=UTC)

    with (
        patch(
            "back_office_lmelp.utils.pgx_transcription_runner.mongodb_service"
        ) as mongo,
        patch("back_office_lmelp.utils.pgx_transcription_runner.settings") as reglages,
        patch("back_office_lmelp.utils.pgx_transcription_runner.pgx_service") as pgx,
        patch("back_office_lmelp.utils.pgx_transcription_runner.passages_service"),
        patch(
            "back_office_lmelp.utils.pgx_transcription_runner.stats_service"
        ) as stats,
        patch.object(runner, "_send_notification", new=AsyncMock()) as notifier,
        patch.object(runner, "_wait_for_next_attempt", new=AsyncMock()),
    ):
        stats.get_episodes_without_transcription = MagicMock(return_value=[])
        mongo.get_episode_by_id = MagicMock(return_value=_episode(EP1_ID, "Episode Un"))
        mongo.episodes_collection.update_one = MagicMock()
        mongo.insert_pgx_transcription_log = MagicMock(return_value="log1")
        reglages.pgx_host = "192.168.50.151"
        reglages.pgx_user = "pgxuser"
        reglages.pgx_ssh_key_path = "/keys/pgx_ed25519"
        reglages.pgx_remote_audio_root = "/data/audios"
        reglages.pgx_remote_transcription_root = "/data/transcriptions"
        reglages.pgx_transcription_timeout_s = 1800.0
        reglages.pgx_poll_interval_s = 10.0
        reglages.pgx_transcription_retry_interval_hours = 1.0
        reglages.pgx_transcription_retry_max_hours = 24.0
        reglages.audio_storage_path = str(tmp_path)
        pgx.locate_pgx = AsyncMock(side_effect=[PGX_TROUVEE, PGX_PERDUE, PGX_TROUVEE])
        pgx.remote_file_exists = AsyncMock(return_value=False)
        pgx.send_audio_to_pgx = AsyncMock(
            side_effect=[PgxError("scp: timed out"), None]
        )
        pgx.wait_for_pgx_transcription = AsyncMock(return_value=True)
        pgx.fetch_segments_from_pgx = AsyncMock(return_value={"transcription": []})
        pgx.fetch_transcription_from_pgx = AsyncMock(return_value="Transcription")

        await runner._run("manual")

    titres = [c.args[0] for c in notifier.call_args_list]
    assert titres[0] == "PGX injoignable — transcription en attente"
    assert titres[1].startswith("Nouvel épisode Le Masque et la Plume transcrit")
    assert [e["success"] for e in runner.processed] == [True]
    assert runner.retry_pending is False

"""Un même livre coup de cœur de deux critiques compte pour un seul livre (Issue #448).

Émission du 02/09/2012 : la section 2 du résumé cite « La Déesse des petites
victoires » de Yannick Grannec sur deux lignes, une par critique, avec une
casse différente. Ce livre doit compter une seule fois et ses deux avis doivent
pointer vers le même livre en base.
"""

from bson import ObjectId

from back_office_lmelp.services.avis_extraction_service import AvisExtractionService


EMISSION_OID = "6b0c8922d68e758e20ad9830"  # pragma: allowlist secret

SUMMARY_20120902 = """## 1. LIVRES DISCUTÉS AU PROGRAMME du 2 septembre 2012

| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chef d'œuvre |
|--------|-------|---------|------------------------------|--------------|-------------|-------------|-------------|
| Philippe Djian | Oh… | Gallimard | **Jean-Louis Ezine**: Très convaincant. Note: 9 <br>**Nelly Kapriélian**: Très réussi. Note: 9 | 9.0 | 2 | Jean-Louis Ezine |  |
| Toni Morrison | Home | Christian Bourgois | **Michel Crépu**: Très beau livre. Note: 9 | 9.0 | 1 | Michel Crépu |  |
| François Bon | Autobiographie des objets | Seuil | **Michel Crépu**: Très beau livre. Note: 8 | 8.0 | 1 |  |  |
| Laurent Binet | Rien ne se passe comme prévu | Grasset | **Michel Crépu**: Terriblement déçu. Note: 3 | 3.0 | 1 |  |  |
| Olivier Adam | Les Lisières | Flammarion | **Michel Crépu**: Catastrophe. Note: 2 | 2.0 | 1 |  |  |

## 2. COUPS DE CŒUR DES CRITIQUES du 2 septembre 2012

| Auteur | Titre | Éditeur | Critique | Note | Commentaire |
|--------|-------|---------|----------|------|-------------|
| Yannick Grannec | La Déesse des petites victoires | Anne Carrière | Olivia de Lamberterie | <span style="background-color: #00C851; color: white;">9</span> | Premier roman sur Kurt Gödel. |
| Yannick Grannec | La déesse des petites victoires | Anne Carrière | Jean-Louis Ezine | <span style="background-color: #00C851; color: white;">9</span> | Livre le plus intelligent lu depuis longtemps. |
| Santiago H. Amigorena | La Première Défaite | P.O.L. | Nelly Kapriélian | <span style="background-color: #4CAF50; color: white;">8</span> | Hyper proustien. |
| Goliarda Sapienza | Moi, Jean Gabin | Attila | Michel Crépu | <span style="background-color: #4CAF50; color: white;">8</span> | Étonnant. |
"""

# Livres liés à l'épisode en base (titres réels de la prod)
DEESSE_ID = ObjectId("6b0c89a1d68e758e20ad984f")
LIVRES = [
    {"_id": ObjectId("6b0c89afd68e758e20ad9853"), "titre": "'Oh...'"},
    {"_id": ObjectId("6b0c89a0d68e758e20ad9848"), "titre": "Home"},
    {"_id": ObjectId("6b0c89a1d68e758e20ad984a"), "titre": "Autobiographie des objets"},
    {
        "_id": ObjectId("6b0c89a1d68e758e20ad984b"),
        "titre": "Rien ne se passe comme prévu",
    },
    {"_id": ObjectId("6b0c89a1d68e758e20ad984c"), "titre": "Les Lisières"},
    {"_id": DEESSE_ID, "titre": "La Déesse des petites victoires"},
    {"_id": ObjectId("6b0c89a2d68e758e20ad9850"), "titre": "La Première Défaite"},
    {"_id": ObjectId("6b0c89a2d68e758e20ad9852"), "titre": "Moi, Jean Gabin"},
]


def test_livre_coup_de_coeur_de_deux_critiques_compte_une_seule_fois():
    service = AvisExtractionService()
    avis = service.extract_avis_from_summary(SUMMARY_20120902, EMISSION_OID)

    resolved, stats = service.resolve_entities_with_stats(avis, LIVRES, [])

    assert stats["livres_summary"] == 8
    assert stats["unmatched"] == 0
    avis_deesse = [a for a in resolved if a["auteur_nom_extrait"] == "Yannick Grannec"]
    assert len(avis_deesse) == 2
    assert {a["livre_oid"] for a in avis_deesse} == {str(DEESSE_ID)}


# Avis stockés après extraction : même livre, deux graphies, deux critiques
EMISSION_ID = "6b0c8a00d68e758e20ad9900"  # pragma: allowlist secret
EPISODE_ID = "6b0c6c47d68e758e20ad94b5"  # pragma: allowlist secret
AVIS_STOCKES = [
    {
        "_id": ObjectId(),
        "emission_oid": EMISSION_ID,
        "livre_oid": str(DEESSE_ID),
        "match_phase": 1,
        "critique_oid": None,
        "commentaire": "Premier roman sur Kurt Gödel.",
        "note": 9,
        "section": "coup_de_coeur",
        "livre_titre_extrait": "La Déesse des petites victoires",
        "auteur_nom_extrait": "Yannick Grannec",
        "editeur_extrait": "Anne Carrière",
        "critique_nom_extrait": "Olivia de Lamberterie",
    },
    {
        "_id": ObjectId(),
        "emission_oid": EMISSION_ID,
        "livre_oid": str(DEESSE_ID),
        "match_phase": 1,
        "critique_oid": None,
        "commentaire": "Livre le plus intelligent lu depuis longtemps.",
        "note": 9,
        "section": "coup_de_coeur",
        "livre_titre_extrait": "La déesse des petites victoires",
        "auteur_nom_extrait": "Yannick Grannec",
        "editeur_extrait": "Anne Carrière",
        "critique_nom_extrait": "Jean-Louis Ezine",
    },
]


def test_pastille_emission_parfaite_avec_deux_graphies_du_meme_livre():
    from unittest.mock import MagicMock

    from back_office_lmelp.app import _calculate_emission_badge_status

    mongodb = MagicMock()
    mongodb.avis_collection.count_documents.return_value = 2
    mongodb.avis_collection.find.return_value = AVIS_STOCKES
    mongodb.livres_collection.count_documents.return_value = 1

    assert _calculate_emission_badge_status(EMISSION_ID, EPISODE_ID, mongodb) == (
        "perfect"
    )


def test_stats_avis_emission_comptent_un_livre_pour_deux_graphies():
    from unittest.mock import MagicMock, patch

    from fastapi.testclient import TestClient

    mongodb = MagicMock()
    mongodb.get_avis_by_emission.return_value = AVIS_STOCKES
    mongodb.critiques_collection = None
    mongodb.livres_collection = None
    mongodb.emissions_collection.find_one.return_value = None

    with patch("back_office_lmelp.app.mongodb_service", mongodb):
        from back_office_lmelp.app import app

        response = TestClient(app).get(f"/api/avis/by-emission/{EMISSION_ID}")

    assert response.status_code == 200
    stats = response.json()["matching_stats"]
    assert stats["livres_summary"] == 1
    assert stats["match_phase1"] == 1
    assert stats["unmatched"] == 0


def test_dashboard_ne_compte_pas_l_emission_en_probleme():
    from unittest.mock import MagicMock

    from back_office_lmelp.services.stats_service import stats_service

    collections = {
        "emissions": MagicMock(),
        "avis": MagicMock(),
        "livres": MagicMock(),
    }
    collections["emissions"].find.return_value = [
        {"_id": ObjectId(EMISSION_ID), "episode_id": ObjectId(EPISODE_ID)}
    ]
    collections["avis"].find.return_value = AVIS_STOCKES
    collections["livres"].find.return_value = [{"episodes": [EPISODE_ID]}]
    mongodb = MagicMock()
    mongodb.get_collection.side_effect = collections.__getitem__

    original = stats_service.mongodb_service
    stats_service.mongodb_service = mongodb
    try:
        assert stats_service._count_emissions_with_problems() == 0
    finally:
        stats_service.mongodb_service = original

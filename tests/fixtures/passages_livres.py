"""Livres traités d'une émission, pour les tests de Passages (Issue #482).

Un Passage ne se fige que sur un livre traité avec Babelio (relié à `livres`) :
chaque ligne du résumé reçoit ici son auteur et son livre en base.
"""

from typing import Any

from back_office_lmelp.utils.reperage_passages import livres_du_resume


def traiter_les_livres(db: Any, episode_oid: str, resume: str) -> None:
    for ligne in livres_du_resume(resume):
        if db.livres.find_one({"titre": ligne.titre, "episodes": episode_oid}):
            continue
        auteur = db.auteurs.insert_one({"nom": ligne.auteur}).inserted_id
        db.livres.insert_one(
            {"titre": ligne.titre, "auteur_id": auteur, "episodes": [episode_oid]}
        )


def tout_figer(client: Any, episode_oid: str) -> None:
    """Fige chaque Passage de référence de l'émission (un livre qui partage les
    bornes d'un autre est figé avec lui)."""
    etat = client.get(f"/api/episodes/{episode_oid}/passages?segments=false").json()
    for passage in etat["passages"]:
        if not passage["fige"] and not passage["partage_avec"]:
            reponse = client.post(f"/api/passages/{passage['id']}/figer")
            assert reponse.status_code == 200, reponse.text

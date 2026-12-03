"""Émissions en rouge sur le tableau de bord à cause de l'extraction (Issue #457).

Résumés réels de la prod, abrégés :

- 31/03/2013 : Michel Crépu « n'a pas eu le temps de le lire. Note: - ». Il n'a
  pas donné d'avis sur ce livre : aucune note ne manque.
- 15/09/2013 : « Un jour je m'en irai sans en avoir tout dit » est le coup de
  cœur de trois critiques, la première ligne écrivant « Jean d' Ormesson »
  (espace après l'apostrophe), les deux autres « Jean d'Ormesson ». Les trois
  avis désignent le même livre.
"""

from bson import ObjectId

from back_office_lmelp.services.avis_extraction_service import AvisExtractionService


SUMMARY_20130331 = """## 1. LIVRES DISCUTÉS AU PROGRAMME du 31 mars 2013

| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne | Nb critiques | Coup de cœur | Chef d'œuvre |
|--------|-------|---------|------------------------------|--------------|-------------|-------------|-------------|
| Tom Wolfe | Bloody Miami | Robert Laffont | **Patricia Martin**: Vite superficiel. Note: 4 <br>**Michel Crépu**: Impressionnant. Note: 7 | 5.5 | 2 |  |  |
| Joann Sfar | L’Eternel | Albin Michel | **Olivia de Lamberterie**: Adoré, élégant, sensible. Note: 8 <br>**Arnaud Viviant**: Gloubi-goulba de mythologie. Note: 6 <br>**Michel Crépu**: Passe son tour, n'a pas eu le temps de le lire. Note: - | <span style="background-color: #CDDC39; color: black;">7.0</span> | 2 | Olivia de Lamberterie |  |

## 2. COUPS DE CŒUR DES CRITIQUES du 31 mars 2013

| Auteur | Titre | Éditeur | Critique | Note | Commentaire |
|--------|-------|---------|----------|------|-------------|
| Kenneth Anger | Hollywood Babylone | Tristram | Arnaud Viviant | <span style="background-color: #00C851; color: white;">9</span> | Juste un chef d'œuvre. |
"""

SUMMARY_20130915 = """## 1. LIVRES DISCUTÉS AU PROGRAMME du 15 septembre 2013

|Auteur|Titre|Éditeur|Avis détaillés des critiques|Note moyenne|Nb critiques|Coup de cœur|Chef d'œuvre|
|--------|-------|---------|------------------------------|--------------|-------------|-------------|-------------|
|Jean Rolin|Ormuz|P.O.L.|**Michel Crépu**: Très beau texte. Note: 8 <br>**Arnaud Viviant**: Très fort. Note: 8|8.0|2|||

## 2. COUPS DE CŒUR DES CRITIQUES du 15 septembre 2013

|Auteur|Titre|Éditeur|Critique|Note|Commentaire|
|--------|-------|---------|----------|------|-------------|
|Jean d' Ormesson|Un jour je m'en irai sans en avoir tout dit|Robert Laffont|Olivia de Lamberterie|<span style="background-color: #00C851; color: white;">9</span>|Livre-macaron.|
|Jean d'Ormesson|Un jour je m'en irai sans en avoir tout dit|Robert Laffont|Arnaud Viviant|<span style="background-color: #00C851; color: white;">9</span>|Formidable.|
|Jean d'Ormesson|Un jour je m'en irai sans en avoir tout dit|Robert Laffont|Jean-Claude Raspiengeas|<span style="background-color: #00C851; color: white;">9</span>|Pure merveille.|
"""

ORMESSON_ID = ObjectId("6b0c9016d68e758e20ad995b")
LIVRES_20130915 = [
    {"_id": ObjectId("6b0c9015d68e758e20ad9957"), "titre": "Ormuz"},
    {"_id": ORMESSON_ID, "titre": "Un jour je m'en irai sans en avoir tout dit"},
]


def test_critique_sans_note_explicite_ne_donne_pas_d_avis():
    service = AvisExtractionService()

    avis = service.extract_avis_from_summary(SUMMARY_20130331, "emission")

    avis_eternel = [a for a in avis if a["auteur_nom_extrait"] == "Joann Sfar"]
    assert [a["critique_nom_extrait"] for a in avis_eternel] == [
        "Olivia de Lamberterie",
        "Arnaud Viviant",
    ]
    assert all(a["note"] is not None for a in avis)


def test_note_explicitement_absente_n_est_pas_une_entree_illisible():
    service = AvisExtractionService()

    assert service.find_unparsable_section1_entries(SUMMARY_20130331) == []


def test_coup_de_coeur_avec_espace_apres_apostrophe_dans_l_auteur():
    service = AvisExtractionService()
    avis = service.extract_avis_from_summary(SUMMARY_20130915, "emission")

    resolved, stats = service.resolve_entities_with_stats(avis, LIVRES_20130915, [])

    assert stats["livres_summary"] == 2
    assert stats["unmatched"] == 0
    avis_ormesson = [a for a in resolved if "Ormesson" in a["auteur_nom_extrait"]]
    assert len(avis_ormesson) == 3
    assert {a["livre_oid"] for a in avis_ormesson} == {str(ORMESSON_ID)}

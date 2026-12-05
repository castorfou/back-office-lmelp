"""Un livre cité par plusieurs critiques : toutes ses lignes sont corrigées.

Émission du 25/03/2012 : « Electrochoc » est cité par deux critiques
(coups de cœur d'Olivia de Lamberterie et de Michel Crépu), donc sur deux lignes
du tableau, alors que le cache n'a qu'une entrée pour ce livre.
"""

import pytest

from back_office_lmelp.utils.summary_updater import replace_book_in_summary


# Extrait du vrai résumé (phase 1) de l'émission du 25/03/2012.
SUMMARY_PHASE1 = """## 2. COUPS DE CŒUR DES CRITIQUES du 25 mars 2012

| Auteur | Titre | Éditeur | Critique | Note | Commentaire |
|--------|-------|---------|----------|------|-------------|
| Georges Perec | Le Condottier | (non précisé) | Patricia Martin | 9 | "Incroyable, génial" |
| Martine de Rabaudy | Electrochoc | Flammarion | Olivia de Lamberterie | 9 | "Livre difficile, grande noblesse" |
| Martine de Rabaudy | Electrochoc | Flammarion | Michel Crépu | 9 | "Sécheresse au bon sens du terme" |
"""


def test_should_rewrite_title_on_every_row_of_a_book_cited_by_several_critics():
    result = replace_book_in_summary(
        summary=SUMMARY_PHASE1,
        original_author="Martine de Rabaudy",
        original_title="Electrochoc",
        corrected_author="Martine de Rabaudy",
        corrected_title="Electrochocs",
    )

    assert (
        "| Martine de Rabaudy | Electrochocs | Flammarion | Olivia de Lamberterie"
        in result
    )
    assert "| Martine de Rabaudy | Electrochocs | Flammarion | Michel Crépu" in result
    assert "| Electrochoc |" not in result
    assert "Electrochocss" not in result


@pytest.mark.parametrize("with_publisher", [False, True])
def test_should_keep_other_books_untouched(with_publisher):
    result = replace_book_in_summary(
        summary=SUMMARY_PHASE1,
        original_author="Martine de Rabaudy",
        original_title="Electrochoc",
        corrected_author="Martine de Rabaudy",
        corrected_title="Electrochocs",
        original_publisher="Flammarion" if with_publisher else None,
        corrected_publisher="Éditions Flammarion" if with_publisher else None,
    )

    assert "| Georges Perec | Le Condottier | (non précisé) | Patricia Martin" in result


def test_should_rewrite_publisher_on_every_row_of_a_book_cited_by_several_critics():
    result = replace_book_in_summary(
        summary=SUMMARY_PHASE1,
        original_author="Martine de Rabaudy",
        original_title="Electrochoc",
        corrected_author="Martine de Rabaudy",
        corrected_title="Electrochocs",
        original_publisher="Flammarion",
        corrected_publisher="Éditions Flammarion",
    )

    assert result.count("| Electrochocs | Éditions Flammarion |") == 2
    assert "| Flammarion |" not in result

"""Unit tests for BooksExtractionService fallback parser (program vs coups de coeur)."""

from back_office_lmelp.services.books_extraction_service import (
    BooksExtractionService,
)


def test_parse_program_and_coups_de_coeur_tables():
    service = BooksExtractionService()

    # Simulate a summary with both sections
    summary = """
## 1. LIVRES DISCUTÉS AU PROGRAMME

| Auteur | Titre | Éditeur |
| --- | --- | --- |
| Auteur A | Livre A | Editeur A |

## 2. COUPS DE CŒUR DES CRITIQUES

| Auteur | Titre | Éditeur |
| --- | --- | --- |
| Auteur B | Livre B | Editeur B |
"""

    result = service._parse_summary_tables(summary, "oid1", "Titre", "2025-01-01")

    # We expect two books with flags set accordingly
    assert any(b for b in result if b["titre"] == "Livre A" and b["programme"] is True)
    assert any(
        b for b in result if b["titre"] == "Livre B" and b["coup_de_coeur"] is True
    )


def test_program_row_whose_review_mentions_auteur_and_titre_is_not_a_header():
    """Émission du 11/04/2021 : les avis sur « Ma vie extraordinaire » disent
    « Auteur le moins romantique » et « Titre ironique ». La ligne a été prise
    pour l'en-tête du tableau et le livre n'apparaissait plus dans Livres et
    Auteurs."""
    service = BooksExtractionService()
    summary = """
## 1. LIVRES DISCUTÉS AU PROGRAMME

| Auteur | Titre | Éditeur | Avis détaillés des critiques | Note moyenne |
|--------|-------|---------|------------------------------|--------------|
| Benoît Duteurtre | Ma vie extraordinaire | Gallimard | **Michel Crépu**: Auteur le moins romantique. **Frédéric Beigbeder**: Titre ironique. | 6.3 |

## 2. COUPS DE CŒUR DES CRITIQUES

| Auteur | Titre | Éditeur | Critique | Note | Commentaire |
|--------|-------|---------|----------|------|-------------|
| Pierre Nora | Jeunesse | Gallimard | Olivia de Lamberterie | 9 | Auteur de référence, Titre juste |
"""

    result = service._parse_summary_tables(summary, "oid1", "Titre", "2021-04-11")

    assert [b["titre"] for b in result] == ["Ma vie extraordinaire", "Jeunesse"]

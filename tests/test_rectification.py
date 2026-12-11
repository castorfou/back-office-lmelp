"""Rectification des Segments d'une émission : règles propres aux titres."""

from back_office_lmelp.utils.rectification import Nature, Paire, rectifier
from back_office_lmelp.utils.reperage_passages import Segment


def test_un_article_de_titre_n_est_pas_rectifie():
    """« Des rêves bleus » validé en « Les rêves bleus » : whisper a peut-être
    bien entendu « des », un article ne vaut pas une Rectification."""
    segments = [Segment(0, 1_000, "Et puis j'ai lu des rêves bleus.")]

    resultat = rectifier(
        segments, [Paire(Nature.TITRE, "Des rêves bleus", "Les rêves bleus")]
    )

    assert resultat.rectifications == []
    assert resultat.segments[0].texte == "Et puis j'ai lu des rêves bleus."


def test_un_petit_mot_de_titre_n_est_pas_rectifie_mais_le_reste_du_titre_l_est():
    """« Sur les traces » validé en « Sur tes traces » : « les » reste, mais
    « trace » devient bien « traces »."""
    segments = [Segment(0, 1_000, "On commence avec sur les trace.")]

    resultat = rectifier(
        segments, [Paire(Nature.TITRE, "Sur les trace", "Sur tes traces")]
    )

    assert resultat.segments[0].texte == "On commence avec sur les traces."
    assert [(r.whisper, r.rectifie) for r in resultat.rectifications] == [
        ("trace", "traces")
    ]

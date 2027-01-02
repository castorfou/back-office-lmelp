"""Le plugin tel que lmelp le fournit démarre dans un vrai Calibre (Issue #560)."""

from banc import ADRESSE


def test_le_bouton_lmelp_est_pret(calibre) -> None:
    vu = calibre.lancer("demarrage")

    assert vu["plugin"] == {"installe": True, "icone": True}
    assert vu["menu"] == ["Réglages…"]
    assert vu["adresse"] == ADRESSE
    assert vu["livres"] == 3  # la bibliothèque factice, pas une autre

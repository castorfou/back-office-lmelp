"""Le plugin tel que lmelp le fournit démarre dans un vrai Calibre (Issue #560)."""

from livres_inventes import LIVRES


def test_le_bouton_lmelp_est_pret(calibre, lmelp) -> None:
    vu = calibre.lancer("demarrage")

    assert vu["plugin"] == {"installe": True, "icone": True}
    assert vu["menu"][:2] == ["Mes recommandations", "Actualiser"]
    assert vu["menu"][-1] == "Réglages…"
    assert vu["adresse"] == lmelp.adresse
    assert vu["livres"] == len(LIVRES)  # la bibliothèque factice, pas une autre

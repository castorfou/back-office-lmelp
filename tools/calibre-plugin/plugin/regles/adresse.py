"""Adresse de lmelp : celle inscrite dans le ZIP, puis celle des réglages."""

import re


ADRESSE = re.compile(
    r"(?P<origine>https?://(?:[a-z0-9._-]+|\[[0-9a-f:.]+\])(?::(?P<port>[0-9]{1,5}))?)/?",
    re.IGNORECASE,
)


class AdresseInvalideError(ValueError):
    """Message prêt à afficher à l'utilisateur."""


def normaliser(texte: str) -> str:
    """Adresse sans barre finale ; lève AdresseInvalideError si ce n'en est pas une."""
    trouve = ADRESSE.fullmatch(texte.strip())
    if trouve is None or int(trouve["port"] or 1) not in range(1, 65536):
        raise AdresseInvalideError(
            "L'adresse de lmelp commence par http:// ou https:// et s'arrête au nom "
            "du serveur ou au port, par exemple https://lmelp.exemple.fr"
        )
    return trouve["origine"].lower()


def adresse_de_depart(reglage: str, inscrite: object) -> str:
    """Le réglage s'il existe, sinon l'adresse du ZIP ; vide si aucune ne convient."""
    if reglage:
        return reglage
    try:
        return normaliser(str(inscrite or ""))
    except AdresseInvalideError:
        return ""

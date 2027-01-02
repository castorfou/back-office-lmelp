"""Panne de lecture, à ne jamais confondre avec une absence de données."""


class DonneesIndisponiblesError(RuntimeError):
    """La copie servie ou MongoDB n'a pas pu être lue."""

"""Utilitaires pour le traitement de texte.

Ce module contient des fonctions utilitaires pour manipuler et transformer du texte,
notamment pour la recherche insensible aux accents.
"""

import re
import unicodedata


def create_accent_insensitive_regex(term: str) -> str:
    """Convertit un terme de recherche en regex insensible aux accents et caractères typographiques.

    Transforme chaque caractère alphabétique en un charset regex qui matche
    toutes les variantes accentuées de ce caractère. Par exemple, 'e' devient
    '[eèéêëēĕėęě]' pour matcher 'e', 'è', 'é', 'ê', etc.

    Le terme est d'abord normalisé (accents retirés, ligatures converties) avant
    la transformation, ce qui permet de traiter aussi bien "cafe" que "café",
    "oeuvre" que "œuvre", de la même manière.

    Args:
        term: Le terme de recherche à convertir (ex: "carrere", "café", "oeuvre", "l'ami")

    Returns:
        Un pattern regex qui matche les variantes accentuées et typographiques du terme.
        Exemple: "carrere" -> "[cç][aàâäáãåāăąæ]rr[eèéêëēĕėęě]r[eèéêëēĕėęě]"
        Exemple: "café" -> "[cç][aàâäáãåāăąæ]f[eèéêëēĕėęě]"
        Exemple: "oeuvre" -> "[oòóôöõøōŏőœ][eèéêëēĕėęě]"
        Exemple: "l'ami" -> "l[''][aàâäáãåāăąæ]m[iìíîïĩīĭįı]"

    Examples:
        >>> create_accent_insensitive_regex("carrere")
        '[cç][aàâäáãåāăąæ]rr[eèéêëēĕėęě]r[eèéêëēĕėęě]'

        >>> create_accent_insensitive_regex("oeuvre")  # Matche aussi "œuvre"
        '[oòóôöõøōŏőœ][eèéêëēĕėęě]'

        >>> create_accent_insensitive_regex("Marie-Claire")  # Matche aussi "Marie–Claire"
        'm[aàâäáãåāăąæ]r[iìíîïĩīĭįı][eèéêëēĕėęě][-–][cç]l[aàâäáãåāăąæ][iìíîïĩīĭįı]r[eèéêëēĕėęě]'

    Note:
        - Issue #92: Insensibilité aux accents
        - Issue #173: Ligatures (œ ↔ oe, æ ↔ ae), tirets (– ↔ -), apostrophes (' ↔ ')
        - Les caractères non alphabétiques (espaces, apostrophes, etc.) sont préservés
        - La recherche est case-insensitive quand utilisée avec re.IGNORECASE
        - Conçu pour fonctionner avec les requêtes MongoDB $regex
    """
    # Mapping des caractères vers leurs variantes accentuées + typographie
    # Inclut les caractères Unicode courants en français et autres langues européennes
    accent_map = {
        "a": "[aàâäáãåāăą]",
        "e": "[eèéêëēĕėęě]",
        "i": "[iìíîïĩīĭįı]",
        "o": "[oòóôöõøōŏő]",
        "u": "[uùúûüũūŭůűų]",
        "c": "[cç]",
        "n": "[nñń]",
        "y": "[yÿý]",
        "-": "[-–]",  # Tiret simple + tiret cadratin
        "'": "['']",  # Apostrophe simple + apostrophe typographique
    }

    # Étape 1: Normaliser le terme (retirer les accents via NFD)
    # NFD = Normalization Form Decomposed (sépare les caractères de leurs accents)
    nfd = unicodedata.normalize("NFD", term)
    # Retirer tous les caractères de type "Mark, Nonspacing" (les accents)
    normalized_term = "".join(
        char for char in nfd if unicodedata.category(char) != "Mn"
    )

    # Étape 2: Normaliser les ligatures latines (Issue #173)
    # IMPORTANT: Remplacer les ligatures PAR LEURS SÉQUENCES avant conversion regex
    normalized_term = normalized_term.replace("œ", "oe").replace("Œ", "oe")
    normalized_term = normalized_term.replace("æ", "ae").replace("Æ", "ae")

    # Étape 3: Normaliser tirets et apostrophes typographiques (Issue #173)
    normalized_term = normalized_term.replace("–", "-")  # Tiret cadratin → simple
    normalized_term = normalized_term.replace(
        "'", "'"
    )  # Apostrophe typographique → simple

    # Étape 4: Convertir chaque caractère en charset avec variantes
    result = []
    i = 0
    while i < len(normalized_term.lower()):
        char = normalized_term.lower()[i]
        next_char = (
            normalized_term.lower()[i + 1]
            if i + 1 < len(normalized_term.lower())
            else None
        )

        # Détecter les séquences "oe" et "ae" pour gérer les ligatures (Issue #173)
        if char == "o" and next_char == "e":
            # Séquence "oe" → peut matcher "oe" ou "œ"
            result.append("(?:[oòóôöõøōŏő][eèéêëēĕėęě]|œ)")
            i += 2  # Sauter les 2 caractères
        elif char == "a" and next_char == "e":
            # Séquence "ae" → peut matcher "ae" ou "æ"
            result.append("(?:[aàâäáãåāăą][eèéêëēĕėęě]|æ)")
            i += 2  # Sauter les 2 caractères
        # Détecter un espace qui suit une lettre (Issue #173 - apostrophe et ponctuation optionnelles)
        # Ex: "d Ormesson" doit matcher "d' Ormesson" ET "l ami" doit matcher "l'ami"
        # Ex: "os I" doit matcher "Paracuellos, Intégrale"
        elif char == " " and i > 0 and normalized_term.lower()[i - 1].isalpha():
            # Espace après lettre → peut avoir apostrophe et/ou ponctuation optionnelles avant l'espace
            # Pattern: [,.]?['']? ?  (ponctuation optionnelle + apostrophe optionnelle + espace optionnel)
            # Ceci matche:
            #   - "d Ormesson" → "d' Ormesson" (apostrophe)
            #   - "l ami" → "l'ami" (apostrophe sans espace)
            #   - "os I" → "Paracuellos, Intégrale" (virgule + espace)
            #   - "os I" → "Paracuellos. Intégrale" (point + espace)
            result.append("[,.]?['']? ?")
            i += 1
        else:
            # Caractère normal : utiliser le mapping ou le caractère tel quel
            result.append(accent_map.get(char, char))
            i += 1

    return "".join(result)


def normalize_for_cover_title_matching(text: str) -> str:
    """Normalise un titre pour la comparaison lors du scraping de couvertures Babelio.

    Étend normalize_for_matching() avec des normalisations supplémentaires spécifiques
    à la validation des couvertures, où les titres Babelio et base de données peuvent
    différer en ponctuation, espacement autour des deux-points, et tirets.

    Normalisations supplémentaires par rapport à normalize_for_matching() :
    - Supprime la ponctuation : , . : ( ) « »
    - Normalise les tirets en espaces
    - Re-collapse les espaces

    Args:
        text: Le titre à normaliser

    Returns:
        Titre normalisé pour comparaison de couvertures.
    """

    result = normalize_for_matching(text)

    # Supprimer la ponctuation spécifique aux titres (guillemets, ponctuation, parenthèses)
    result = re.sub(r"[,:.()\u00ab\u00bb]", " ", result)

    # Normaliser les tirets en espaces (les titres peuvent différer en tirets vs espaces)
    result = result.replace("-", " ")

    # Re-collapse whitespace après substitutions
    result = re.sub(r"\s+", " ", result).strip()

    return result


# « ? » entre un mot élidé et une voyelle (ou h). « c?ur », « s?ur » et « n?ud »
# sont exclus : le caractère perdu y est un œ, pas une apostrophe.
_LOST_APOSTROPHE = re.compile(
    r"\b(?!(?:c|s)\?ur|n\?ud)"
    r"(aujourd|jusqu|lorsqu|puisqu|quoiqu|presqu|quelqu|qu|[cdjlmnst])"
    r"\?(?=[aàâeéèêëiîïoôuùûyhœ])",
    re.IGNORECASE,
)


def restore_lost_apostrophes(text: str) -> str:
    """Remet l'apostrophe que Babelio a remplacée par « ? ».

    Certaines fiches Babelio ont perdu l'apostrophe typographique :
    « Du temps qu?on existait » → « Du temps qu’on existait ».
    """
    return _LOST_APOSTROPHE.sub("\\1’", text)


# Octets Windows-1252 relus en Latin-1 : des caractères de contrôle invisibles.
# Les cinq octets sans caractère Windows-1252 sont laissés tels quels.
_MISREAD_CP1252 = {
    code: bytes([code]).decode("cp1252")
    for code in range(0x80, 0xA0)
    if code not in (0x81, 0x8D, 0x8F, 0x90, 0x9D)
}


# « ? » à la place d'un œ, dans les seuls mots où aucune autre lecture n'est possible.
_LOST_OE = re.compile(
    r"(?<=\b[cs])\?(?=urs?\b)|(?<=\bn)\?(?=uds?\b)|(?<=\bv)\?(?=ux?\b)"
    r"|(?<=\bb)\?(?=ufs?\b)|\?(?=uvres?\b)",
    re.IGNORECASE,
)


def repair_babelio_text(text: str) -> str:
    """Répare un texte lu sur Babelio.

    Remet les caractères Windows-1252 arrivés comme caractères de contrôle
    (« c\\x9cur » → « cœur »), les œ perdus (« c?ur ») et les apostrophes perdues.
    """
    text = _LOST_OE.sub("œ", text.translate(_MISREAD_CP1252))
    return restore_lost_apostrophes(text)


def normalize_for_matching(text: str) -> str:
    """Normalise un texte pour le matching : minuscules, sans accents ni ligatures.

    Produit une chaîne normalisée (pas un regex) pour comparaison directe.
    Applique les mêmes normalisations que create_accent_insensitive_regex
    mais retourne du texte brut.

    Args:
        text: Le texte à normaliser (ex: "L'Œuvre au noir", "Carrère")

    Returns:
        Texte normalisé en minuscules, sans accents, ligatures converties,
        sans espace après une apostrophe.
        Exemple: "L'Œuvre au noir" -> "l'oeuvre au noir",
        "Jean d' Ormesson" -> "jean d'ormesson"
    """

    if not text:
        return ""

    # Étape 1: Normaliser les ligatures AVANT la décomposition NFD
    result = text.replace("œ", "oe").replace("Œ", "Oe")
    result = result.replace("æ", "ae").replace("Æ", "Ae")

    # Étape 2: Décomposition NFD + retrait des accents
    nfd = unicodedata.normalize("NFD", result)
    result = "".join(c for c in nfd if unicodedata.category(c) != "Mn")

    # Étape 3: Normaliser tirets et apostrophes typographiques
    result = result.replace("\u2013", "-")  # Tiret cadratin → simple
    result = result.replace("\u2014", "-")  # Tiret em-dash → simple
    result = result.replace("\u2019", "'")  # Apostrophe typographique → simple
    result = result.replace("\u2018", "'")  # Apostrophe ouvrante → simple

    # Étape 4: Minuscules + collapse whitespace + strip
    result = result.lower().strip()
    result = re.sub(r"\s+", " ", result)

    # Étape 5: Une espace après une apostrophe est une coquille (« d' Ormesson »)
    result = result.replace("' ", "'")

    return result

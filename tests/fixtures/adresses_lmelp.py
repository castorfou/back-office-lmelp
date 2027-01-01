"""Adresses de lmelp acceptées ou refusées, par le backend et par le plugin Calibre.

Les deux valident l'adresse sans partager de code : une même table les garde d'accord.
"""

ACCEPTEES = [
    ("https://lmelp.exemple.fr", "https://lmelp.exemple.fr"),
    ("http://192.168.1.10:8080", "http://192.168.1.10:8080"),
    ("http://localhost:5173/", "http://localhost:5173"),
    ("  https://lmelp.exemple.fr  ", "https://lmelp.exemple.fr"),
    ("HTTPS://LMELP.Exemple.fr", "https://lmelp.exemple.fr"),
    ("http://[::1]:5173", "http://[::1]:5173"),
]

REFUSEES = [
    "",
    "lmelp.exemple.fr",
    "ftp://lmelp.exemple.fr",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "https://",
    "https://:8080",
    "https://lmelp.exemple.fr:port",
    "https://lmelp.exemple.fr:99999",
    "https://qui:secret@lmelp.exemple.fr",  # pragma: allowlist secret
    "https://lmelp.exemple.fr/calibre",
    "https://lmelp.exemple.fr?a=1",
    "https://lmelp.exemple.fr#a",
    "https://lmelp exemple.fr",
    "https://lmelp.exemple.fr\nautre",
    "https://[::1",
]

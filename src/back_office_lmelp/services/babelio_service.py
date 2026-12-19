"""Service de vérification orthographique via Babelio.com

Ce service utilise l'API AJAX de Babelio pour vérifier et corriger l'orthographe
des auteurs, livres et éditeurs extraits des avis critiques.

Architecture :
- Endpoint : POST https://www.babelio.com/aj_recherche.php
- Format : JSON {"term": "search_term", "isMobile": false}
- Headers : Content-Type: application/json, X-Requested-With: XMLHttpRequest
- Cookies : disclaimer=1, p=FR (nécessaires pour éviter les blocages)
- Rate limiting : 5.0 sec entre requêtes (éviter le rate limiting Babelio - Issue #124)

Découverte technique basée sur l'analyse DevTools :
- Babelio tolère les fautes d'orthographe (Houllebeck -> Houellebecq)
- Retourne des résultats mixtes : auteurs, livres, séries
- Format de réponse : Array JSON avec type "auteurs"/"livres"/"series"
- IDs uniques Babelio pour construire les URLs canoniques

Usage :
    service = BabelioService()
    result = await service.verify_author("Michel Houellebecq")
    # result['status'] = 'verified'|'corrected'|'not_found'|'error'
    await service.close()  # Fermer la session HTTP
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import time
from collections import deque
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlparse

import aiohttp
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession
from curl_cffi.requests import exceptions as curl_exceptions

from ..utils.text_utils import restore_lost_apostrophes


logger = logging.getLogger(__name__)


# Empreinte TLS / HTTP/2 imitée par curl_cffi, et identité par défaut quand
# aucun navigateur n'a fourni de cookie (cohérente avec cette empreinte).
IMPERSONATE_BROWSER = "firefox155"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:155.0) Gecko/20100101 Firefox/155.0"
)
DEFAULT_ACCEPT_LANGUAGE = "fr,en-US;q=0.9,en;q=0.8"


# Motifs d'ouverture du circuit breaker
CIRCUIT_REASON_HTTP_403 = "http_403"
CIRCUIT_REASON_CONNECT_TIMEOUT = "connect_timeout"
CIRCUIT_REASON_CAPTCHA = "captcha"

# Durée de l'essai TCP : à la demande (Contrôle Babelio) et avant un traitement
PROBE_TIMEOUT_SEC = 5.0
PRECHECK_PROBE_TIMEOUT_SEC = 1.0
BABELIO_IP_BANNED_MESSAGE = (
    "Babelio injoignable : IP bannie, inutile de changer le cookie"
)
BABELIO_CAPTCHA_MESSAGE = (
    "Babelio demande une vérification humaine : connectez-vous à Babelio, "
    "puis collez un nouveau cookie"
)
BABELIO_ANONYMOUS_COOKIE_WARNING = (
    "Cookie anonyme : Babelio risque de demander une vérification humaine. "
    "Connectez-vous à Babelio puis copiez un nouveau cookie."
)
BABELIO_NON_FIREFOX_WARNING = (
    "Cookie collé dans lmelp dans un navigateur qui n'est pas Firefox. "
    "lmelp reprend l'identité de ce navigateur, mais imite l'empreinte réseau "
    "de Firefox : Babelio risque de refuser les requêtes (403, puis ban IP). "
    "Copier le cookie dans Firefox ne suffit pas : ouvrez aussi lmelp dans "
    "Firefox pour l'y coller."
)
# Titre de la page renvoyée en 403 à un cookie anonyme (curseur à glisser)
CAPTCHA_403_TITLE = "vérification de sécurité"


# Réponses 403 conservées pour diagnostic (GET /api/babelio/blocked-responses)
BLOCKED_RESPONSES_KEPT = 10
BLOCKED_BODY_MAX_CHARS = 4000


def _redact_cookie(cookie: str) -> str:
    """Garde les noms des cookies, jamais leurs valeurs."""
    names = [part.split("=", 1)[0].strip() for part in cookie.split(";")]
    return "; ".join(f"{name}=<REDACTED>" for name in names if name)


def _decode_blocked_body(response: "BabelioResponse") -> str:
    """Décode une page de refus : charset annoncé, sinon UTF-8, sinon cp1252.

    Une page de refus vient souvent d'un pare-feu applicatif en UTF-8, pas
    du site lui-même (Windows-1252).
    """
    content_type = response.headers.get("content-type", "")
    match = re.search(r"charset=([\w-]+)", content_type, re.IGNORECASE)
    if match:
        try:
            return response.body.decode(match.group(1), errors="replace")
        except LookupError:
            pass
    try:
        return response.body.decode("utf-8")
    except UnicodeDecodeError:
        return response.body.decode("cp1252", errors="replace")


class BabelioConnectTimeoutError(TimeoutError):
    """La connexion TCP vers Babelio n'aboutit pas : signature d'un ban IP."""


@dataclass
class BabelioResponse:
    """Réponse HTTP de Babelio renvoyée par BabelioService._send()."""

    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)

    def text(self, encoding: str = "cp1252") -> str:
        # Babelio déclare ISO-8859-1 mais utilise des caractères Windows-1252
        # comme le tiret cadratin (0x96)
        return self.body.decode(encoding, errors="replace")


class BabelioBlockedError(Exception):
    """Levée quand Babelio renvoie HTTP 403 (blocage anti-bot).

    Distingue un blocage anti-bot d'un "vraiment pas trouvé sur Babelio" (Issue #251).
    Le cookie Babelio est probablement expiré, ou sa session fermée.
    """


class BabelioCookieExpiredError(BabelioBlockedError):
    """Refus local, avant tout envoi : le cookie Babelio stocké a expiré.

    Aucune requête n'est partie vers Babelio ; un cookie frais suffit pour
    reprendre (pause de validation, Issue #352).
    """


REASON_COOKIE_EXPIRED = "cookie_expired"


def _blocked_reason(error: Exception) -> str | None:
    """Raison d'un blocage, exposée dans les résultats de vérification.

    Comparaison par nom de classe : les tests rechargent ce module
    (importlib.reload), ce qui crée une seconde copie des exceptions.
    """
    if type(error).__name__ == "BabelioCookieExpiredError":
        return REASON_COOKIE_EXPIRED
    return None


class BabelioCaptchaError(Exception):
    """Levée quand Babelio affiche une page captcha (anti-bot challenge).

    Distinct de BabelioBlockedError (HTTP 403): ici le serveur retourne HTTP 200
    mais le contenu HTML contient un captcha. L'utilisateur doit résoudre le captcha
    manuellement dans son navigateur pour obtenir un cookie frais.
    """


# Nom de cookie : un « token » HTTP (RFC 6265 / RFC 7230).
_COOKIE_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
# Attributs propres à un en-tête Set-Cookie (réponse), jamais à un en-tête Cookie.
_SET_COOKIE_ATTRIBUTES = {
    "path",
    "domain",
    "expires",
    "max-age",
    "httponly",
    "secure",
    "samesite",
}


def _cookie_pairs(cookie: str) -> dict[str, str]:
    """Découpe un en-tête Cookie en {nom: valeur}."""
    pairs: dict[str, str] = {}
    for part in cookie.split(";"):
        name, _, value = part.partition("=")
        pairs[name.strip()] = value.strip()
    return pairs


def is_anonymous_cookie(cookie: str) -> bool:
    """True si le cookie est à coup sûr anonyme (pas d'`id_user`).

    À un cookie anonyme, Babelio répond par une page de vérification humaine
    (403). Un visiteur anonyme n'a ni `id_user` ni `bbac`, qu'une déconnexion par
    le menu Babelio efface. Leur présence ne prouve pas que la session est encore
    vivante côté Babelio : False ne garantit pas qu'une session est ouverte.
    """
    return not _cookie_pairs(cookie).get("id_user")


def cookie_session_identity(cookie: str) -> tuple[str | None, ...]:
    """Valeurs de `PHPSESSID`, `id_user` et `bbac` : la session d'un cookie.

    Les autres cookies (mesure d'audience, `g_state`) changent à chaque page
    vue : deux cookies de même identité sont le même cookie de session.
    """
    pairs = _cookie_pairs(cookie)
    return tuple(pairs.get(name) for name in ("PHPSESSID", "id_user", "bbac"))


def is_firefox_user_agent(user_agent: str | None) -> bool:
    """True si les requêtes partiront avec un User-Agent de Firefox.

    Sans User-Agent, le serveur envoie DEFAULT_USER_AGENT (un Firefox). Le
    User-Agent de Chrome contient « like Gecko » mais pas « Gecko/ ». La version
    n'est pas comparée à IMPERSONATE_BROWSER : Firefox se met à jour plus vite
    que curl_cffi, l'écart de version est celui de tout utilisateur réel.
    """
    if not user_agent:
        return True
    return (
        "Firefox/" in user_agent
        and "Gecko/" in user_agent
        and "Chrome/" not in user_agent
    )


BLOCKED_403_MESSAGE = (
    "Babelio a bloqué la requête (403). Le cookie Babelio est probablement "
    "expiré ou la session fermée — connectez-vous à babelio.com et collez un "
    "cookie frais."
)

PHPSESSID_MISSING_MESSAGE = (
    "PHPSESSID absent : connectez-vous à babelio.com, rechargez la page et "
    "copiez l'en-tête Cookie de la requête « / »."
)


def normalize_cookie_header(raw: str) -> str:
    """Valide la valeur d'un en-tête Cookie Babelio collé à la main.

    Le cookie se copie dans les outils de développement du navigateur
    (requête « / » de babelio.com → En-têtes de requête → Cookie). Copier
    une autre entrée enverrait à Babelio un cookie inutilisable, d'où un 403,
    que Babelio transforme en ban IP.

    Returns:
        La valeur nettoyée (espaces et préfixe « Cookie: » retirés).

    Raises:
        ValueError: avec un message destiné à l'utilisateur.
    """
    value = raw.strip()
    if "\n" in value or "\r" in value:
        raise ValueError(
            "Plusieurs lignes collées : copiez uniquement la valeur de l'en-tête "
            "Cookie de la requête."
        )
    if value.lower().startswith("cookie:"):
        value = value[len("cookie:") :].strip()

    pairs: dict[str, str] = {}
    for part in value.split(";"):
        part = part.strip()
        if not part:
            continue
        name, sep, cookie_value = part.partition("=")
        name = name.strip()
        if name.lower() in _SET_COOKIE_ATTRIBUTES:
            raise ValueError(
                "Ceci ressemble à un en-tête Set-Cookie (réponse) : copiez "
                "l'en-tête Cookie des en-têtes de requête."
            )
        if not sep or not _COOKIE_NAME_RE.match(name):
            raise ValueError(
                "Ce n'est pas un en-tête Cookie : attendu une suite "
                "« nom=valeur; nom=valeur » (En-têtes de requête → Cookie)."
            )
        pairs[name] = cookie_value.strip()

    # Babelio ne pose plus de jstsToken (Issue #367) : s'il est là, il part avec
    # le reste ; le cookie de session, lui, est toujours requis.
    if not pairs.get("PHPSESSID"):
        raise ValueError(PHPSESSID_MISSING_MESSAGE)
    return value


class BabelioService:
    """Service de vérification orthographique via l'API AJAX de Babelio.

    Ce service respecte les bonnes pratiques :
    - Rate limiting à 5.0 sec entre requêtes (éviter blocage - Issue #124)
    - Headers et cookies appropriés pour éviter les blocages
    - Gestion d'erreur robuste (timeout, réseau, parsing JSON)
    - Session HTTP réutilisable et fermeture propre
    - Calcul de scores de confiance pour les suggestions

    Attributes:
        base_url: URL de base de Babelio
        search_endpoint: Endpoint AJAX pour la recherche
        session: Session aiohttp réutilisable
        rate_limiter: Semaphore pour limiter à 1 req simultanée
        min_interval: Délai minimum entre requêtes (5.0 sec par défaut)
    """

    def __init__(self):
        """Initialise le service Babelio avec configuration appropriée."""
        self.base_url = "https://www.babelio.com"
        self.search_endpoint = "/aj_recherche.php"
        self.rate_limiter = asyncio.Semaphore(1)  # 1 requête simultanée max
        self.last_request_time = 0.0  # Timestamp de la dernière requête
        # Délai minimum entre requêtes (Issue #124 + #245).
        # BABELIO_FAIR_SEC prend la priorité sur BABELIO_MIN_INTERVAL (legacy).
        # S'applique à TOUTES les requêtes HTTP vers Babelio (gateway unifié).
        fair_sec = os.getenv("BABELIO_FAIR_SEC")
        if fair_sec is not None:
            self.min_interval = float(fair_sec)
        else:
            self.min_interval = float(os.getenv("BABELIO_MIN_INTERVAL", "2.0"))
        # Optional disk-backed cache service injected at app startup
        self.cache_service: Any | None = None
        # Circular buffer of recent requests (max 50), newest-first on read
        self._recent_requests: deque[dict[str, Any]] = deque(maxlen=50)
        # Dernières réponses 403 (en-têtes + début du corps) : seul leur contenu
        # dit pourquoi Babelio refuse (refus sec, défi anti-robots, message…)
        self._blocked_responses: deque[dict[str, Any]] = deque(
            maxlen=BLOCKED_RESPONSES_KEPT
        )
        # Cookie stocké côté serveur — posé via set_cookie(), utilisé partout
        self._stored_cookie: str | None = None
        # Date d'enregistrement du cookie : au-delà de cookie_max_age_sec, il est
        # considéré périmé et n'est jamais envoyé (Babelio répond 403 à un
        # cookie expiré, et ses 403 se transforment en ban IP d'environ 24 h).
        # Mesure grandeur nature (Issue #370) : un cookie connecté (PHPSESSID,
        # avec ou sans jstsToken) a servi jusqu'à 1 h 51 d'âge et 30 min
        # d'inactivité sans 403. Les 1800 s par défaut gardent âge et
        # inactivité dans ce qui a été mesuré.
        self._cookie_set_at: float | None = None
        # Identité du navigateur qui a fourni le cookie : la session Babelio est
        # ouverte pour ce navigateur, les requêtes doivent porter le même User-Agent.
        self._browser_user_agent: str | None = None
        self._browser_accept_language: str | None = None
        self.connect_timeout_sec = 10.0
        self.request_timeout_sec = 30.0
        self.cookie_max_age_sec = float(os.getenv("BABELIO_COOKIE_MAX_AGE_SEC", "1800"))
        # Circuit breaker: ouvert (True) dès qu'un 403 est reçu, fermé par set_cookie()
        self._circuit_open: bool = False
        # (session du cookie, motif) du dernier refus, et provenance du cookie stocké
        self._refused: tuple[tuple[str | None, ...], str] | None = None
        self._cookie_source: str | None = None
        # Motif d'ouverture : CIRCUIT_REASON_HTTP_403 (cookie) ou
        # CIRCUIT_REASON_CONNECT_TIMEOUT (ban IP, la connexion n'aboutit pas)
        self._circuit_reason: str | None = None
        # Dernier essai de connexion TCP (probe_reachability)
        self._last_probe: dict[str, Any] | None = None
        # Contrôle des logs temporaires pour le cache disque (utile en dev)
        # Si la variable d'environnement BABELIO_CACHE_LOG est '1' ou 'true',
        # on exposera des logs plus verbeux (info) pour hit/miss et écriture.
        self._cache_log_enabled = os.getenv("BABELIO_CACHE_LOG", "0").lower() in (
            "1",
            "true",
            "yes",
        )
        # Logs de debug pour analyser les requêtes et résultats Babelio
        # Activé avec BABELIO_DEBUG_LOG=1 (utile pour diagnostiquer problèmes de matching)
        self._debug_log_enabled = os.getenv("BABELIO_DEBUG_LOG", "0").lower() in (
            "1",
            "true",
            "yes",
        )
        # If verbose cache logging is enabled, make sure our module logger
        # will emit INFO messages to stdout (useful when running under uvicorn)
        if self._cache_log_enabled or self._debug_log_enabled:
            try:
                logger.setLevel(logging.INFO)
                # add a stdout handler only if no handlers are configured for this logger
                if not logger.handlers:
                    handler = logging.StreamHandler()
                    handler.setLevel(logging.INFO)
                    handler.setFormatter(
                        logging.Formatter(
                            "%(asctime)s %(levelname)s %(name)s: %(message)s"
                        )
                    )
                    logger.addHandler(handler)
            except Exception:
                # Don't fail startup if logging setup has issues
                pass

    # ── recent-requests buffer ─────────────────────────────────────────────

    def _log_request(
        self,
        req_type: str,
        term_or_url: str,
        status_code: int,
        cache_hit: bool,
        duration_ms: float,
    ) -> None:
        """Append an entry to the recent-requests circular buffer (maxlen=50)."""
        self._recent_requests.append(
            {
                "type": req_type,
                "term_or_url": term_or_url,
                "status_code": status_code,
                "cache_hit": cache_hit,
                "duration_ms": round(duration_ms, 1),
                "timestamp": time.time(),
            }
        )

    def get_blocked_responses(self) -> list[dict[str, Any]]:
        """Dernières réponses 403 de Babelio, la plus récente en premier."""
        return list(reversed(self._blocked_responses))

    def _record_blocked_response(
        self,
        method: str,
        url: str,
        request_headers: dict[str, str],
        response: "BabelioResponse",
    ) -> None:
        """Conserve une réponse 403 pour diagnostic, cookie masqué.

        L'âge du cookie au refus, avec la limite appliquée, permet de revoir
        BABELIO_COOKIE_MAX_AGE_SEC sur les usages réels (Issue #370) : la
        mesurer par des requêtes répétées vaudrait un ban IP.
        """
        sent = dict(request_headers)
        if "Cookie" in sent:
            sent["Cookie"] = _redact_cookie(sent["Cookie"])
        cookie_age_sec = self.get_cookie_age_sec()
        if cookie_age_sec is not None:
            logger.warning(
                f"Babelio 403 — âge du cookie : {cookie_age_sec:.0f}s "
                f"(max {self.cookie_max_age_sec:.0f}s)"
            )
        self._blocked_responses.append(
            {
                "timestamp": time.time(),
                "cookie_age_sec": (
                    round(cookie_age_sec, 1) if cookie_age_sec is not None else None
                ),
                "cookie_max_age_sec": self.cookie_max_age_sec,
                "method": method,
                "url": url,
                "status": response.status,
                "response_headers": dict(response.headers),
                "body": _decode_blocked_body(response)[:BLOCKED_BODY_MAX_CHARS],
                "request_headers": sent,
            }
        )

    def get_recent_requests(self) -> list[dict[str, Any]]:
        """Return up to 50 recent Babelio requests, newest first."""
        return list(reversed(self._recent_requests))

    # ── Cookie management ─────────────────────────────────────────────────

    def set_cookie(
        self,
        cookie: str | None,
        user_agent: str | None = None,
        accept_language: str | None = None,
        source: str | None = None,
    ) -> None:
        """Stocke le cookie Babelio côté serveur pour toutes les requêtes Babelio.

        Un cookie frais ferme le circuit breaker, sauf s'il porte la session que
        Babelio vient de refuser (403 ou captcha) : le relai la renvoie toutes les
        10 minutes, et un second 403 ferait bannir l'adresse IP (ADR 0004).

        Args:
            source: "relay" quand le relai du cookie Babelio l'envoie, None quand
                il est collé à la main.
        """
        self._cookie_source = source if cookie else None
        self._stored_cookie = cookie.strip() if cookie else None
        self._cookie_set_at = time.time() if self._stored_cookie else None
        self._browser_user_agent = user_agent if self._stored_cookie else None
        self._browser_accept_language = accept_language if self._stored_cookie else None
        if self._stored_cookie:
            self._close_circuit()
            if self._circuit_open:
                logger.info("🔑 Cookie Babelio renvoyé à l'identique — circuit ouvert")
            else:
                logger.info(
                    "🔑 Cookie Babelio mis à jour — circuit breaker réinitialisé"
                )
        else:
            logger.info("🔑 Cookie Babelio effacé")

    def _close_circuit(self) -> None:
        """Ferme le circuit, sauf si le cookie stocké porte la session refusée.

        Dans ce cas le motif du refus (403 ou captcha) revient, même si un ban IP
        l'avait remplacé entre-temps.
        """
        if (
            self._stored_cookie
            and self._refused is not None
            and self._refused[0] == cookie_session_identity(self._stored_cookie)
        ):
            self._open_circuit(self._refused[1])
            return
        self._circuit_open = False
        self._circuit_reason = None

    def get_cookie_source(self) -> str | None:
        """ "relay" si le cookie stocké vient du relai, None sinon."""
        return self._cookie_source

    def get_cookie_anonymous(self) -> bool | None:
        """True si le cookie stocké est anonyme, None sans cookie."""
        if not self._stored_cookie:
            return None
        return is_anonymous_cookie(self._stored_cookie)

    def get_cookie_browser_not_firefox(self) -> bool | None:
        """True si le cookie vient d'un navigateur autre que Firefox, None sans cookie."""
        if not self._stored_cookie:
            return None
        return not is_firefox_user_agent(self._browser_user_agent)

    def _ensure_cookie_fresh(self) -> None:
        """Lève BabelioBlockedError si le cookie stocké est périmé.

        Appelée juste avant chaque requête HTTP (après l'attente du rate
        limiter, pendant laquelle le cookie a pu vieillir) : un cookie périmé
        provoque un 403, que Babelio transforme en ban IP.
        """
        if self._stored_cookie is None or self._cookie_set_at is None:
            return
        age = time.time() - self._cookie_set_at
        if age >= self.cookie_max_age_sec:
            raise BabelioCookieExpiredError(
                f"Cookie Babelio périmé ({age:.0f}s, max "
                f"{self.cookie_max_age_sec:.0f}s) — collez un cookie frais"
            )

    def _open_circuit_on_connection_timeout(self) -> None:
        """Ouvre le circuit breaker après un timeout de connexion.

        Un ban IP de Babelio est un blocage pare-feu : la connexion TCP
        n'aboutit jamais, sans 403 ni captcha. Insister ne fait qu'attendre
        10 s par requête pour rien.
        """
        self._open_circuit(CIRCUIT_REASON_CONNECT_TIMEOUT)
        logger.warning(
            "Babelio injoignable (timeout de connexion, ban IP probable) — "
            "circuit breaker ouvert"
        )

    def _open_circuit(self, reason: str) -> None:
        """Ouvre le circuit breaker en notant son motif (CIRCUIT_REASON_*)."""
        self._circuit_open = True
        self._circuit_reason = reason
        if reason != CIRCUIT_REASON_CONNECT_TIMEOUT and self._stored_cookie:
            self._refused = (cookie_session_identity(self._stored_cookie), reason)

    def _circuit_open_error(self) -> BabelioBlockedError:
        """Erreur levée quand une requête est refusée par le circuit ouvert."""
        if self._circuit_reason == CIRCUIT_REASON_CONNECT_TIMEOUT:
            return BabelioBlockedError(BABELIO_IP_BANNED_MESSAGE)
        if self._circuit_reason == CIRCUIT_REASON_CAPTCHA:
            return BabelioBlockedError(BABELIO_CAPTCHA_MESSAGE)
        return BabelioBlockedError(
            "Circuit breaker ouvert (403 précédent) — configurez un cookie frais"
        )

    def get_circuit_reason(self) -> str | None:
        """Motif d'ouverture du circuit breaker (None s'il est fermé)."""
        return self._circuit_reason if self._circuit_open else None

    def get_last_probe(self) -> dict[str, Any] | None:
        """Résultat du dernier essai de connexion TCP (None si aucun essai)."""
        return dict(self._last_probe) if self._last_probe is not None else None

    async def probe_reachability(
        self,
        timeout_sec: float | None = None,
        host: str | None = None,
        port: int | None = None,
    ) -> str:
        """Essaie d'ouvrir une connexion TCP vers Babelio, puis la ferme aussitôt.

        Aucun octet n'est envoyé : ni TLS ni HTTP. Un ban IP Babelio est un
        blocage pare-feu (paquets ignorés) : si l'IP est bannie, Babelio ne voit
        rien ; sinon il voit une connexion sans requête, absente des journaux
        HTTP dont se nourrit son anti-bot. L'essai ne passe donc ni par
        _send() ni par le rate limiter.

        Effets sur le circuit breaker : un échec l'ouvre (motif ban IP), un
        succès referme un circuit ouvert par un timeout de connexion. Un
        circuit ouvert par un 403 reste ouvert : seul un cookie frais le ferme.

        Returns:
            "reachable" si la connexion aboutit, "unreachable" sinon (timeout,
            refus, erreur réseau ou DNS).
        """
        parsed = urlparse(self.base_url)
        target_host = host or parsed.hostname or "www.babelio.com"
        target_port = port or parsed.port or 443
        timeout = timeout_sec if timeout_sec is not None else PROBE_TIMEOUT_SEC
        t0 = time.time()
        reachable = False
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(target_host, target_port), timeout
            )
            reachable = True
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()
        except (TimeoutError, OSError) as e:
            logger.warning(
                f"Essai TCP Babelio {target_host}:{target_port} échoué "
                f"({type(e).__name__}: {e})"
            )

        self._last_probe = {
            "reachable": reachable,
            "checked_at": time.time(),
            "duration_ms": round((time.time() - t0) * 1000, 1),
        }
        if not reachable:
            self._open_circuit_on_connection_timeout()
            return "unreachable"
        if (
            self._circuit_open
            and self._circuit_reason == CIRCUIT_REASON_CONNECT_TIMEOUT
        ):
            self._close_circuit()
            logger.info("Babelio de nouveau joignable — ban IP levé")
        return "reachable"

    def get_browser_identity(self) -> dict[str, str | None]:
        """User-Agent et Accept-Language du navigateur qui a fourni le cookie."""
        return {
            "user_agent": self._browser_user_agent,
            "accept_language": self._browser_accept_language,
        }

    def get_cookie(self) -> str | None:
        """Retourne le cookie stocké côté serveur."""
        return self._stored_cookie

    def get_cookie_age_sec(self) -> float | None:
        """Âge du cookie stocké, en secondes depuis son enregistrement (None sans cookie)."""
        if self._stored_cookie is None or self._cookie_set_at is None:
            return None
        return time.time() - self._cookie_set_at

    # ── HTTP session helpers ───────────────────────────────────────────────

    def _get_default_headers(self) -> dict[str, str]:
        """Retourne les headers nécessaires pour Babelio.

        Basé sur l'analyse des vraies requêtes DevTools.
        """
        return {
            "Content-Type": "application/json",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "User-Agent": self._browser_user_agent or DEFAULT_USER_AGENT,
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://www.babelio.com/recherche.php",
            "Origin": "https://www.babelio.com",
            "Accept-Language": self._browser_accept_language or DEFAULT_ACCEPT_LANGUAGE,
            "DNT": "1",
            "Sec-GPC": "1",
            # Requête AJAX same-origin d'un navigateur (moteur de recherche Babelio)
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        }

    def _get_default_cookies(self) -> dict[str, str]:
        """Retourne les cookies nécessaires pour Babelio.

        Ces cookies évitent les blocages et disclaimers.
        """
        return {
            "p": "FR",  # Pays = France
            "disclaimer": "1",  # Disclaimer accepté
            "g_state": '{"i_l":0}',  # État Google (JSON string)
            "bbacml": "0",  # Cookie marketing
        }

    def _default_cookie_header(self) -> str:
        """Cookies génériques (pays, disclaimer) en en-tête, faute de cookie stocké."""
        return "; ".join(f"{k}={v}" for k, v in self._get_default_cookies().items())

    def _get_page_headers(self) -> dict[str, str]:
        """Retourne les headers navigateur pour le scraping de pages Babelio (Issue #245).

        Ces headers imitent un vrai navigateur Firefox pour éviter les blocages
        par le système anti-bot de Babelio (captcha, 403, etc.). Le seul cookie
        ajouté est celui du serveur (``set_cookie``), jamais un cookie client.

        Returns:
            Dict de headers HTTP à passer à _send().
        """
        headers: dict[str, str] = {
            "User-Agent": self._browser_user_agent or DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": self._browser_accept_language or DEFAULT_ACCEPT_LANGUAGE,
            "Referer": "https://www.babelio.com/",
            "DNT": "1",
            "Sec-GPC": "1",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
            # Priorité HTTP/2 d'une navigation Firefox
            "Priority": "u=0, i",
        }
        if self._stored_cookie:
            headers["Cookie"] = self._stored_cookie
        return headers

    def _is_captcha_page(self, html: str) -> bool:
        """Return True if the HTML page is a captcha challenge (anti-bot detection)."""
        lower = html.lower()
        captcha_markers = (
            "captcha",
            "recaptcha",
            "i am not a robot",
            "je ne suis pas un robot",
        )
        return any(marker in lower for marker in captcha_markers)

    def _reason_for_403(self, response: "BabelioResponse") -> str:
        """Motif d'ouverture du circuit pour un 403 : captcha ou refus du cookie.

        Un cookie copié sans être connecté au compte reçoit une page
        « Vérification de sécurité » (curseur à glisser) : un cookie frais
        n'y change rien tant qu'on ne s'est pas connecté à Babelio.
        """
        body = _decode_blocked_body(response)
        if CAPTCHA_403_TITLE in body.lower() or self._is_captcha_page(body):
            return CIRCUIT_REASON_CAPTCHA
        return CIRCUIT_REASON_HTTP_403

    async def _send(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        json_body: Any | None = None,
    ) -> BabelioResponse:
        """Seul point de sortie HTTP vers Babelio.

        curl_cffi imite l'empreinte TLS et HTTP/2 de Firefox : une requête
        aiohttp (TLS de Python, HTTP/1.1) se distingue du navigateur qui a
        fourni le cookie, et Babelio bannit l'IP dès la première requête.
        Les en-têtes passés remplacent ceux de l'imitation (User-Agent et
        Accept-Language du navigateur, cookie).

        Raises:
            BabelioConnectTimeoutError: la connexion n'aboutit pas (ban IP).
            TimeoutError: la réponse n'arrive pas à temps.
        """
        try:
            async with AsyncSession(impersonate=IMPERSONATE_BROWSER) as session:
                response = await session.request(
                    method,
                    url,
                    headers=headers,
                    json=json_body,
                    timeout=(self.connect_timeout_sec, self.request_timeout_sec),
                )
        except curl_exceptions.Timeout as e:
            if isinstance(e, curl_exceptions.ConnectTimeout) or (
                "Connection timed out" in str(e)
            ):
                raise BabelioConnectTimeoutError(str(e)) from e
            raise TimeoutError(str(e)) from e
        result = BabelioResponse(
            status=response.status_code,
            body=response.content,
            headers={k.lower(): v for k, v in response.headers.items()},
        )
        if result.status == 403:
            self._record_blocked_response(method, url, headers, result)
        return result

    async def _fetch_page(self, url: str) -> str | None:
        """Gateway unifié pour tous les GETs de pages Babelio (Issue #245).

        Centralise le rate limiting pour TOUTES les requêtes de scraping de pages.
        Précédemment, seul search() était protégé — les 4 méthodes de scraping
        pouvaient envoyer un burst de requêtes simultanées, déclenchant le captcha.

        Args:
            url: URL complète de la page Babelio à scraper.

        Returns:
            HTML de la page (décodé cp1252) ou None si erreur HTTP.
        """
        t0 = time.time()

        if self._circuit_open:
            raise self._circuit_open_error()

        # Cache hit: bypass rate limiter and HTTP request entirely
        if self.cache_service is not None:
            cached = self.cache_service.get_cached(url, search_type="page")
            if cached is not None:
                html_cached: str = cached.get("data", "")
                self._log_request("page", url, 200, True, (time.time() - t0) * 1000)
                return html_cached

        async with self.rate_limiter:
            current_time = time.time()
            time_since_last = current_time - self.last_request_time
            if time_since_last < self.min_interval:
                wait_time = self.min_interval - time_since_last
                logger.debug(f"Rate limiting (page): attente de {wait_time:.1f}s")
                await asyncio.sleep(wait_time)
            self._ensure_cookie_fresh()
            self.last_request_time = time.time()

            page_headers = self._get_page_headers()
            try:
                response = await self._send("GET", url, page_headers)
            except BabelioConnectTimeoutError:
                self._open_circuit_on_connection_timeout()
                self._log_request("page", url, 0, False, (time.time() - t0) * 1000)
                raise
            if response.status == 403:
                reason = self._reason_for_403(response)
                logger.warning(f"Babelio HTTP 403 ({reason}) pour scraping page: {url}")
                self._open_circuit(reason)
                self._log_request("page", url, 403, False, (time.time() - t0) * 1000)
                raise BabelioBlockedError(f"Babelio 403 scraping: {url}")
            if response.status != 200:
                logger.warning(
                    f"Babelio HTTP {response.status} pour scraping page: {url}"
                )
                self._log_request(
                    "page",
                    url,
                    response.status,
                    False,
                    (time.time() - t0) * 1000,
                )
                return None
            # Utiliser Windows-1252 car Babelio déclare ISO-8859-1 mais utilise
            # des caractères Windows-1252 comme le tiret cadratin (0x96) (Issue #167)
            html = response.text("cp1252")
            # Detect captcha page (HTTP 200 but challenge content)
            if self._is_captcha_page(html):
                logger.warning(f"Babelio captcha détecté pour: {url}")
                self._log_request("page", url, 200, False, (time.time() - t0) * 1000)
                raise BabelioCaptchaError(f"Babelio captcha: {url}")
            if self.cache_service is not None:
                self.cache_service.set_cached(url, html, search_type="page")
            self._log_request("page", url, 200, False, (time.time() - t0) * 1000)
            return html

    async def _handle_search_response(
        self,
        response: BabelioResponse,
        term: str,
        cache_key: str,
        t0: float,
    ) -> list[dict[str, Any]]:
        """Traite la réponse HTTP d'une recherche Babelio."""
        if self._debug_log_enabled:
            logger.info(f"🔍 [DEBUG] search: Response status={response.status}")

        if response.status == 200:
            try:
                text_content = response.text("cp1252")
                results: list[dict[str, Any]] = json.loads(text_content)

                if self._debug_log_enabled:
                    logger.info(f"🔍 [DEBUG] search: Parsed {len(results)} result(s)")
                logger.debug(f"Babelio retourne {len(results)} résultats")

                cache_service = getattr(self, "cache_service", None)
                if cache_service is not None:
                    try:
                        await asyncio.to_thread(
                            cache_service.set_cached, term, results, "search"
                        )
                        await asyncio.to_thread(
                            cache_service.set_cached, cache_key, results, "search"
                        )
                        log_fn = (
                            logger.info
                            if getattr(self, "_cache_log_enabled", False)
                            else logger.debug
                        )
                        log_fn(
                            f"[BabelioCache] WROTE keys=(orig='{term}', norm='{cache_key}') items={len(results)}"
                        )
                    except Exception:
                        logger.exception(
                            "Impossible d'écrire dans le cache disque (ignored)"
                        )

                self._log_request("search", term, 200, False, (time.time() - t0) * 1000)
                return results
            except json.JSONDecodeError:
                content_type = response.headers.get("content-type", "unknown")
                logger.error(f"Babelio réponse non-JSON pour {term}")
                logger.error(f"Content-Type: {content_type}")
                self._log_request(
                    "search", term, response.status, False, (time.time() - t0) * 1000
                )
                return []
        elif response.status == 403:
            reason = self._reason_for_403(response)
            logger.warning(f"Babelio HTTP 403 ({reason}) pour: {term}")
            self._open_circuit(reason)
            self._log_request("search", term, 403, False, (time.time() - t0) * 1000)
            raise BabelioBlockedError(f"Babelio 403: {term}")
        elif response.status == 503:
            logger.warning(
                f"Babelio HTTP 503 (Service Unavailable) pour: {term} - rate limited"
            )
            self._log_request("search", term, 503, False, (time.time() - t0) * 1000)
            return []
        else:
            logger.warning(f"Babelio HTTP {response.status} pour: {term}")
            self._log_request(
                "search", term, response.status, False, (time.time() - t0) * 1000
            )
            return []

    async def search(self, term: str) -> list[dict[str, Any]]:
        """Effectue une recherche sur Babelio, apostrophes perdues rétablies.

        La correction s'applique à la lecture : elle vaut aussi pour les réponses
        déjà en cache.
        """
        results = await self._search_raw(term)
        return [
            {
                key: restore_lost_apostrophes(value)
                if key in ("titre", "nom", "prenoms", "libelle")
                and isinstance(value, str)
                else value
                for key, value in result.items()
            }
            for result in results
        ]

    async def _search_raw(self, term: str) -> list[dict[str, Any]]:
        """Effectue une recherche sur Babelio.

        Args:
            term: Terme à rechercher (auteur, livre, etc.)

        Returns:
            list[dict]: Résultats JSON de Babelio, format:
                [
                    {
                        "id": "2180",
                        "prenoms": "Michel",
                        "nom": "Houellebecq",
                        "type": "auteurs",
                        "url": "/auteur/Michel-Houellebecq/2180",
                        "ca_oeuvres": "38",
                        "ca_membres": "30453"
                    },
                    {
                        "id_oeuvre": "1770",
                        "titre": "Les particules élémentaires",
                        "nom": "Houellebecq",
                        "prenoms": "Michel",
                        "type": "livres",
                        "url": "/livres/Houellebecq-Les-particules-elementaires/1770"
                    }
                ]

        Raises:
            Aucune exception - retourne [] en cas d'erreur
        """
        if not term or not term.strip():
            return []

        if self._circuit_open:
            raise self._circuit_open_error()

        # Vérifier le cache disque/in-memory d'abord
        cache_key = term.strip().lower()

        # Support pour un service de cache disque injecté (BabelioCacheService)
        cache_service = getattr(self, "cache_service", None)
        if cache_service is not None:
            try:
                # disk IO can block; run in threadpool to avoid blocking event loop
                wrapper = await asyncio.to_thread(
                    cache_service.get_cached, term, "search"
                )
                # choose log function based on env control
                log_fn = (
                    logger.info
                    if getattr(self, "_cache_log_enabled", False)
                    else logger.debug
                )

                if wrapper is not None:
                    # original-term hit
                    items = None
                    if isinstance(wrapper, dict):
                        items = len(wrapper.get("data") or [])
                    log_fn(
                        f"[BabelioCache] HIT (orig) key='{term}' items={items} ts={getattr(wrapper, 'get', lambda *_: None)('ts')}"
                    )
                    if self._debug_log_enabled:
                        logger.info(
                            f"🔍 [DEBUG] search: CACHE HIT (orig) - returning {items} cached result(s)"
                        )
                    self._log_request("search", term, 200, True, 0)
                    # Ensure we always return a list (function annotated -> list[dict])
                    if isinstance(wrapper, dict):
                        return list(wrapper.get("data") or [])
                    return list(wrapper or [])

                # try lowercased key too for compatibility
                wrapper = await asyncio.to_thread(
                    cache_service.get_cached, cache_key, "search"
                )
                if wrapper is not None:
                    items = None
                    if isinstance(wrapper, dict):
                        items = len(wrapper.get("data") or [])
                    log_fn(
                        f"[BabelioCache] HIT (norm) key='{cache_key}' items={items} ts={getattr(wrapper, 'get', lambda *_: None)('ts')}"
                    )
                    if self._debug_log_enabled:
                        logger.info(
                            f"🔍 [DEBUG] search: CACHE HIT (norm) - returning {items} cached result(s)"
                        )
                    self._log_request("search", term, 200, True, 0)
                    # Ensure we always return a list (function annotated -> list[dict])
                    if isinstance(wrapper, dict):
                        return list(wrapper.get("data") or [])
                    return list(wrapper or [])

                # both misses
                log_fn(f"[BabelioCache] MISS keys=(orig='{term}', norm='{cache_key}')")
            except Exception:
                # on any cache error, treat as cache miss and continue
                logger.exception(
                    "Erreur lors de l'accès au cache disque; fallback réseau"
                )

        # Respect du rate limiting avec délai obligatoire
        async with self.rate_limiter:
            # Calculer le temps d'attente nécessaire
            current_time = time.time()
            time_since_last = current_time - self.last_request_time

            if time_since_last < self.min_interval:
                wait_time = self.min_interval - time_since_last
                logger.debug(f"Rate limiting: attente de {wait_time:.1f}s")
                await asyncio.sleep(wait_time)

            self._ensure_cookie_fresh()

            self.last_request_time = time.time()
            url = f"{self.base_url}{self.search_endpoint}"

            # Format JSON exact découvert via DevTools
            payload = {"term": term.strip(), "isMobile": False}

            t0 = time.time()

            try:
                logger.debug(f"Recherche Babelio pour: {term}")
                if self._debug_log_enabled:
                    logger.info(f"🔍 [DEBUG] search: POST {url} payload={payload}")

                search_headers = {
                    **self._get_default_headers(),
                    "Cookie": self._stored_cookie or self._default_cookie_header(),
                }
                response = await self._send(
                    "POST", url, search_headers, json_body=payload
                )
                return await self._handle_search_response(response, term, cache_key, t0)

            except BabelioBlockedError:
                # Propager pour que verify_author/verify_book signalent le blocage
                raise
            except TimeoutError as e:
                logger.error(f"Timeout Babelio pour: {term}")
                if isinstance(e, BabelioConnectTimeoutError):
                    self._open_circuit_on_connection_timeout()
                self._log_request("search", term, 0, False, (time.time() - t0) * 1000)
                raise TimeoutError(
                    f"Timeout lors de la recherche Babelio: {term}"
                ) from e
            except (aiohttp.ClientError, curl_exceptions.RequestException) as e:
                logger.error(f"Erreur réseau Babelio pour {term}: {e}")
                self._log_request("search", term, 0, False, (time.time() - t0) * 1000)
                raise aiohttp.ClientError(
                    f"Erreur réseau lors de la recherche Babelio: {term}"
                ) from e
            except Exception as e:
                logger.error(f"Erreur inattendue Babelio pour {term}: {e}")
                self._log_request("search", term, 0, False, (time.time() - t0) * 1000)
                return []

    async def verify_author(self, author_name: str) -> dict[str, Any]:
        """Vérifie et corrige l'orthographe d'un nom d'auteur.

        Args:
            author_name: Nom de l'auteur à vérifier

        Returns:
            Dict avec format standardisé:
                {
                    'status': 'verified'|'corrected'|'not_found'|'error',
                    'original': str,
                    'babelio_suggestion': str|None,
                    'confidence_score': float (0.0-1.0),
                    'babelio_data': dict|None,  # Données brutes Babelio
                    'babelio_url': str|None,   # URL canonique
                    'error_message': str|None  # Si status='error'
                }
        """
        if not author_name or not author_name.strip():
            return self._create_error_result(author_name, "Nom d'auteur vide")

        try:
            results = await self.search(author_name)

            # Chercher le meilleur match auteur
            best_author = self._find_best_author_match(results, author_name)

            if best_author is None:
                return {
                    "status": "not_found",
                    "original": author_name,
                    "babelio_suggestion": None,
                    "confidence_score": 0.0,
                    "babelio_data": None,
                    "babelio_url": None,
                    "error_message": None,
                }

            # Construire le nom suggéré
            suggested_name = self._format_author_name(
                best_author.get("prenoms"), best_author.get("nom")
            )

            # Calculer score de confiance
            confidence = self._calculate_similarity(author_name, suggested_name)

            # Déterminer le statut
            status = "verified" if confidence >= 0.95 else "corrected"

            return {
                "status": status,
                "original": author_name,
                "babelio_suggestion": suggested_name,
                "confidence_score": confidence,
                "babelio_data": best_author,
                "babelio_url": self._build_full_url(best_author.get("url", "")),
                "error_message": None,
            }

        except BabelioBlockedError as e:
            return {
                "status": "blocked_403",
                "reason": _blocked_reason(e),
                "original": author_name,
                "babelio_suggestion": None,
                "confidence_score": 0.0,
                "babelio_data": None,
                "babelio_url": None,
                "error_message": BLOCKED_403_MESSAGE,
            }
        except (TimeoutError, aiohttp.ClientError):
            # Propager les erreurs réseau/timeout pour que le script de migration
            # puisse les détecter et arrêter le traitement
            raise
        except Exception as e:
            logger.error(f"Erreur verify_author pour {author_name}: {e}")
            return self._create_error_result(author_name, str(e))

    async def verify_book(
        self, title: str, author: str | None = None
    ) -> dict[str, Any]:
        """Vérifie et corrige l'orthographe d'un titre de livre.

        Args:
            title: Titre du livre à vérifier
            author: Nom de l'auteur (optionnel, améliore la précision)

        Returns:
            Dict avec format:
                {
                    'status': 'verified'|'corrected'|'not_found'|'error',
                    'original_title': str,
                    'babelio_suggestion_title': str|None,
                    'original_author': str|None,
                    'babelio_suggestion_author': str|None,
                    'confidence_score': float,
                    'babelio_data': dict|None,
                    'babelio_url': str|None,
                    'error_message': str|None
                }
        """
        if not title or not title.strip():
            return self._create_book_error_result(title, author, "Titre vide")

        try:
            # Recherche par titre uniquement (Issue #124: Terminus Malaussène)
            # L'auteur sera utilisé pour filtrer les résultats, pas dans la query
            search_term = title

            if self._debug_log_enabled:
                logger.info(
                    f"🔍 [DEBUG] verify_book: search_term='{search_term}' "
                    f"(author filter: '{author or 'None'}')"
                )

            results = await self.search(search_term)

            if self._debug_log_enabled:
                books_count = len([r for r in results if r.get("type") == "livres"])
                authors_count = len([r for r in results if r.get("type") == "auteurs"])
                logger.info(
                    f"🔍 [DEBUG] verify_book: {len(results)} résultat(s) - {books_count} livre(s), {authors_count} auteur(s)"
                )

            # Chercher le meilleur match livre
            best_book = self._find_best_book_match(results, title, author)

            # Titre courant (Issue #341) : aucun livre de cet auteur dans la
            # recherche par titre (homonymes populaires en tête, ex.
            # « L'héritage » → Paolini, Grisham…). Une seule recherche de repli
            # « titre + auteur » remonte le bon livre. Babelio écrit ses titres
            # avec l'apostrophe droite : « L’Héritage » → « L'Héritage ».
            if best_book is None and author:
                fallback_term = f"{title} {author}".replace("’", "'")
                if self._debug_log_enabled:
                    logger.info(
                        f"🔍 [DEBUG] verify_book: aucun livre de '{author}' — "
                        f"repli sur '{fallback_term}'"
                    )
                fallback_results = await self.search(fallback_term)
                best_book = self._find_best_book_match(fallback_results, title, author)

            if self._debug_log_enabled:
                if best_book:
                    logger.info(
                        f"🔍 [DEBUG] verify_book: Match '{best_book.get('titre')}' par {self._format_author_name(best_book.get('prenoms'), best_book.get('nom'))}"
                    )
                else:
                    logger.info(
                        "🔍 [DEBUG] verify_book: Aucun match dans _find_best_book_match"
                    )

            if best_book is None:
                # Stratégie de fallback: Si "titre + auteur" ne donne rien ET qu'on a un auteur,
                # on réessaye avec juste le titre, puis on vérifie l'auteur par scraping
                if author and len(results) == 0:
                    if self._debug_log_enabled:
                        logger.info(
                            f"🔍 [DEBUG] verify_book: Fallback - recherche avec titre seul '{title}'"
                        )

                    # Recherche avec titre seul
                    title_only_results = await self.search(title)

                    if self._debug_log_enabled:
                        books_count = len(
                            [r for r in title_only_results if r.get("type") == "livres"]
                        )
                        logger.info(
                            f"🔍 [DEBUG] verify_book: Fallback trouvé {books_count} livre(s)"
                        )

                    # Pour chaque livre trouvé, scraper la page pour vérifier l'auteur
                    books = [r for r in title_only_results if r.get("type") == "livres"]
                    for book in books:
                        book_url_relative = book.get("url")
                        if not book_url_relative:
                            continue

                        book_url = self._build_full_url(book_url_relative)

                        # Scraper l'auteur depuis la page
                        scraped_author = await self._scrape_author_from_book_page(
                            book_url
                        )

                        if scraped_author:
                            # Calculer la similarité entre l'auteur attendu et l'auteur scraped
                            similarity = self._calculate_similarity(
                                author, scraped_author
                            )

                            if self._debug_log_enabled:
                                logger.info(
                                    f"🔍 [DEBUG] verify_book: Fallback - '{book.get('titre')}' author '{author}' vs scraped '{scraped_author}' = {similarity:.2f}"
                                )

                            # Si l'auteur correspond (seuil > 0.7), on a trouvé le bon livre
                            if similarity > 0.7:
                                if self._debug_log_enabled:
                                    logger.info(
                                        "🔍 [DEBUG] verify_book: Fallback SUCCESS - match trouvé avec auteur scraped"
                                    )

                                # Utiliser le livre trouvé comme best_book
                                best_book = book
                                # Ajouter les champs auteur manquants (puisque scraping retourne juste le nom)
                                # On ne peut pas extraire prénom/nom séparément du scraping, donc on utilise le nom complet
                                best_book["prenoms"] = None
                                best_book["nom"] = scraped_author
                                break

                # Si toujours pas de résultat après fallback
                if best_book is None:
                    return {
                        "status": "not_found",
                        "original_title": title,
                        "babelio_suggestion_title": None,
                        "original_author": author,
                        "babelio_suggestion_author": None,
                        "confidence_score": 0.0,
                        "babelio_data": None,
                        "babelio_url": None,
                        "babelio_author_url": None,
                        "error_message": None,
                    }

            # Extraire titre et auteur suggérés
            # Nettoyer les sauts de ligne et espaces multiples (Issue #96)
            suggested_title_raw = best_book.get("titre", title)
            suggested_title = (
                " ".join(suggested_title_raw.split()) if suggested_title_raw else title
            )

            # Nettoyer les sauts de ligne dans les champs auteur avant formatage
            prenoms_raw = best_book.get("prenoms")
            nom_raw = best_book.get("nom")
            prenoms_clean = " ".join(str(prenoms_raw).split()) if prenoms_raw else None
            nom_clean = " ".join(str(nom_raw).split()) if nom_raw else None

            suggested_author = self._format_author_name(prenoms_clean, nom_clean)

            # Nettoyer aussi les données brutes pour éviter les newlines dans babelio_data
            babelio_data_clean = {}
            for key, value in best_book.items():
                if isinstance(value, str):
                    babelio_data_clean[key] = " ".join(value.split())
                else:
                    babelio_data_clean[key] = value

            # Score basé sur le titre principalement
            title_confidence = self._calculate_similarity(title, suggested_title)

            # Bonus si l'auteur match aussi
            author_confidence = 1.0
            if author and suggested_author:
                author_confidence = self._calculate_similarity(author, suggested_author)

            # Score combiné (titre poids 70%, auteur 30%)
            confidence = 0.7 * title_confidence + 0.3 * author_confidence

            status = "verified" if confidence >= 0.90 else "corrected"

            # Construire l'URL complète Babelio
            babelio_url = self._build_full_url(best_book.get("url", ""))

            # Enrichissement éditeur: scraper si confiance >= 0.90 (Issue #85)
            babelio_publisher = None
            if confidence >= 0.90 and babelio_url:
                try:
                    babelio_publisher = await self.fetch_publisher_from_url(babelio_url)
                except BabelioBlockedError:
                    raise
                except Exception as e:
                    # Erreur de scraping non fatale, on continue sans éditeur
                    logger.debug(
                        f"Impossible de scraper l'éditeur pour {babelio_url}: {e}"
                    )

            # Enrichissement titre: scraper si titre tronqué détecté (Issue #88)
            if self._is_title_truncated(suggested_title) and babelio_url:
                try:
                    full_title = await self.fetch_full_title_from_url(babelio_url)
                    if full_title:
                        suggested_title = full_title
                        # Mettre à jour aussi babelio_data pour le frontend (Issue #88)
                        babelio_data_clean["titre"] = full_title
                except BabelioBlockedError:
                    raise
                except Exception as e:
                    # Erreur de scraping non fatale, on continue avec titre tronqué
                    logger.debug(
                        f"Impossible de scraper le titre complet pour {babelio_url}: {e}"
                    )

            # Enrichissement URL auteur: scraper depuis la page du livre (Issue #124)
            # On scrape toujours l'URL auteur si on a trouvé un livre sur Babelio,
            # indépendamment du score de confiance (contrairement à l'éditeur/titre)
            babelio_author_url = None
            if babelio_url:
                try:
                    babelio_author_url = await self.fetch_author_url_from_page(
                        babelio_url
                    )
                except BabelioBlockedError:
                    raise
                except Exception as e:
                    # Erreur de scraping non fatale, on continue sans URL auteur
                    logger.debug(
                        f"Impossible de scraper l'URL auteur pour {babelio_url}: {e}"
                    )

            return {
                "status": status,
                "original_title": title,
                "babelio_suggestion_title": suggested_title,
                "original_author": author,
                "babelio_suggestion_author": suggested_author,
                "confidence_score": confidence,
                "babelio_data": babelio_data_clean,
                "babelio_url": babelio_url,
                "babelio_author_url": babelio_author_url,
                "babelio_publisher": babelio_publisher,
                "error_message": None,
            }

        except BabelioBlockedError as e:
            return {
                "status": "blocked_403",
                "reason": _blocked_reason(e),
                "original_title": title,
                "babelio_suggestion_title": None,
                "original_author": author,
                "babelio_suggestion_author": None,
                "confidence_score": 0.0,
                "babelio_data": None,
                "babelio_url": None,
                "babelio_author_url": None,
                "error_message": BLOCKED_403_MESSAGE,
            }
        except (TimeoutError, aiohttp.ClientError):
            # Propager les erreurs réseau/timeout pour que le script de migration
            # puisse les détecter et arrêter le traitement
            raise
        except Exception as e:
            logger.error(f"Erreur verify_book pour {title}/{author}: {e}")
            return self._create_book_error_result(title, author, str(e))

    def _is_title_truncated(self, title: str | None) -> bool:
        """Détecte si un titre est tronqué (se termine par '...').

        Args:
            title: Titre à vérifier

        Returns:
            True si le titre se termine par '...', False sinon
        """
        if not title:
            return False
        return title.strip().endswith("...")

    async def fetch_full_title_from_url(
        self,
        babelio_url: str,
    ) -> str | None:
        """Scrape le titre complet depuis une page Babelio.

        Args:
            babelio_url: URL complète Babelio (ex: https://www.babelio.com/livres/...)

        Returns:
            Titre complet ou None si non trouvé

        Exemple:
            full_title = await service.fetch_full_title_from_url(
                "https://www.babelio.com/livres/Villanova-Le-Chemin-continue--Biographie-de-Georges-Lambric/1498118"
            )
            # → "Le Chemin continue : Biographie de Georges Lambrichs"

        Note:
            Utilise BeautifulSoup4 avec les sélecteurs:
            1. <h1> (prioritaire, contient juste le titre sans nom d'auteur)
            2. <meta property="og:title"> (fallback, nettoie le suffixe " - Babelio")
        """
        if not babelio_url or not babelio_url.strip():
            return None

        try:
            html = await self._fetch_page(babelio_url)
            if html is None:
                return None

            soup = BeautifulSoup(html, "lxml")

            # Priorité 1: h1 (contient juste le titre, sans nom d'auteur)
            h1_tag = soup.find("h1")
            if h1_tag:
                title_raw = str(h1_tag.get_text())
                title_final = restore_lost_apostrophes(" ".join(title_raw.split()))
                logger.debug(
                    f"Titre complet trouvé (h1) pour {babelio_url}: {title_final}"
                )
                return title_final

            # Priorité 2: og:title (fallback, peut contenir "Titre - Auteur - Babelio")
            og_title_tag = soup.find("meta", property="og:title")
            if og_title_tag and hasattr(og_title_tag, "get"):
                content = og_title_tag.get("content")
                if content:
                    title_raw = str(content)
                    title_clean = title_raw.replace(" - Babelio", "").strip()
                    title_final = restore_lost_apostrophes(
                        " ".join(title_clean.split())
                    )
                    logger.debug(
                        f"Titre complet trouvé (og:title) pour {babelio_url}: {title_final}"
                    )
                    return title_final

            logger.debug(f"Titre complet non trouvé pour {babelio_url}")
            return None

        except BabelioBlockedError:
            raise
        except Exception as e:
            logger.error(f"Erreur scraping titre pour {babelio_url}: {e}")
            return None

    async def fetch_publisher_from_url(
        self,
        babelio_url: str,
    ) -> str | None:
        """Scrape l'éditeur depuis une page Babelio.

        Args:
            babelio_url: URL complète Babelio (ex: https://www.babelio.com/livres/...)

        Returns:
            Nom de l'éditeur ou None si non trouvé

        Exemple:
            publisher = await service.fetch_publisher_from_url(
                "https://www.babelio.com/livres/Assouline-Des-visages-et-des-mains-150-portraits-decrivain/1635414"
            )
            # → "Herscher"

        Note:
            Utilise BeautifulSoup4 avec le sélecteur CSS:
            a.tiny_links.dark[href*="/editeur/"]
        """
        if not babelio_url or not babelio_url.strip():
            return None

        try:
            html = await self._fetch_page(babelio_url)
            if html is None:
                return None

            soup = BeautifulSoup(html, "lxml")

            # Sélecteur CSS pour l'éditeur: lien avec classe tiny_links dark
            # pointant vers /editeur/
            editeur_link = soup.select_one('a.tiny_links.dark[href*="/editeur/"]')

            if editeur_link:
                publisher_raw: str = str(editeur_link.text)
                publisher = restore_lost_apostrophes(" ".join(publisher_raw.split()))
                logger.debug(f"Éditeur trouvé pour {babelio_url}: {publisher}")
                return publisher
            logger.debug(f"Éditeur non trouvé pour {babelio_url}")
            return None

        except BabelioBlockedError:
            raise
        except Exception as e:
            logger.error(f"Erreur scraping éditeur pour {babelio_url}: {e}")
            return None

    async def fetch_cover_url_from_babelio_page(
        self,
        babelio_url: str,
        expected_title: str | None = None,
    ) -> str | None:
        """Scrape l'URL de couverture depuis une page Babelio (Issue #238).

        Args:
            babelio_url: URL complète Babelio (ex: https://www.babelio.com/livres/...)
            expected_title: Titre attendu du livre. Si fourni, vérifie que la page
                affiche bien ce livre (détecte les redirections Babelio vers un autre livre).

        Returns:
            URL de la couverture (str), None si non trouvée, ou "TITLE_MISMATCH:<page_title>"
            si le titre de la page ne correspond pas au titre attendu.

        Exemple:
            cover_url = await service.fetch_cover_url_from_babelio_page(
                "https://www.babelio.com/livres/Millet-Simone-monet/1870367",
                expected_title="Simone Émonet",
            )
            # → "https://www.babelio.com/couv/CVT_Simone-monet_42.jpg"

        Note:
            Utilise BeautifulSoup4 avec les sélecteurs:
            1. <meta property="og:image"> (prioritaire)
            2. <img src*="/couv/CVT_"> (fallback)
        """
        from ..utils.text_utils import normalize_for_cover_title_matching

        if not babelio_url or not babelio_url.strip():
            return None

        try:
            # Utiliser le gateway unifié _fetch_page (rate limiting + headers navigateur)
            html = await self._fetch_page(babelio_url)
            if html is None:
                logger.warning(
                    f"Babelio: impossible de scraper couverture pour: {babelio_url}"
                )
                return None

            soup = BeautifulSoup(html, "lxml")

            # Validation du titre : vérifier que la page correspond au livre demandé
            # (Babelio redirige parfois vers un autre livre via des URLs obsolètes)
            if expected_title:
                h1 = soup.find("h1")
                if h1:
                    h1_text = restore_lost_apostrophes(h1.get_text())
                    page_title = normalize_for_cover_title_matching(h1_text)
                    norm_expected = normalize_for_cover_title_matching(expected_title)
                    if (
                        norm_expected not in page_title
                        and page_title not in norm_expected
                    ):
                        page_title_raw = h1_text.strip()
                        logger.warning(
                            f"Titre Babelio ne correspond pas pour {babelio_url}: "
                            f"attendu='{expected_title}', page='{page_title_raw}'"
                        )
                        # Extraire quand même l'URL cover pour proposer à l'utilisateur
                        cover_url_found = ""
                        og_image = soup.find("meta", property="og:image")
                        if og_image and hasattr(og_image, "get"):
                            content = og_image.get("content")
                            if content and str(content).startswith("http"):
                                cover_url_found = str(content)
                        return f"TITLE_MISMATCH:{page_title_raw}|{cover_url_found}"

            # Priorité 1: og:image (peut pointer vers babelio.com ou un CDN comme Amazon)
            og_image = soup.find("meta", property="og:image")
            if og_image and hasattr(og_image, "get"):
                content = og_image.get("content")
                if content and str(content).startswith("http"):
                    cover_url = str(content)
                    logger.debug(
                        f"Couverture trouvée (og:image) pour {babelio_url}: {cover_url}"
                    )
                    return cover_url

            # Priorité 2: img avec src contenant /couv/CVT_
            cover_img = soup.select_one('img[src*="/couv/CVT_"]')
            if cover_img and hasattr(cover_img, "get"):
                src = cover_img.get("src")
                if src:
                    src_str = str(src)
                    if src_str.startswith("http"):
                        logger.debug(
                            f"Couverture trouvée (img CVT_) pour {babelio_url}: {src_str}"
                        )
                        return src_str
                    # URL relative → construire URL absolue
                    cover_url = "https://www.babelio.com" + src_str
                    logger.debug(
                        f"Couverture trouvée (img CVT_ relative) pour {babelio_url}: {cover_url}"
                    )
                    return cover_url

            logger.debug(f"Couverture non trouvée pour {babelio_url}")
            return None

        except BabelioBlockedError:
            # Blocage (403, cookie périmé, circuit ouvert) : à signaler, pas à
            # confondre avec « pas de couverture »
            raise
        except Exception as e:
            logger.error(f"Erreur scraping couverture pour {babelio_url}: {e}")
            return None

    async def fetch_author_name_from_url(self, babelio_url: str) -> str | None:
        """Scrape le nom d'auteur depuis une page auteur Babelio.

        Args:
            babelio_url: URL complète Babelio auteur (ex: https://www.babelio.com/auteur/...)

        Returns:
            Nom de l'auteur ou None si non trouvé

        Exemple:
            author_name = await service.fetch_author_name_from_url(
                "https://www.babelio.com/auteur/Christian-Thorel/165895"
            )
            # → "Christian Thorel"

        Note:
            Utilise BeautifulSoup4 avec le sélecteur h1
            pour extraire le nom depuis la page auteur.
        """
        if not babelio_url or not babelio_url.strip():
            return None

        try:
            html = await self._fetch_page(babelio_url)
            if html is None:
                return None
            soup = BeautifulSoup(html, "lxml")

            # Sur une page auteur, le h1 contient le nom de l'auteur
            h1_tag = soup.find("h1")
            if h1_tag:
                author_raw = str(h1_tag.get_text())
                # Nettoyer les sauts de ligne et espaces multiples
                author_name = restore_lost_apostrophes(" ".join(author_raw.split()))
                logger.debug(f"Nom auteur trouvé pour {babelio_url}: {author_name}")
                return author_name

            logger.debug(f"Nom auteur non trouvé pour {babelio_url}")
            return None

        except BabelioBlockedError:
            raise
        except Exception as e:
            logger.error(f"Erreur scraping auteur pour {babelio_url}: {e}")
            return None

    async def verify_publisher(self, publisher_name: str) -> dict[str, Any]:
        """Vérifie l'orthographe d'un nom d'éditeur.

        Note: Babelio ne semble pas avoir d'API spécifique pour les éditeurs,
        cette fonction cherche dans les résultats généraux.

        Args:
            publisher_name: Nom de l'éditeur à vérifier

        Returns:
            Dict au même format que verify_author
        """
        # Pour l'instant, utilise la même logique que les auteurs
        # Pourrait être affinée plus tard si Babelio expose mieux les éditeurs
        return await self.verify_author(publisher_name)

    async def verify_batch(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Vérifie plusieurs éléments en lot tout en respectant le rate limiting.

        Args:
            items: Liste d'éléments au format:
                [
                    {"type": "author", "name": "Michel Houellebecq"},
                    {"type": "book", "title": "L'Étranger", "author": "Albert Camus"},
                    {"type": "publisher", "name": "Gallimard"}
                ]

        Returns:
            list[dict]: Résultats de vérification dans le même ordre
        """

        async def _verify_one(item: dict[str, Any]) -> dict[str, Any]:
            item_type = item.get("type")

            if item_type == "author":
                return await self.verify_author(item.get("name", ""))
            if item_type == "book":
                return await self.verify_book(item.get("title", ""), item.get("author"))
            if item_type == "publisher":
                return await self.verify_publisher(item.get("name", ""))
            return self._create_error_result(
                str(item), f"Type non supporté: {item_type}"
            )

        # Dispatch all verifications concurrently; each verification still
        # respects the internal rate_limiter in search(). Using gather keeps
        # ordering of results consistent with the input list.
        tasks = [asyncio.create_task(_verify_one(it)) for it in items]
        results = await asyncio.gather(*tasks)
        return list(results)

    def _find_best_author_match(
        self, results: list[dict], search_term: str
    ) -> dict | None:
        """Trouve le meilleur match auteur dans les résultats Babelio."""
        authors = [r for r in results if r.get("type") == "auteurs"]

        if not authors:
            return None

        # Trier par pertinence (nombre de membres/œuvres si disponible)
        authors.sort(
            key=lambda a: (
                int(a.get("ca_membres", 0) or 0),
                int(a.get("ca_oeuvres", 0) or 0),
            ),
            reverse=True,
        )

        return authors[0]

    def _find_best_book_match(
        self, results: list[dict], title: str, author: str | None = None
    ) -> dict | None:
        """Trouve le meilleur match livre dans les résultats Babelio."""
        books = [r for r in results if r.get("type") == "livres"]

        if not books:
            if self._debug_log_enabled:
                logger.info("🔍 [DEBUG] _find_best_book_match: Aucun livre trouvé")
            return None

        if self._debug_log_enabled:
            logger.info(
                f"🔍 [DEBUG] _find_best_book_match: {len(books)} livre(s) avant filtrage"
            )

        # Si on a l'auteur, filtrer par auteur d'abord
        if author:
            author_filtered = []
            for book in books:
                book_author = self._format_author_name(
                    book.get("prenoms"), book.get("nom")
                )
                similarity = (
                    self._calculate_similarity(author, book_author)
                    if book_author
                    else 0.0
                )

                if self._debug_log_enabled:
                    logger.info(
                        f"🔍 [DEBUG] _find_best_book_match: '{book.get('titre')}' - author '{author}' vs '{book_author}' = {similarity:.2f}"
                    )

                if book_author and similarity > 0.7:
                    author_filtered.append(book)

            if self._debug_log_enabled:
                logger.info(
                    f"🔍 [DEBUG] _find_best_book_match: {len(author_filtered)} livre(s) après filtre auteur (seuil>0.7)"
                )

            if author_filtered:
                books = author_filtered
            else:
                # Aucun livre ne correspond à l'auteur → not_found
                return None

        # Trier par pertinence (copies, notes si disponibles)
        books.sort(
            key=lambda b: (
                int(b.get("ca_copies", 0) or 0),
                float(b.get("ca_note", 0) or 0),
            ),
            reverse=True,
        )

        return books[0]

    def _calculate_similarity(self, str1: str, str2: str) -> float:
        """Calcule la similarité entre deux chaînes (0.0 à 1.0).

        Utilise difflib.SequenceMatcher qui implémente l'algorithme
        de Ratcliff-Obershelp pour la similarité de séquences.

        Normalise également les ligatures latines (œ→oe, æ→ae) pour
        éviter les faux négatifs sur les titres français.
        """
        if not str1 or not str2:
            return 0.0

        # Normaliser : minuscules, espaces supprimés
        s1 = str1.lower().strip()
        s2 = str2.lower().strip()

        # Normaliser les ligatures latines (œ→oe, æ→ae)
        # Cas minuscules
        s1 = s1.replace("œ", "oe").replace("æ", "ae")
        s2 = s2.replace("œ", "oe").replace("æ", "ae")
        # Cas majuscules (déjà passées en minuscules, mais gardons pour cohérence)
        s1 = s1.replace("Œ".lower(), "oe").replace("Æ".lower(), "ae")
        s2 = s2.replace("Œ".lower(), "oe").replace("Æ".lower(), "ae")

        if s1 == s2:
            return 1.0

        return SequenceMatcher(None, s1, s2).ratio()

    def _format_author_name(self, prenoms: Any, nom: Any) -> str:
        """Formate un nom d'auteur à partir des données Babelio."""
        prenoms_str = str(prenoms).strip() if prenoms else ""
        nom_str = str(nom).strip() if nom else ""

        # Nettoyer les virgules et espaces en fin de chaîne (bug Babelio)
        prenoms_str = prenoms_str.rstrip(", ")
        nom_str = nom_str.rstrip(", ")

        if prenoms_str and nom_str:
            return f"{prenoms_str} {nom_str}"
        if nom_str:
            return nom_str
        if prenoms_str:
            return prenoms_str
        return ""

    def _build_full_url(self, relative_url: str) -> str:
        """Construit une URL complète Babelio."""
        if not relative_url:
            return ""
        if relative_url.startswith("http"):
            return relative_url
        return f"{self.base_url}{relative_url}"

    async def fetch_author_url_from_page(
        self,
        babelio_url: str,
    ) -> str | None:
        """Scrape l'URL auteur depuis une page livre Babelio (Issue #124).

        Args:
            babelio_url: URL complète Babelio du livre

        Returns:
            URL complète de l'auteur ou None si non trouvée

        Exemple:
            author_url = await service.fetch_author_url_from_page(
                "https://www.babelio.com/livres/Garreta-Sphinx/149981"
            )
            # → "https://www.babelio.com/auteur/Anne-F-Garreta/20464"

        Note:
            Utilise BeautifulSoup4 avec le sélecteur CSS:
            a[href*="/auteur/"]
        """
        if not babelio_url or not babelio_url.strip():
            return None

        try:
            if self._debug_log_enabled:
                logger.info(
                    f"🔍 [DEBUG] fetch_author_url_from_page: Fetching {babelio_url}"
                )

            html = await self._fetch_page(babelio_url)
            if html is None:
                if self._debug_log_enabled:
                    logger.info(
                        "🔍 [DEBUG] fetch_author_url_from_page: HTTP error (None returned)"
                    )
                return None

            soup = BeautifulSoup(html, "lxml")

            # Sélecteur CSS pour l'auteur: premier lien pointant vers /auteur/
            auteur_link = soup.select_one('a[href*="/auteur/"]')

            if auteur_link and hasattr(auteur_link, "get"):
                href = auteur_link.get("href")
                if href and isinstance(href, str):
                    author_url = self._build_full_url(href)
                    if self._debug_log_enabled:
                        logger.info(
                            f"🔍 [DEBUG] fetch_author_url_from_page: URL auteur trouvée '{author_url}'"
                        )
                    return author_url
                if self._debug_log_enabled:
                    logger.info(
                        "🔍 [DEBUG] fetch_author_url_from_page: Lien auteur sans href valide"
                    )
                return None
            if self._debug_log_enabled:
                logger.info(
                    "🔍 [DEBUG] fetch_author_url_from_page: Aucun lien auteur trouvé avec sélecteur 'a[href*=\"/auteur/\"]'"
                )
            return None

        except BabelioBlockedError:
            raise
        except Exception as e:
            logger.error(f"Erreur scraping URL auteur pour {babelio_url}: {e}")
            if self._debug_log_enabled:
                logger.info(
                    f"🔍 [DEBUG] fetch_author_url_from_page: Exception {type(e).__name__}: {e}"
                )
            return None

    def _create_error_result(self, original: str, error_message: str) -> dict[str, Any]:
        """Crée un résultat d'erreur standardisé pour auteur."""
        return {
            "status": "error",
            "original": original,
            "babelio_suggestion": None,
            "confidence_score": 0.0,
            "babelio_data": None,
            "babelio_url": None,
            "error_message": error_message,
        }

    def _create_book_error_result(
        self, title: str, author: str | None, error_message: str
    ) -> dict[str, Any]:
        """Crée un résultat d'erreur standardisé pour livre."""
        return {
            "status": "error",
            "original_title": title,
            "babelio_suggestion_title": None,
            "original_author": author,
            "babelio_suggestion_author": None,
            "confidence_score": 0.0,
            "babelio_data": None,
            "babelio_url": None,
            "babelio_author_url": None,
            "error_message": error_message,
        }

    async def _scrape_author_from_book_page(
        self,
        babelio_url: str,
    ) -> str | None:
        """Scrape le nom de l'auteur depuis une page livre Babelio.

        Args:
            babelio_url: URL complète Babelio du livre

        Returns:
            Nom de l'auteur ou None si non trouvé

        Note:
            Utilise BeautifulSoup pour extraire le nom de l'auteur
            depuis le lien avec classe 'livre_auteur' ou href contenant '/auteur/'.
        """
        if not babelio_url or not babelio_url.strip():
            return None

        try:
            if self._debug_log_enabled:
                logger.info(
                    f"🔍 [DEBUG] _scrape_author_from_book_page: Fetching {babelio_url}"
                )

            html = await self._fetch_page(babelio_url)
            if html is None:
                return None

            soup = BeautifulSoup(html, "lxml")

            # Stratégie 1: Chercher un lien avec classe 'livre_auteur'
            auteur_link = soup.select_one("a.livre_auteur")

            # Stratégie 2: Si non trouvé, chercher le premier lien vers /auteur/
            if not auteur_link:
                auteur_link = soup.select_one('a[href*="/auteur/"]')

            if auteur_link:
                # Utiliser separator=' ' pour forcer un espace entre les éléments HTML
                # Cela évite les noms collés comme "DarioFranceschini" (Issue #159)
                author_name = restore_lost_apostrophes(
                    auteur_link.get_text(separator=" ", strip=True)
                )
                if author_name:
                    if self._debug_log_enabled:
                        logger.info(
                            f"🔍 [DEBUG] _scrape_author_from_book_page: Found author '{author_name}'"
                        )
                    return author_name

            if self._debug_log_enabled:
                logger.info(
                    f"🔍 [DEBUG] _scrape_author_from_book_page: No author found on {babelio_url}"
                )
            return None

        except BabelioBlockedError:
            raise
        except Exception as e:
            logger.error(
                f"Erreur scraping auteur pour {babelio_url}: {e}", exc_info=True
            )
            return None

    async def close(self):
        """Ferme proprement la session HTTP.

        À appeler à la fin de l'utilisation pour éviter les warnings asyncio.
        """
        # Chaque requête ouvre et ferme sa propre session curl_cffi (_send) :
        # rien à fermer ici. Méthode conservée pour les appelants existants.
        return


# Instance globale du service (pattern singleton pour réutiliser la session)
babelio_service = BabelioService()

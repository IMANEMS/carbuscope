"""Client HTTP commun : timeouts, réessais automatiques et respect des limites d'appel."""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from carbuscope import __version__
from carbuscope.erreurs import SourceIndisponible

TIMEOUT = (10, 60)  # 10 s pour se connecter, 60 s pour recevoir la réponse


def creer_session(essais: int = 3, attente: float = 2.0) -> requests.Session:
    """3 réessais, avec une attente qui double (2 s, 4 s, 8 s).

    On réessaie seulement les erreurs passagères (429 trop d'appels, 5xx panne serveur),
    et on respecte l'en-tête Retry-After quand la source le donne.
    """
    reessais = Retry(
        total=essais,
        backoff_factor=attente,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=reessais))
    session.headers["User-Agent"] = f"CarbuScope/{__version__} (projet etudiant)"
    return session


def telecharger(
    session: requests.Session, url: str, params: dict | None = None
) -> requests.Response:
    try:
        reponse = session.get(url, params=params, timeout=TIMEOUT)
        reponse.raise_for_status()
    except requests.RequestException as erreur:
        # On ne fait pas disparaître l'erreur : on la transforme en erreur métier claire.
        raise SourceIndisponible(f"{url} : {erreur}") from erreur
    return reponse

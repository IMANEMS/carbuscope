"""Prix du pétrole Brent (série RBRTE, dollars par baril) : API v2 de l'EIA.

Données publiques américaines. Une valeur par jour ouvré, publiée avec environ 2 jours
de retard. On redemande les 30 derniers jours à chaque fois : l'entrepôt gardera
une seule ligne par date (pas de doublon), et un jour manqué se rattrape tout seul.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import requests

from carbuscope.connecteurs.base import Connecteur
from carbuscope.erreurs import DonneesInvalides

URL = "https://api.eia.gov/v2/petroleum/pri/spt/data/"
SERIE_BRENT = "RBRTE"
MASQUE = "***MASQUE***"


class ConnecteurEIA(Connecteur):
    source = "eia_brent"
    extension = "json"
    content_type = "application/json"
    collection_nosql = "reponses_eia"

    def __init__(self, session: requests.Session, api_key: str | None, maintenant=None) -> None:
        super().__init__(session, maintenant)
        if not api_key:
            raise ValueError("La variable d'environnement EIA_API_KEY est vide")
        self.api_key = api_key

    def url(self) -> str:
        return URL

    def params(self) -> dict[str, Any]:
        debut = (self.maintenant - timedelta(days=30)).date().isoformat()
        return {
            "api_key": self.api_key,
            "frequency": "daily",
            "data[0]": "value",
            "facets[series][]": SERIE_BRENT,
            "start": debut,
            "sort[0][column]": "period",
            "sort[0][direction]": "desc",
            "length": 100,
        }

    def masquer_secrets(self, contenu: bytes) -> bytes:
        # L'EIA recopie la clé dans sa réponse : on ne garde jamais un secret, même en brut.
        return contenu.replace(self.api_key.encode(), MASQUE.encode())

    def valider(self, contenu: bytes) -> None:
        try:
            document = json.loads(contenu)
        except json.JSONDecodeError as erreur:
            raise DonneesInvalides(f"eia : réponse non JSON ({erreur})") from erreur
        lignes = document.get("response", {}).get("data")
        if not isinstance(lignes, list) or not lignes:
            raise DonneesInvalides("eia : aucune donnée dans response.data")
        for ligne in lignes:
            if not {"period", "value", "series"} <= ligne.keys():
                raise DonneesInvalides("eia : une ligne n'a pas period/value/series")

"""Jours fériés en France métropolitaine : API calendrier.api.gouv.fr (Licence Ouverte)."""

from __future__ import annotations

import json
from typing import Any

import requests

from carbuscope.connecteurs.base import Connecteur
from carbuscope.erreurs import DonneesInvalides

URL_BASE = "https://calendrier.api.gouv.fr/jours-feries/metropole"


class ConnecteurJoursFeries(Connecteur):
    source = "jours_feries"
    extension = "json"
    content_type = "application/json"
    collection_nosql = "reponses_jours_feries"

    def __init__(self, session: requests.Session, annee: int, maintenant=None) -> None:
        super().__init__(session, maintenant)
        self.annee = annee

    def url(self) -> str:
        return f"{URL_BASE}/{self.annee}.json"

    def valider(self, contenu: bytes) -> None:
        try:
            document = json.loads(contenu)
        except json.JSONDecodeError as erreur:
            raise DonneesInvalides(f"jours_feries : réponse non JSON ({erreur})") from erreur
        if not isinstance(document, dict) or not document:
            raise DonneesInvalides("jours_feries : réponse vide")
        if not all(date.startswith(str(self.annee)) for date in document):
            raise DonneesInvalides(f"jours_feries : des dates ne sont pas en {self.annee}")

    def document_nosql(self, contenu: bytes) -> dict[str, Any]:
        return {"annee": self.annee, "jours": json.loads(contenu)}

"""Taux de change dollar → euro : API Frankfurter (taux de référence de la BCE).

Un taux par jour ouvré, publié vers 16 h (heure de Paris). On redemande les 45 derniers
jours à chaque fois : ça couvre les 30 jours de Brent demandés à l'EIA (+ marge), et un jour
manqué se rattrape tout seul.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from carbuscope.connecteurs.base import Connecteur
from carbuscope.erreurs import DonneesInvalides

URL_BASE = "https://api.frankfurter.dev/v1"
JOURS_HISTORIQUE = 45


class ConnecteurFrankfurter(Connecteur):
    source = "frankfurter"
    extension = "json"
    content_type = "application/json"
    collection_nosql = "reponses_frankfurter"

    def url(self) -> str:
        debut = (self.maintenant - timedelta(days=JOURS_HISTORIQUE)).date().isoformat()
        return f"{URL_BASE}/{debut}.."

    def params(self) -> dict[str, Any]:
        return {"base": "USD", "symbols": "EUR"}

    def valider(self, contenu: bytes) -> None:
        try:
            document = json.loads(contenu)
        except json.JSONDecodeError as erreur:
            raise DonneesInvalides(f"frankfurter : réponse non JSON ({erreur})") from erreur
        taux = document.get("rates")
        if not isinstance(taux, dict) or not taux:
            raise DonneesInvalides("frankfurter : aucun taux dans « rates »")
        for jour, valeurs in taux.items():
            if not isinstance(valeurs, dict) or "EUR" not in valeurs:
                raise DonneesInvalides(f"frankfurter : pas de taux EUR pour {jour}")

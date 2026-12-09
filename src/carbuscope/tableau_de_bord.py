"""Données du tableau de bord : tout ce que la page affiche, en un seul appel.

La page (static/tableau-de-bord.html) appelle /tableau-de-bord/donnees une seule fois.
Ici on lance les requêtes BigQuery en parallèle, puis on garde le résultat 5 minutes
en mémoire : 100 visiteurs = 1 seule série de requêtes (moins cher et plus rapide).
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

# Paramètres métier du client, affichés dans la page (mêmes valeurs que dbt_project.yml).
PARAMETRES = {
    "client": "Urbalivre",
    "conso_mensuelle_litres": 9000,
    "plein_litres": 80,
    "rayon_depots_km": 5,
    "seuil_alerte_brent_pct": 5,
    "seuil_anomalie_z": 3,
    "sla_minutes": 45,
    "objectif_sla_pct": 95,
}

# nom : requête. {metier} et {supervision} sont remplacés par le lecteur.
REQUETES = {
    "q1": "SELECT * FROM `{metier}.ind_q1_stations_proches_depots` ORDER BY code_depot, rang",
    "q2": "SELECT * FROM `{metier}.ind_q2_delai_repercussion` ORDER BY delai_jours",
    "q3": "SELECT * FROM `{metier}.ind_q3_ecart_autoroute` ORDER BY code_produit",
    "q4": "SELECT * FROM `{metier}.ind_q4_jour_semaine` ORDER BY num_jour_semaine",
    "q5": """SELECT * FROM `{metier}.ind_q5_variations_gazole`
             ORDER BY date_jour DESC LIMIT 120""",
    "q6": "SELECT * FROM `{metier}.ind_q6_budget_mensuel` ORDER BY annee_mois DESC LIMIT 12",
    "brent": """SELECT * FROM `{metier}.ind_alerte_brent`
                ORDER BY date_prix DESC LIMIT 120""",
    "rapprochement": "SELECT * FROM `{metier}.ind_taux_rapprochement`",
    "departements": """
        SELECT departement,
               AVG(prix_eur_litre) AS prix_moyen,
               MIN(prix_eur_litre) AS prix_min,
               COUNT(*) AS nb_stations
        FROM `{metier}.prix_courants`
        WHERE code_produit = 'GAZOLE' AND prix_recent AND est_ile_de_france
        GROUP BY departement ORDER BY departement""",
    "marche": """
        SELECT code_produit,
               AVG(prix_eur_litre) AS prix_moyen_france,
               AVG(IF(est_ile_de_france, prix_eur_litre, NULL)) AS prix_moyen_idf,
               COUNT(DISTINCT station_id) AS nb_stations,
               MAX(maj_utc) AS derniere_maj_utc
        FROM `{metier}.prix_courants`
        WHERE prix_recent
        GROUP BY code_produit ORDER BY code_produit""",
    "sources": "SELECT * FROM `{supervision}.etat_sources` ORDER BY source",
    "sla": "SELECT * FROM `{supervision}.sla_resume`",
    "fraicheur": """SELECT * FROM `{supervision}.sla_fraicheur_horaire`
                    ORDER BY heure DESC LIMIT 72""",
}

DUREE_CACHE_S = 300
_verrou = threading.Lock()
_cache: dict[str, Any] = {"quand": 0.0, "donnees": None}


def _lire(lecteur: Any, nom: str) -> tuple[str, Any]:
    """Une requête qui échoue ne casse pas toute la page : la section affichera « indisponible »."""
    try:
        return nom, lecteur.lire(REQUETES[nom])
    except Exception as erreur:  # noqa: BLE001 – on veut une page partielle plutôt qu'une erreur
        return nom, {"erreur": type(erreur).__name__}


def collecter(lecteur: Any) -> dict[str, Any]:
    with ThreadPoolExecutor(max_workers=len(REQUETES)) as executeur:
        resultats = dict(executeur.map(lambda nom: _lire(lecteur, nom), REQUETES))
    resultats["parametres"] = PARAMETRES
    resultats["genere_utc"] = datetime.now(UTC).isoformat()
    return resultats


def donnees(lecteur: Any, maintenant: float | None = None) -> dict[str, Any]:
    maintenant = time.monotonic() if maintenant is None else maintenant
    with _verrou:
        if _cache["donnees"] is None or maintenant - _cache["quand"] > DUREE_CACHE_S:
            _cache["donnees"] = collecter(lecteur)
            _cache["quand"] = maintenant
        return _cache["donnees"]


def vider_cache() -> None:
    with _verrou:
        _cache["donnees"] = None

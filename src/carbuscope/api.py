"""API REST de CarbuScope (FastAPI). Documentation Swagger automatique sur /docs.

Elle lit les couches « métier » et « supervision » de BigQuery, avec le compte de service
« lecture-metier » (rôle lecture seule) : elle ne peut rien modifier.
Elle sert aussi le tableau de bord (application web) sur /tableau-de-bord.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from carbuscope import __version__, tableau_de_bord

# nom : (table, description, tri)
INDICATEURS = {
    "q1": (
        "ind_q1_stations_proches_depots",
        "Stations les moins chères à moins de 5 km des dépôts",
        "code_depot, rang",
    ),
    "q2": (
        "ind_q2_delai_repercussion",
        "Délai de répercussion du Brent sur le gazole",
        "delai_jours",
    ),
    "q3": ("ind_q3_ecart_autoroute", "Surcoût sur autoroute", "code_produit"),
    "q4": (
        "ind_q4_jour_semaine",
        "Prix moyen du gazole par jour de la semaine",
        "num_jour_semaine",
    ),
    "q5": (
        "ind_q5_variations_gazole",
        "Variations et volatilité du gazole en Île-de-France",
        "date_jour DESC",
    ),
    "q6": ("ind_q6_budget_mensuel", "Budget carburant mensuel estimé", "annee_mois DESC"),
    "alerte_brent": ("ind_alerte_brent", "Hausse du Brent sur 5 jours ouvrés", "date_prix DESC"),
    "rapprochement": ("ind_taux_rapprochement", "Taux de rapprochement pompe / Brent", "1"),
}
LIMITE_MAX = 500


class Lecteur(Protocol):
    def lire(self, sql: str, parametres: dict[str, Any] | None = None) -> list[dict[str, Any]]: ...


class LecteurBigQuery:
    def __init__(self, projet: str, dataset: str = "metier") -> None:
        from google.cloud import bigquery

        self.bq = bigquery
        self.client = bigquery.Client(project=projet)
        self.prefixe = f"{projet}.{dataset}"
        self.supervision = f"{projet}.supervision"

    def lire(self, sql: str, parametres: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        types = {str: "STRING", int: "INT64", float: "FLOAT64", date: "DATE"}
        config = self.bq.QueryJobConfig(
            query_parameters=[
                # Un filtre vide (None) est envoyé comme STRING NULL : sans ça, BigQuery refuse.
                self.bq.ScalarQueryParameter(nom, types.get(type(valeur), "STRING"), valeur)
                for nom, valeur in (parametres or {}).items()
            ]
        )
        sql = sql.replace("{metier}", self.prefixe).replace("{supervision}", self.supervision)
        return [dict(ligne) for ligne in self.client.query(sql, job_config=config).result()]


_lecteur: Lecteur | None = None


def obtenir_lecteur() -> Lecteur:
    global _lecteur
    if _lecteur is None:
        _lecteur = LecteurBigQuery(os.environ["GCP_PROJECT_ID"])
    return _lecteur


# ---------- Modèles de réponse (ils apparaissent dans Swagger) ----------


class PrixCourant(BaseModel):
    station_id: str
    code_produit: str
    produit: str
    prix_eur_litre: float
    maj_utc: datetime
    age_minutes: int | None = None
    adresse: str | None = None
    ville: str | None = None
    cp: str | None = None
    departement: str | None = None
    type_route: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class PointHistorique(BaseModel):
    date_prix: date
    code_source: str
    prix_moyen_eur_litre: float | None
    prix_min_eur_litre: float | None
    prix_max_eur_litre: float | None
    nb_prix: int


class PrixParSource(BaseModel):
    code_source: str
    prix_moyen_eur_litre: float | None
    prix_origine_moyen: float | None
    unite_origine: str
    nb_prix: int


app = FastAPI(
    title="CarbuScope – API",
    version=__version__,
    description=(
        "Prix des carburants en France et prix du pétrole (Brent), rendus comparables en "
        "euros par litre. Données : prix-carburants (Licence Ouverte), EIA, BCE (Frankfurter)."
    ),
)


@app.get("/sante", tags=["supervision"])
def sante() -> dict[str, str]:
    return {"statut": "ok", "version": __version__}


@app.get("/produits", tags=["référentiel"])
def produits(lecteur: Lecteur = Depends(obtenir_lecteur)) -> list[dict[str, Any]]:
    """La table de référence commune aux deux sources."""
    return lecteur.lire("SELECT * FROM `{metier}.dim_produit` ORDER BY code_produit")


@app.get("/prix/courants", tags=["prix"], response_model=list[PrixCourant])
def prix_courants(
    produit: str = Query("GAZOLE", description="Code produit, ex. GAZOLE, SP98, E10"),
    departement: str | None = Query(None, description="Ex. 92"),
    type_route: str | None = Query(None, pattern="^(Route|Autoroute)$"),
    limite: int = Query(50, ge=1, le=LIMITE_MAX),
    lecteur: Lecteur = Depends(obtenir_lecteur),
) -> list[dict[str, Any]]:
    """Prix actuels (récents) d'un produit, du moins cher au plus cher."""
    sql = """
        SELECT * FROM `{metier}.prix_courants`
        WHERE prix_recent AND code_produit = @produit
          AND (@departement IS NULL OR departement = @departement)
          AND (@type_route IS NULL OR type_route = @type_route)
        ORDER BY prix_eur_litre
        LIMIT @limite
    """
    return lecteur.lire(
        sql,
        {
            "produit": produit.upper(),
            "departement": departement,
            "type_route": type_route,
            "limite": limite,
        },
    )


# ---------- Recherche par ville (barre de recherche du tableau de bord) ----------

# Comparaison sans accents ni majuscules : « le bourget » = « LE BOURGET » = « Le Bourget ».
_SANS_ACCENT = "REGEXP_REPLACE(NORMALIZE(LOWER({x}), NFD), r'\\pM', '')"


@app.get("/recherche/communes", tags=["recherche"])
def recherche_communes(
    q: str = Query(
        ..., min_length=2, max_length=60, description="Début d'un nom de ville ou d'un code postal"
    ),
    lecteur: Lecteur = Depends(obtenir_lecteur),
) -> list[dict[str, Any]]:
    """Suggestions de communes d'Île-de-France qui ont des stations (pour l'autocomplétion)."""
    ville = _SANS_ACCENT.format(x="ville")
    sql = f"""
        SELECT INITCAP(LOWER(ANY_VALUE(ville))) AS ville, cp,
               COUNT(DISTINCT station_id) AS nb_stations
        FROM `{{metier}}.prix_courants`
        WHERE prix_recent AND est_ile_de_france AND ville IS NOT NULL
          AND ({ville} LIKE CONCAT({_SANS_ACCENT.format(x="@q")}, '%')
               OR {ville} LIKE CONCAT('% ', {_SANS_ACCENT.format(x="@q")}, '%')
               OR {ville} LIKE CONCAT('%-', {_SANS_ACCENT.format(x="@q")}, '%')
               OR cp LIKE CONCAT(@q, '%'))
        GROUP BY cp, {ville}
        ORDER BY nb_stations DESC, 1
        LIMIT 10
    """
    return lecteur.lire(sql, {"q": q.strip()})


@app.get("/recherche/prix", tags=["recherche"])
def recherche_prix(
    ville: str = Query(..., min_length=2, max_length=60),
    cp: str = Query(..., pattern=r"^\d{5}$"),
    produit: str = Query("GAZOLE"),
    rayon_km: float = Query(5, gt=0, le=20),
    lecteur: Lecteur = Depends(obtenir_lecteur),
) -> dict[str, Any]:
    """Prix d'une commune et de ses environs : centre = moyenne des stations de la commune."""
    v = _SANS_ACCENT.format(x="ville")
    sql = f"""
        WITH courants AS (
          SELECT * FROM `{{metier}}.prix_courants`
          WHERE prix_recent AND code_produit = @produit AND latitude IS NOT NULL
        ),
        centre AS (
          SELECT AVG(latitude) AS lat, AVG(longitude) AS lon
          FROM `{{metier}}.prix_courants`
          WHERE prix_recent AND cp = @cp AND {v} = {_SANS_ACCENT.format(x="@ville")}
            AND latitude IS NOT NULL
        )
        SELECT c.station_id, c.adresse, INITCAP(LOWER(c.ville)) AS ville, c.cp, c.type_route,
               c.latitude, c.longitude, c.prix_eur_litre, c.maj_utc,
               centre.lat AS centre_latitude, centre.lon AS centre_longitude,
               ROUND(ST_DISTANCE(ST_GEOGPOINT(c.longitude, c.latitude),
                                 ST_GEOGPOINT(centre.lon, centre.lat)) / 1000, 2) AS distance_km,
               (c.cp = @cp
                AND {_SANS_ACCENT.format(x="c.ville")} = {_SANS_ACCENT.format(x="@ville")})
                 AS dans_la_commune
        FROM courants AS c CROSS JOIN centre
        WHERE ST_DWITHIN(ST_GEOGPOINT(c.longitude, c.latitude),
                         ST_GEOGPOINT(centre.lon, centre.lat), @rayon_m)
        ORDER BY c.prix_eur_litre, distance_km
        LIMIT 60
    """
    stations = lecteur.lire(
        sql, {"produit": produit.upper(), "cp": cp, "ville": ville, "rayon_m": rayon_km * 1000}
    )
    moyenne_idf = lecteur.lire(
        """SELECT AVG(prix_eur_litre) AS prix_moyen FROM `{metier}.prix_courants`
           WHERE prix_recent AND est_ile_de_france AND code_produit = @produit""",
        {"produit": produit.upper()},
    )
    return {
        "ville": ville,
        "cp": cp,
        "produit": produit.upper(),
        "rayon_km": rayon_km,
        "prix_moyen_idf": moyenne_idf[0]["prix_moyen"] if moyenne_idf else None,
        "stations": stations,
    }


@app.get(
    "/produits/{code_produit}/historique",
    tags=["prix"],
    response_model=list[PointHistorique],
)
def historique(
    code_produit: str,
    date_debut: date = Query(..., description="AAAA-MM-JJ"),
    date_fin: date = Query(..., description="AAAA-MM-JJ"),
    station_id: str | None = Query(None, description="Une station précise (sinon moyenne France)"),
    lecteur: Lecteur = Depends(obtenir_lecteur),
) -> list[dict[str, Any]]:
    """Historique journalier d'un produit, par source, en euros par litre."""
    if date_fin < date_debut:
        raise HTTPException(422, "date_fin doit être après date_debut")
    if (date_fin - date_debut).days > 366:
        raise HTTPException(422, "période limitée à un an")
    # Le filtre sur date_prix (colonne de partition) limite la lecture aux seuls jours demandés.
    sql = """
        SELECT date_prix, code_source,
               AVG(prix_eur_litre) AS prix_moyen_eur_litre,
               MIN(prix_eur_litre) AS prix_min_eur_litre,
               MAX(prix_eur_litre) AS prix_max_eur_litre,
               COUNT(*) AS nb_prix
        FROM `{metier}.fait_prix`
        WHERE date_prix BETWEEN @date_debut AND @date_fin
          AND code_produit = @code_produit
          AND prix_plausible
          AND (@station_id IS NULL OR station_id = @station_id)
        GROUP BY date_prix, code_source
        ORDER BY date_prix, code_source
    """
    return lecteur.lire(
        sql,
        {
            "code_produit": code_produit.upper(),
            "date_debut": date_debut,
            "date_fin": date_fin,
            "station_id": station_id,
        },
    )


@app.get(
    "/produits/{code_produit}/prix-a-la-date", tags=["prix"], response_model=list[PrixParSource]
)
def prix_a_la_date(
    code_produit: str,
    jour: date = Query(..., alias="date", description="AAAA-MM-JJ"),
    lecteur: Lecteur = Depends(obtenir_lecteur),
) -> list[dict[str, Any]]:
    """Combien coûtait ce produit à la date D, par source ?

    Pour un carburant, on donne aussi son parent (le Brent), converti en euros par litre.
    """
    sql = """
        SELECT f.code_source,
               AVG(f.prix_eur_litre) AS prix_moyen_eur_litre,
               AVG(f.prix_origine) AS prix_origine_moyen,
               ANY_VALUE(f.unite_origine) AS unite_origine,
               COUNT(*) AS nb_prix
        FROM `{metier}.fait_prix` AS f
        WHERE f.date_prix = @jour
          AND f.prix_plausible
          AND f.code_produit IN (
              SELECT code_produit FROM `{metier}.dim_produit` WHERE code_produit = @code_produit
              UNION ALL
              SELECT code_parent FROM `{metier}.dim_produit`
              WHERE code_produit = @code_produit AND code_parent IS NOT NULL
          )
        GROUP BY f.code_source
        ORDER BY f.code_source
    """
    lignes = lecteur.lire(sql, {"code_produit": code_produit.upper(), "jour": jour})
    if not lignes:
        raise HTTPException(404, f"aucun prix pour {code_produit.upper()} le {jour}")
    return lignes


@app.get("/indicateurs", tags=["indicateurs"])
def liste_indicateurs() -> list[dict[str, str]]:
    return [
        {"nom": nom, "description": desc, "url": f"/indicateurs/{nom}"}
        for nom, (_, desc, _) in INDICATEURS.items()
    ]


@app.get("/indicateurs/{nom}", tags=["indicateurs"])
def indicateur(
    nom: str,
    limite: int = Query(200, ge=1, le=LIMITE_MAX),
    lecteur: Lecteur = Depends(obtenir_lecteur),
) -> dict[str, Any]:
    if nom not in INDICATEURS:
        raise HTTPException(404, f"indicateur inconnu ; possibles : {', '.join(INDICATEURS)}")
    table, description, tri = INDICATEURS[nom]
    # Table et tri viennent d'une liste fermée (pas de l'utilisateur) : pas d'injection SQL.
    lignes = lecteur.lire(
        f"SELECT * FROM `{{metier}}.{table}` ORDER BY {tri} LIMIT @limite", {"limite": limite}
    )
    return {"nom": nom, "description": description, "lignes": lignes}


# ---------- Tableau de bord (application web servie par la même API) ----------

PAGE_TABLEAU_DE_BORD = Path(__file__).parent / "static" / "tableau-de-bord.html"


@app.get("/", include_in_schema=False)
def accueil() -> RedirectResponse:
    return RedirectResponse("/tableau-de-bord")


@app.get("/tableau-de-bord", include_in_schema=False)
def page_tableau_de_bord() -> FileResponse:
    return FileResponse(PAGE_TABLEAU_DE_BORD, media_type="text/html")


@app.get("/tableau-de-bord/donnees", tags=["tableau de bord"])
def donnees_tableau_de_bord(lecteur: Lecteur = Depends(obtenir_lecteur)) -> dict[str, Any]:
    """Tout ce que le tableau de bord affiche, en un appel (mis en cache 5 minutes)."""
    return tableau_de_bord.donnees(lecteur)

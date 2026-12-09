"""Tables de la couche « brut » dans BigQuery, et règles de chargement sans doublon.

Pour chaque table : son schéma, ses clés (ce qui rend une ligne unique) et son
partitionnement. Le chargement fait un MERGE sur les clés : rejouer un lot ne crée
jamais de doublon (idempotence), et seuls les prix qui ont changé sont ajoutés
(chargement incrémental).
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Colonnes ajoutées à toutes les tables : d'où vient la ligne (traçabilité).
COLONNES_LOT = [("lot_id", "STRING"), ("collecte_utc", "TIMESTAMP")]


@dataclass(frozen=True)
class Table:
    nom: str
    colonnes: list[tuple[str, str]]
    cles: list[str]
    partition: str | None = None
    clustering: list[str] = field(default_factory=list)

    @property
    def toutes_colonnes(self) -> list[tuple[str, str]]:
        return self.colonnes + COLONNES_LOT


PRIX_CARBURANTS = Table(
    nom="prix_carburants",
    colonnes=[
        ("station_id", "STRING"),
        ("carburant_id", "STRING"),
        ("carburant_nom", "STRING"),
        ("maj", "STRING"),
        ("valeur", "STRING"),
    ],
    # Une ligne = un prix publié par une station pour un carburant à une heure « maj ».
    cles=["station_id", "carburant_id", "maj"],
    partition="collecte_utc",
    clustering=["carburant_id", "station_id"],
)

STATIONS = Table(
    nom="stations_releves",
    colonnes=[
        ("station_id", "STRING"),
        ("latitude", "STRING"),
        ("longitude", "STRING"),
        ("cp", "STRING"),
        ("pop", "STRING"),
        ("adresse", "STRING"),
        ("ville", "STRING"),
        ("automate_24_24", "STRING"),
        ("services", "STRING"),
        ("empreinte", "STRING"),
    ],
    # Une nouvelle ligne seulement quand les attributs de la station changent.
    cles=["station_id", "empreinte"],
    partition="collecte_utc",
    clustering=["station_id"],
)

BRENT = Table(
    nom="brent",
    colonnes=[
        ("periode", "STRING"),
        ("serie", "STRING"),
        ("valeur", "STRING"),
        ("unite", "STRING"),
    ],
    cles=["serie", "periode"],
)

TAUX_CHANGE = Table(
    nom="taux_change",
    colonnes=[
        ("date", "STRING"),
        ("devise_depart", "STRING"),
        ("devise_arrivee", "STRING"),
        ("taux", "STRING"),
    ],
    cles=["date", "devise_depart", "devise_arrivee"],
)

JOURS_FERIES = Table(
    nom="jours_feries",
    colonnes=[("date", "STRING"), ("libelle", "STRING")],
    cles=["date"],
)

LOTS_CHARGES = Table(
    nom="lots_charges",
    colonnes=[
        ("source", "STRING"),
        ("chemin", "STRING"),
        ("nb_lignes", "INT64"),
        ("charge_utc", "TIMESTAMP"),
    ],
    cles=["lot_id"],
    partition="collecte_utc",
)


def sql_merge(projet: str, dataset: str, table: Table, staging: str) -> str:
    """MERGE : on insère seulement les lignes dont les clés n'existent pas encore.

    Dans le lot à charger, une même clé peut apparaître plusieurs fois (le même prix est
    présent dans plusieurs fichiers) : on garde la première collecte.
    """
    cible = f"`{projet}.{dataset}.{table.nom}`"
    source = f"`{projet}.{dataset}.{staging}`"
    noms = [nom for nom, _ in table.toutes_colonnes]
    cles = ", ".join(table.cles)
    condition = " AND ".join(f"c.{k} = s.{k}" for k in table.cles)
    non_nulles = " AND ".join(f"{k} IS NOT NULL" for k in table.cles)
    return f"""
MERGE {cible} AS c
USING (
  SELECT * FROM {source}
  WHERE {non_nulles}
  QUALIFY ROW_NUMBER() OVER (PARTITION BY {cles} ORDER BY collecte_utc, lot_id) = 1
) AS s
ON {condition}
WHEN NOT MATCHED THEN
  INSERT ({", ".join(noms)}) VALUES ({", ".join("s." + n for n in noms)})
""".strip()

"""Chargement de la zone brute (Cloud Storage) vers la couche « brut » de BigQuery.

À chaque passage :
  1. on liste les fichiers bruts des derniers jours ;
  2. on écarte les lots déjà chargés (table lots_charges) : chargement incrémental ;
  3. on lit les fichiers et on les charge par MERGE : aucun doublon, même si on rejoue.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol

from carbuscope.chargement import analyse
from carbuscope.chargement.tables import (
    BRENT,
    JOURS_FERIES,
    LOTS_CHARGES,
    PRIX_CARBURANTS,
    STATIONS,
    TAUX_CHANGE,
    Table,
    sql_merge,
)
from carbuscope.erreurs import DonneesInvalides
from carbuscope.stockage import Stockage

log = logging.getLogger(__name__)

TAILLE_PAQUET = 8  # nombre de fichiers chargés ensemble (limite la mémoire)


@dataclass(frozen=True)
class RegleSource:
    source: str
    analyser: Callable[[bytes], dict[str, list[dict[str, Any]]]]


def _carburants(contenu: bytes) -> dict[str, list[dict[str, Any]]]:
    prix, stations = analyse.analyser_carburants(contenu)
    return {PRIX_CARBURANTS.nom: prix, STATIONS.nom: stations}


REGLES = [
    RegleSource("carburants", _carburants),
    RegleSource("eia_brent", lambda c: {BRENT.nom: analyse.analyser_eia(c)}),
    RegleSource("frankfurter", lambda c: {TAUX_CHANGE.nom: analyse.analyser_frankfurter(c)}),
    RegleSource("jours_feries", lambda c: {JOURS_FERIES.nom: analyse.analyser_jours_feries(c)}),
]
TABLES = {t.nom: t for t in (PRIX_CARBURANTS, STATIONS, BRENT, TAUX_CHANGE, JOURS_FERIES)}


class Entrepot(Protocol):
    def preparer(self, tables: Iterable[Table]) -> None: ...

    def lots_deja_charges(self, source: str) -> set[str]: ...

    def charger(self, table: Table, lignes: list[dict[str, Any]]) -> int: ...


def horodatage_du_lot(lot_id: str) -> datetime:
    """carburants_20261208T130000Z_3f9a1c2e -> 2026-12-08 13:00:00 UTC"""
    horodatage = lot_id.rsplit("_", 2)[1]
    return datetime.strptime(horodatage, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def lot_du_chemin(chemin: str) -> str:
    return chemin.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def fichiers_a_charger(
    stockage: Stockage, source: str, depuis: date, jusqua: date, deja: set[str]
) -> list[str]:
    fichiers: list[str] = []
    jour = depuis
    while jour <= jusqua:
        fichiers += stockage.lister(f"{source}/date={jour:%Y-%m-%d}/")
        jour += timedelta(days=1)
    return [f for f in fichiers if lot_du_chemin(f) not in deja]


def charger_source(
    regle: RegleSource, stockage: Stockage, entrepot: Entrepot, depuis: date, jusqua: date
) -> int:
    deja = entrepot.lots_deja_charges(regle.source)
    fichiers = fichiers_a_charger(stockage, regle.source, depuis, jusqua, deja)
    log.info("Lots à charger", extra={"source": regle.source, "nb_lots": len(fichiers)})
    inserees = 0
    for i in range(0, len(fichiers), TAILLE_PAQUET):
        paquet: dict[str, list[dict[str, Any]]] = {}
        lots: list[dict[str, Any]] = []
        for chemin in fichiers[i : i + TAILLE_PAQUET]:
            lot_id = lot_du_chemin(chemin)
            collecte = horodatage_du_lot(lot_id)
            contenu = stockage.lire(chemin) or b""
            try:
                par_table = regle.analyser(contenu)
            except (DonneesInvalides, ValueError, KeyError) as erreur:
                # Fichier faux (ex. jour de chaos) : on le signale et on le note comme traité
                # avec 0 ligne, pour ne pas le relire à chaque passage.
                log.error(
                    "Lot illisible, ignoré",
                    extra={"source": regle.source, "lot_id": lot_id, "erreur": str(erreur)},
                )
                par_table = {}
            nb = 0
            for nom_table, lignes in par_table.items():
                for ligne in lignes:
                    ligne["lot_id"], ligne["collecte_utc"] = lot_id, collecte.isoformat()
                paquet.setdefault(nom_table, []).extend(lignes)
                nb += len(lignes)
            lots.append(
                {
                    "lot_id": lot_id,
                    "source": regle.source,
                    "chemin": chemin,
                    "nb_lignes": nb,
                    "charge_utc": datetime.now(UTC).isoformat(),
                    "collecte_utc": collecte.isoformat(),
                }
            )
        for nom_table, lignes in paquet.items():
            ajout = entrepot.charger(TABLES[nom_table], lignes)
            inserees += ajout
            log.info(
                "Table chargée",
                extra={"table": nom_table, "lignes_lues": len(lignes), "lignes_ajoutees": ajout},
            )
        # Les lots sont notés « chargés » seulement après le chargement réussi des données.
        entrepot.charger(LOTS_CHARGES, lots)
    return inserees


def charger_tout(
    stockage: Stockage, entrepot: Entrepot, depuis: date, jusqua: date | None = None
) -> int:
    jusqua = jusqua or datetime.now(UTC).date()
    entrepot.preparer([*TABLES.values(), LOTS_CHARGES])
    return sum(charger_source(r, stockage, entrepot, depuis, jusqua) for r in REGLES)


class EntrepotBigQuery:
    def __init__(self, projet: str, dataset: str = "brut", client=None) -> None:
        from google.cloud import bigquery

        self.bq = bigquery
        self.client = client or bigquery.Client(project=projet)
        self.projet, self.dataset = projet, dataset

    def _id(self, nom: str) -> str:
        return f"{self.projet}.{self.dataset}.{nom}"

    def _schema(self, table: Table):
        return [self.bq.SchemaField(nom, type_) for nom, type_ in table.toutes_colonnes]

    def preparer(self, tables: Iterable[Table]) -> None:
        for table in tables:
            definition = self.bq.Table(self._id(table.nom), schema=self._schema(table))
            if table.partition:
                definition.time_partitioning = self.bq.TimePartitioning(field=table.partition)
            if table.clustering:
                definition.clustering_fields = table.clustering
            self.client.create_table(definition, exists_ok=True)

    def lots_deja_charges(self, source: str) -> set[str]:
        requete = f"SELECT lot_id FROM `{self._id(LOTS_CHARGES.nom)}` WHERE source = @source"
        config = self.bq.QueryJobConfig(
            query_parameters=[self.bq.ScalarQueryParameter("source", "STRING", source)]
        )
        return {ligne.lot_id for ligne in self.client.query(requete, job_config=config).result()}

    def charger(self, table: Table, lignes: list[dict[str, Any]]) -> int:
        if not lignes:
            return 0
        staging = f"_staging_{table.nom}"
        config = self.bq.LoadJobConfig(
            schema=self._schema(table), write_disposition="WRITE_TRUNCATE"
        )
        self.client.load_table_from_json(lignes, self._id(staging), job_config=config).result()
        job = self.client.query(sql_merge(self.projet, self.dataset, table, staging))
        job.result()
        return job.num_dml_affected_rows or 0

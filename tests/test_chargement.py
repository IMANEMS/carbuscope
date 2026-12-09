from __future__ import annotations

import json
from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import pytest

from carbuscope.chargement import analyse
from carbuscope.chargement.chargeur import (
    EntrepotBigQuery,
    charger_tout,
    horodatage_du_lot,
    lot_du_chemin,
)
from carbuscope.chargement.tables import PRIX_CARBURANTS, sql_merge
from carbuscope.erreurs import DonneesInvalides
from tests.conftest import faire_zip


class EntrepotMemoire:
    """Imite BigQuery : MERGE = on ajoute seulement les clés absentes."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {}

    def preparer(self, tables) -> None:
        for t in tables:
            self.tables.setdefault(t.nom, [])

    def lots_deja_charges(self, source: str) -> set[str]:
        return {x["lot_id"] for x in self.tables["lots_charges"] if x["source"] == source}

    def charger(self, table, lignes) -> int:
        existantes = {tuple(x[k] for k in table.cles) for x in self.tables[table.nom]}
        ajout = 0
        for ligne in lignes:
            cle = tuple(ligne[k] for k in table.cles)
            if None not in cle and cle not in existantes:
                self.tables[table.nom].append(ligne)
                existantes.add(cle)
                ajout += 1
        return ajout


# ---------- Lecture des fichiers ----------


def test_analyser_carburants(zip_carburants):
    prix, stations = analyse.analyser_carburants(zip_carburants)
    assert prix[0] == {
        "station_id": "56580001",
        "carburant_id": "1",
        "carburant_nom": "Gazole",
        "maj": "2026-12-08 06:55:20",
        "valeur": "2.109",
    }
    assert stations[0]["ville"] == "Bréhan"  # encodage ISO-8859-1 bien lu
    assert stations[0]["latitude"] == "4806100"  # rien n'est converti ici
    assert len(stations[0]["empreinte"]) == 40


@pytest.mark.parametrize("contenu", [b"pas un zip", faire_zip(b"<pdv_liste><pdv>")])
def test_analyser_carburants_illisible(contenu):
    with pytest.raises(DonneesInvalides):
        analyse.analyser_carburants(contenu)


def test_analyser_les_api(reponse_eia, reponse_frankfurter):
    eia = analyse.analyser_eia(json.dumps(reponse_eia).encode())
    assert eia[0] == {
        "periode": "2026-12-04",
        "serie": "RBRTE",
        "valeur": "71.30",
        "unite": "$/BBL",
    }
    taux = analyse.analyser_frankfurter(json.dumps(reponse_frankfurter).encode())
    assert {
        "date": "2026-12-04",
        "devise_depart": "USD",
        "devise_arrivee": "EUR",
        "taux": "0.8601",
    } in taux
    feries = analyse.analyser_jours_feries(b'{"2026-12-25": "Jour de No\\u00ebl"}')
    assert feries == [{"date": "2026-12-25", "libelle": "Jour de Noël"}]


def test_lot_et_horodatage():
    chemin = "jours_feries/date=2026-12-08/jours_feries_20261208T130000Z_3f9a1c2e.json"
    assert lot_du_chemin(chemin) == "jours_feries_20261208T130000Z_3f9a1c2e"
    assert horodatage_du_lot(lot_du_chemin(chemin)) == datetime(2026, 12, 8, 13, tzinfo=UTC)


# ---------- Chargement incrémental et idempotent ----------


def _deposer(brut, source, lot, contenu, ext):
    brut.ecrire(f"{source}/date=2026-12-08/{lot}.{ext}", contenu, "x", {})


def test_rejouer_le_chargement_ne_cree_aucun_doublon(stockages, zip_carburants):
    brut, _ = stockages
    _deposer(brut, "carburants", "carburants_20261208T130000Z_aaaaaaaa", zip_carburants, "zip")
    # Le lot suivant contient les mêmes prix (rien n'a changé dans les stations).
    _deposer(brut, "carburants", "carburants_20261208T131500Z_bbbbbbbb", zip_carburants, "zip")
    entrepot = EntrepotMemoire()

    premier = charger_tout(brut, entrepot, date(2026, 12, 8), date(2026, 12, 8))
    second = charger_tout(brut, entrepot, date(2026, 12, 8), date(2026, 12, 8))

    assert premier == 2 + 1  # 2 prix + 1 station, une seule fois malgré 2 fichiers
    assert second == 0  # rejouer : aucune ligne ajoutée
    assert len(entrepot.tables["prix_carburants"]) == 2
    assert len(entrepot.tables["lots_charges"]) == 2


def test_un_lot_illisible_est_note_et_ne_bloque_pas(stockages, zip_carburants, caplog):
    brut, _ = stockages
    _deposer(brut, "carburants", "carburants_20261208T130000Z_aaaaaaaa", b"faux", "zip")
    _deposer(brut, "carburants", "carburants_20261208T131500Z_bbbbbbbb", zip_carburants, "zip")
    entrepot = EntrepotMemoire()

    charger_tout(brut, entrepot, date(2026, 12, 8), date(2026, 12, 8))

    lots = {x["lot_id"]: x["nb_lignes"] for x in entrepot.tables["lots_charges"]}
    assert lots == {
        "carburants_20261208T130000Z_aaaaaaaa": 0,
        "carburants_20261208T131500Z_bbbbbbbb": 3,
    }
    assert "Lot illisible" in caplog.text


def test_sql_merge():
    sql = sql_merge("p", "brut", PRIX_CARBURANTS, "_staging_prix_carburants")
    assert "MERGE `p.brut.prix_carburants` AS c" in sql
    assert (
        "c.station_id = s.station_id AND c.carburant_id = s.carburant_id AND c.maj = s.maj" in sql
    )
    assert "WHEN NOT MATCHED THEN" in sql and "WHEN MATCHED" not in sql


def test_entrepot_bigquery_charge_puis_merge():
    client = MagicMock()
    client.query.return_value.num_dml_affected_rows = 5
    entrepot = EntrepotBigQuery("p", client=client)

    assert entrepot.charger(PRIX_CARBURANTS, [{"station_id": "1"}]) == 5
    assert client.load_table_from_json.call_args.args[1] == "p.brut._staging_prix_carburants"
    assert client.query.call_args.args[0].startswith("MERGE")
    assert entrepot.charger(PRIX_CARBURANTS, []) == 0

    entrepot.preparer([PRIX_CARBURANTS])
    table = client.create_table.call_args.args[0]
    assert table.time_partitioning.field == "collecte_utc"
    assert table.clustering_fields == ["carburant_id", "station_id"]

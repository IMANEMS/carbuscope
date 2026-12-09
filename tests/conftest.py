from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime

import pytest

from carbuscope.http import creer_session
from carbuscope.nosql import DepotMemoire
from carbuscope.stockage import StockageLocal

MAINTENANT = datetime(2026, 12, 8, 13, 0, tzinfo=UTC)

XML_EXEMPLE = """<?xml version="1.0" encoding="ISO-8859-1" standalone="yes"?>
<pdv_liste>
  <pdv id="56580001" latitude="4806100" longitude="-269000" cp="56580" pop="R">
    <adresse>16 rue chateaubriand</adresse><ville>Bréhan</ville>
    <prix nom="Gazole" id="1" maj="2026-12-08 06:55:20" valeur="2.109"/>
    <prix nom="SP95" id="2" maj="2026-12-08 06:55:20" valeur="2.009"/>
  </pdv>
</pdv_liste>
""".encode("iso-8859-1")


def faire_zip(
    contenu_xml: bytes = XML_EXEMPLE, nom: str = "PrixCarburants_instantane.xml"
) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr(nom, contenu_xml)
    return tampon.getvalue()


@pytest.fixture
def zip_carburants() -> bytes:
    return faire_zip()


@pytest.fixture
def reponse_eia() -> dict:
    return {
        "response": {
            "total": "2",
            "data": [
                {"period": "2026-12-04", "series": "RBRTE", "value": "71.30", "units": "$/BBL"},
                {"period": "2026-12-03", "series": "RBRTE", "value": "70.85", "units": "$/BBL"},
            ],
        },
        "request": {"params": {"api_key": "CLE-SECRETE-TEST", "frequency": "daily"}},
    }


@pytest.fixture
def reponse_frankfurter() -> dict:
    return {
        "amount": 1.0,
        "base": "USD",
        "start_date": "2026-11-24",
        "end_date": "2026-12-07",
        "rates": {"2026-12-04": {"EUR": 0.8601}, "2026-12-07": {"EUR": 0.8589}},
    }


@pytest.fixture
def stockages(tmp_path):
    return StockageLocal(tmp_path / "brut"), StockageLocal(tmp_path / "chaos")


@pytest.fixture
def depot():
    return DepotMemoire()


@pytest.fixture
def session():
    return creer_session(essais=0)


def ecrire_interrupteurs(stockage_chaos, **etats) -> None:
    stockage_chaos.ecrire("switches.json", json.dumps(etats).encode(), "application/json", {})
